"""Phase 5B integration tests: live policy wiring, strict parsing, review-only."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import numpy as np
import pytest
from app.api import archive_journey, archive_search
from app.association.archive import associate_results
from app.association.policy import (
    ThresholdPolicy,
    load_policy,
    resolve_archive_policy,
)
from app.reid import registry
from fastapi import HTTPException

EPOCH5_ID = "0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e"


def _frozen_id() -> str:
    return registry.fingerprint(registry.model_config())


def _unit_vec(seed: int, dim: int = 1280) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


def _pair_with_cosine(cos: float, seed: int = 10) -> tuple[np.ndarray, np.ndarray]:
    v1 = _unit_vec(seed)
    ortho = _unit_vec(seed + 1)
    ortho = ortho - np.dot(ortho, v1) * v1
    ortho /= np.linalg.norm(ortho)
    return v1, (cos * v1 + np.sqrt(1.0 - cos * cos) * ortho).astype(np.float32)


@pytest.mark.parametrize(
    "bad_auto",
    ['"false"', '"true"', "1", "0", "null", "[]"],
)
def test_strict_boolean_parsing_rejects_non_bool(tmp_path, bad_auto):
    cfg = tmp_path / "p.yaml"
    cfg.write_text(
        f"""
policies:
  "{EPOCH5_ID}":
    policy_id: test
    version: v1
    model_id: "{EPOCH5_ID}"
    min_score: 0.97
    margin: 0.01
    review_min_score: 0.88
    auto_link_enabled: {bad_auto}
