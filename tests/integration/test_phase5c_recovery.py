"""Phase 5C regression tests: rollback switching, pinning, lease recovery,
failure simulation, review-only enforcement, and impossible topology rejection.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import numpy as np
import pytest
from app.api import archive_processing as processing
from app.api import search_plans
from app.association.archive import associate_results
from app.association.policy import (
    check_cached_policy,
    frozen_default_policy,
    load_policy,
    resolve_archive_policy,
)
from app.reid import registry
from fastapi import HTTPException

POLICY_YAML = Path("configs/experiments/clipreid_epoch5_thresholds.yaml")


def _unit_vec(seed: int, dim: int = 1280) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


def _pair_with_cosine(cos: float, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    v1 = _unit_vec(seed)
    ortho = _unit_vec(seed + 1)
    ortho = ortho - np.dot(ortho, v1) * v1
    ortho /= np.linalg.norm(ortho)
    return v1, (cos * v1 + np.sqrt(1.0 - cos * cos) * ortho).astype(np.float32)


@pytest.fixture
def disposable_candidate(monkeypatch, tmp_path):
    """Isolated disposable registry; never touches artifacts/replay05/registry."""
    monkeypatch.setattr(registry, "STORE", tmp_path)
    registry._archive_digest.cache_clear()
    weights = b"phase5c-disposable-weights-v1"
    cfg = registry.tuned_config(
        registry.model_config(),
        {
            "kind": "stage2",
            "archive_sha256": registry.digest(_write(tmp_path / "w", weights)),
        },
    )
    mid = registry.fingerprint(cfg)
    folder = tmp_path / mid
    folder.mkdir()
    npz = folder / "visual.npz"
    npz.write_bytes(weights)
    (folder / "model.json").write_text(json.dumps(cfg), encoding="utf-8")
    yield mid, folder, weights
    registry._archive_digest.cache_clear()


def _write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def test_rollback_roundtrip_preserves_tracking_and_pinning(
    disposable_candidate, monkeypatch
):
    mid, _, _ = disposable_candidate
    parsed = {"intent": "person_search", "attributes": {}}
    search_plans.describe_input(parsed, "photo-rev-1")

    # Stage 1: Frozen baseline
    monkeypatch.setenv("ARCHIVE_REID_MODEL", "base")
    s1 = search_plans.search_features(parsed)
    # Stage 2: Switch to candidate
    monkeypatch.setenv("ARCHIVE_REID_MODEL", mid)
    s2 = search_plans.search_features(parsed)
    assert s2["tracking"] == s1["tracking"]
    assert s2["appearance"] == f"stage2:{mid}:{s1['tracking']}"
    # Stage 3: Rollback to Frozen; candidate plan stays pinned
    monkeypatch.setenv("ARCHIVE_REID_MODEL", "base")
    s3 = search_plans.search_features(parsed)
    assert s3 == s1
    assert search_plans.search_features(parsed, s2["appearance"]) == s2
    # Stage 4: Reactivate candidate; frozen plan stays pinned
    monkeypatch.setenv("ARCHIVE_REID_MODEL", mid)
    s4 = search_plans.search_features(parsed)
    assert s4 == s2
    assert search_plans.search_features(parsed, s1["appearance"]) == s1


def test_missing_corrupted_and_restored_disposable_registry(
    disposable_candidate, monkeypatch
):
    mid, folder, good_bytes = disposable_candidate
    npz = folder / "visual.npz"

    # Missing model directory
    with pytest.raises(ValueError):
        registry.verified_model("c" * 64)

    # Missing visual.npz
    npz.unlink()
    with pytest.raises(ValueError):
        registry.verified_model(mid)

    # Corrupted bytes / wrong checksum
    npz.write_bytes(b"corrupted-archive")
    with pytest.raises(ValueError, match="Changed visual weights"):
        registry.verified_model(mid)

    # Restore valid archive -> recovers cleanly
    npz.write_bytes(good_bytes)
    registry._archive_digest.cache_clear()
    cfg = registry.verified_model(mid)
    assert registry.fingerprint(cfg) == mid

    # Tampered after cache warm -> rejected
    npz.write_bytes(b"tampered-after-warm")
    with pytest.raises(ValueError, match="Changed visual weights"):
        registry.verified_model(mid)


def test_policy_version_compatibility_and_model_mismatch(monkeypatch):
    epoch5_id = "0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e"
    e5_policy = load_policy(POLICY_YAML, epoch5_id)
    frozen_policy = frozen_default_policy(registry.fingerprint(registry.model_config()))

    check_cached_policy(e5_policy.identity, e5_policy)
    with pytest.raises(ValueError, match="Stale or incompatible"):
        check_cached_policy(frozen_policy.identity, e5_policy)
    with pytest.raises(ValueError, match="Stale or incompatible"):
        check_cached_policy(None, e5_policy)
    with pytest.raises(ValueError):
        e5_policy.check_model(registry.fingerprint(registry.model_config()))

    # Missing policy env for candidate fails closed (never falls back to frozen)
    monkeypatch.delenv("ARCHIVE_REID_POLICY_PATH", raising=False)
    with pytest.raises(ValueError, match="ARCHIVE_REID_POLICY_PATH"):
        resolve_archive_policy(epoch5_id)
    # Frozen remains unaffected when policy path is unset
    assert resolve_archive_policy("base").auto_link_enabled is True


def test_stale_lease_and_duplicate_publication_rejected(
    disposable_candidate, monkeypatch
):
    mid, _, _ = disposable_candidate
    tracking_fp = "d" * 64
    key = f"stage2:{mid}:{tracking_fp}"
    work_id, site_id, track_id = uuid4(), uuid4(), uuid4()
    unit = [1.0] + [0.0] * 1279
    payload = processing.AppearanceOutput(
        worker_id="worker-B",
        attempt=2,
        model_id=mid,
        preprocessing=registry.appearance_preprocessing(True),
        items=[(track_id, unit)],
    )

    db = MagicMock()
    monkeypatch.setattr(processing, "_owned_lease", lambda *a: {"site_id": site_id})
    monkeypatch.setattr(
        processing, "_stage", lambda *a: {"fingerprint": key, "segment_id": 1}
    )

    # Expired / superseded lease during archive.complete -> 409
    def fail_expired(*_args):
        raise ValueError("Expired or superseded lease")

    monkeypatch.setattr(processing.archive, "complete", fail_expired)
    with pytest.raises(HTTPException) as err:
        processing.save_appearance(work_id, payload, db)
    assert err.value.status_code == 409
    db.rollback.assert_called_once()

    # Wrong dimension (512) -> 422
    bad_dim = payload.model_copy(update={"items": [(track_id, [1.0] + [0.0] * 511)]})
    with pytest.raises(HTTPException) as err_dim:
        processing.save_appearance(work_id, bad_dim, db)
    assert err_dim.value.status_code == 422

    # First valid completion succeeds
    db.reset_mock()
    monkeypatch.setattr(processing.archive, "complete", lambda *a: a[-1](db))
    ok = processing.save_appearance(work_id, payload, db)
    assert ok["state"] == "complete" and ok["vector_count"] == 1

    # Duplicate completion after state='complete' -> 409
    monkeypatch.setattr(processing.archive, "complete", fail_expired)
    with pytest.raises(HTTPException) as err_dup:
        processing.save_appearance(work_id, payload, db)
    assert err_dup.value.status_code == 409


def test_impossibly_fast_transition_penalized_and_review_only():
    epoch5_id = "0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e"
    policy = load_policy(POLICY_YAML, epoch5_id)
    v1, v2 = _pair_with_cosine(0.98)
    cam1, cam2 = str(uuid4()), str(uuid4())
    t0 = datetime(2026, 1, 3, 10, 0, tzinfo=UTC)
    rows = [
        {
            "track_id": str(uuid4()),
            "camera_id": cam1,
            "camera": "cam 1",
            "track_start": t0,
            "track_end": t0 + timedelta(seconds=2),
            "observed_at": t0,
            "clock_revision": "c1",
            "appearance_vector": v1,
        },
        {
            "track_id": str(uuid4()),
            "camera_id": cam2,
            "camera": "cam 2",
            # Strictly non-overlapping: gap = 3s < minimum travel time 15s
            "track_start": t0 + timedelta(seconds=5),
            "track_end": t0 + timedelta(seconds=7),
            "observed_at": t0 + timedelta(seconds=5),
            "clock_revision": "c1",
            "appearance_vector": v2,
        },
    ]
    edges = [
        {
            "source_camera_id": cam1,
            "target_camera_id": cam2,
            "relationship": "transition",
            "travel_seconds": [15, 25, 40],
            "uncertainty": "low",
        }
    ]
    out_rows, assoc = associate_results(
        rows,
        [cam1, cam2],
        edges,
        topology_revision=1,
        request_id=uuid4(),
        encoder=f"{epoch5_id}:{registry.appearance_preprocessing(True)}",
        policy=policy,
    )
    assert assoc["auto_link_enabled"] is False
    assert assoc["review_only"] is True
    assert assoc["appearance_links"] == 0
    assert assoc["topology_links"] == 0
    assert len({r["appearance_group"] for r in out_rows}) == 2
    pair = assoc["candidate_pairs"][0]
    assert pair["reason"] == "travel_prior"
    assert pair["timing_used"] is True
    assert pair["gap_seconds"] == pytest.approx(3.0)
    assert pair["travel_prior"] < 0.01
    assert pair["score_delta"] < -0.05
    assert pair["topology_score"] < policy.min_score
    assert pair["confidence"]["tier"] == "medium"
    assert pair["confidence"]["reason"] == "below_auto_threshold"
    assert pair["confidence"]["auto_link_eligible"] is False
    assert pair["confidence"]["review_recommended"] is True