""",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="strict boolean"):
        load_policy(cfg, EPOCH5_ID)


@pytest.mark.parametrize(
    "bad_field",
    [
        'min_score: "0.97"',
        "min_score: true",
        "margin: false",
        'review_min_score: "0.88"',
        "policy_id: 123",
        "version: null",
        "status: 1",
    ],
)
def test_strict_field_types_rejected(tmp_path, bad_field):
    base = {
        "policy_id": "policy_id: test",
        "version": "version: v1",
        "min_score": "min_score: 0.97",
        "margin": "margin: 0.01",
        "review_min_score": "review_min_score: 0.88",
        "status": "status: experimental",
    }
    key = bad_field.split(":", 1)[0]
    base[key] = bad_field
    body = "\n    ".join(base.values())
    cfg = tmp_path / "p.yaml"
    cfg.write_text(
        f'policies:\n  "{EPOCH5_ID}":\n    model_id: "{EPOCH5_ID}"\n    {body}\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_policy(cfg, EPOCH5_ID)


def test_malformed_yaml_rejected(tmp_path):
    cfg = tmp_path / "bad.yaml"
    cfg.write_text("policies: [unclosed", encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed threshold policy YAML"):
        load_policy(cfg, EPOCH5_ID)


def test_resolve_archive_policy_frozen_default_and_candidate_fail_closed(monkeypatch):
    monkeypatch.delenv("ARCHIVE_REID_POLICY_PATH", raising=False)
    fid = _frozen_id()
    fpol = resolve_archive_policy(fid)
    assert fpol.policy_id == "frozen-default-v1"
    assert fpol.min_score == 0.85
    assert fpol.auto_link_enabled is True

    # Candidate must NEVER silently fall back to frozen thresholds!
    with pytest.raises(ValueError, match="ARCHIVE_REID_POLICY_PATH"):
        resolve_archive_policy(EPOCH5_ID)

    monkeypatch.setenv(
        "ARCHIVE_REID_POLICY_PATH",
        "configs/experiments/clipreid_epoch5_thresholds.yaml",
    )
    epol = resolve_archive_policy(EPOCH5_ID)
    assert epol.policy_id == "epoch5-conservative-v1"
    assert epol.min_score == 0.97
    assert epol.margin == 0.01
    assert epol.review_min_score == 0.88
    assert epol.auto_link_enabled is False
    assert epol.status == "experimental"


def test_review_only_enforcement_keeps_high_confidence_isolated():
    cam_a, cam_b = str(uuid4()), str(uuid4())
    now = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
    v1, v2 = _pair_with_cosine(0.98)  # score = 0.99, well above 0.97
    edges = [
        {
            "source_camera_id": cam_a,
            "target_camera_id": cam_b,
            "relationship": "overlap",
            "uncertainty": "low",
        }
    ]
    rows = [
        {
            "track_id": uuid4(),
            "camera_id": cam_a,
            "camera": "cam 1",
            "track_start": now,
            "track_end": now,
            "observed_at": now,
            "clock_revision": "c1",
            "appearance_vector": v1.tolist(),
        },
        {
            "track_id": uuid4(),
            "camera_id": cam_b,
            "camera": "cam 2",
            "track_start": now,
            "track_end": now,
            "observed_at": now,
            "clock_revision": "c1",
            "appearance_vector": v2.tolist(),
        },
    ]
    exp_pol = ThresholdPolicy(
        policy_id="epoch5-conservative-v1",
        version="v1",
        model_id=EPOCH5_ID,
        min_score=0.97,
        margin=0.01,
        review_min_score=0.88,
        auto_link_enabled=False,
        status="experimental",
    )
    out_rows, summary = associate_results(
        rows,
        [cam_a, cam_b],
        edges,
        1,
        uuid4(),
        encoder=f"{EPOCH5_ID}:clip-reid-stage2-cls-proj-v1",
        policy=exp_pol,
    )
    assert summary["auto_link_enabled"] is False
    assert summary["review_only"] is True
    assert summary["appearance_links"] == 0
    assert summary["topology_links"] == 0
    assert summary["suggested_links"] == 1
    assert out_rows[0]["appearance_group"] != out_rows[1]["appearance_group"]
    assert out_rows[0]["topology_group"] != out_rows[1]["topology_group"]
    pair = summary["candidate_pairs"][0]
    assert pair["appearance_linked"] is False
    assert pair["topology_linked"] is False
    assert pair["confidence"]["tier"] == "high"
    assert pair["confidence"]["auto_link_eligible"] is False
    assert pair["confidence"]["review_recommended"] is True
    assert pair["confidence"]["policy_identity"] == exp_pol.identity


def test_archive_search_fails_closed_without_candidate_policy(monkeypatch):
    import asyncio

    monkeypatch.delenv("ARCHIVE_REID_POLICY_PATH", raising=False)
    monkeypatch.setattr(
        archive_search,
        "require_archive_identity",
        lambda _: (EPOCH5_ID, "clip-reid-stage2-cls-proj-v1"),
    )
    monkeypatch.setattr(
        archive_search,
        "get_request",
        lambda *args: {
            "index_changed": False,
            "indexed_only": True,
            "work": {
                "queued": 0,
                "leased": 0,
                "complete": 1,
                "failed": 0,
                "blocked": 0,
            },
            "coverage": [],
        },
    )
    monkeypatch.setattr(archive_search, "selected_photo", lambda *args: None)
    monkeypatch.setattr(
        archive_search,
        "search_features",
        lambda *args: {"appearance": f"stage2:{EPOCH5_ID}:{'a' * 64}"},
    )
    db = MagicMock()
    db.execute.return_value.mappings.return_value.one_or_none.return_value = {
        "result_refs": None,
        "review_expires_at": None,
        "original_prompt": "person in blue",
        "interpretation": {"input_mode": "text"},
        "scope": {"features": {"appearance": f"stage2:{EPOCH5_ID}:{'a' * 64}"}},
        "topology_revision": 0,
    }
    with pytest.raises(HTTPException) as err:
        asyncio.run(archive_search.search_results(uuid4(), uuid4(), db, MagicMock()))
    assert err.value.status_code == 503


def test_journey_annotates_confidence_and_keeps_ranking_unchanged(monkeypatch):
    monkeypatch.setenv(
        "ARCHIVE_REID_POLICY_PATH",
        "configs/experiments/clipreid_epoch5_thresholds.yaml",
    )
    monkeypatch.setattr(
        archive_journey,
        "require_archive_identity",
        lambda _: (EPOCH5_ID, "clip-reid-stage2-cls-proj-v1"),
    )
    wid = str(uuid4())
    monkeypatch.setattr(
        archive_journey,
        "_checked_snapshot",
        lambda *args, **kw: {
            "indexed_work": {wid: 1},
            "scope": {
                "starts_at": "2026-01-01T00:00:00Z",
                "ends_at": "2026-01-01T01:00:00Z",
            },
            "coverage": [],
        },
    )
    monkeypatch.setattr(archive_journey, "pinned_map", lambda *args: None)
    now = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
    ref_id, c1_id, c2_id = uuid4(), uuid4(), uuid4()
    cam1, cam2 = uuid4(), uuid4()
    base_ref = {
        "reference_id": ref_id,
        "reference_revision_id": uuid4(),
        "reference_recording_start": now,
        "reference_recording_end": now,
        "reference_camera_id": cam1,
        "reference_camera": "cam 1",
        "reference_location": None,
        "reference_start": now,
        "reference_end": now,
        "reference_clock": "c1",
        "reference_observed_at": now,
    }
    rows = [
        {
            **base_ref,
            "track_id": c1_id,
            "camera_id": cam2,
            "camera": "cam 2",
            "location": None,
            "track_start": now,
            "track_end": now,
            "recording_start": now,
            "recording_end": now,
            "clock_revision": "c1",
            "observed_at": now,
            "similarity": 0.98,  # score 0.99 (high)
            "compatible_track_count": 2,
        },
        {
            **base_ref,
            "track_id": c2_id,
            "camera_id": cam2,
            "camera": "cam 2",
            "location": None,
            "track_start": now,
            "track_end": now,
            "recording_start": now,
            "recording_end": now,
            "clock_revision": "c1",
            "observed_at": now,
            "similarity": 0.60,  # score 0.80 (low < 0.88)
            "compatible_track_count": 2,
        },
    ]
    db = MagicMock()
    db.execute.return_value.mappings.return_value.all.return_value = rows
    out = archive_journey._evaluate(
        db,
        uuid4(),
        uuid4(),
        {"features": {"appearance": f"stage2:{EPOCH5_ID}:{'a' * 64}"}},
        {
            "camera_ids": [],
            "starts_at": "2026-01-01T00:00:00Z",
            "ends_at": "2026-01-01T01:00:00Z",
            "features": {"appearance": f"stage2:{EPOCH5_ID}:{'a' * 64}"},
        },
        0,
    )
    assert out["review_only"] is True
    assert out["auto_link_enabled"] is False
    assert out["policy_identity"].startswith("epoch5-conservative-v1:")
    assert [c["track_id"] for c in out["candidates"]] == [c1_id, c2_id]
    assert out["candidates"][0]["confidence"]["tier"] == "high"
    assert out["candidates"][0]["confidence"]["auto_link_eligible"] is False
    assert out["candidates"][0]["confidence"]["review_recommended"] is True
    assert out["candidates"][1]["confidence"]["tier"] == "low"
