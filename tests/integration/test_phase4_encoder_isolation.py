"""Phase 4E cross-model isolation, association metadata and rejection checks."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import numpy as np
import pytest
from app.api import archive_search
from app.association.archive import associate_results
from app.reid import registry
from app.reid.search import AppearanceIndex
from app.search.archive_ranking import checked_vector, fusion
from fastapi import HTTPException
from scripts.evaluation import archive_association


def _unit_vec(seed: int, dim: int = 1280) -> np.ndarray:
    rng = np.random.default_rng(seed)
    vec = rng.normal(size=dim).astype(np.float32)
    return vec / np.linalg.norm(vec)


def test_associate_results_propagates_encoder_and_rejects_mixed():
    cam_a, cam_b = str(uuid4()), str(uuid4())
    now = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
    vec = _unit_vec(1).tolist()
    base_rows = [
        {
            "track_id": uuid4(),
            "camera_id": cam_a,
            "camera": "cam 1",
            "track_start": now,
            "track_end": now,
            "observed_at": now,
            "appearance_vector": vec,
        },
        {
            "track_id": uuid4(),
            "camera_id": cam_b,
            "camera": "cam 2",
            "track_start": now,
            "track_end": now,
            "observed_at": now,
            "appearance_vector": vec,
        },
    ]
    _, summary = associate_results(
        [dict(r) for r in base_rows],
        [cam_a, cam_b],
        [],
        0,
        uuid4(),
        encoder="epoch5-id:clip-reid-stage2-cls-proj-v1",
    )
    assert summary["encoder"] == "epoch5-id:clip-reid-stage2-cls-proj-v1"

    mixed = [dict(base_rows[0]), dict(base_rows[1], appearance_encoder="other")]
    with pytest.raises(ValueError, match="Mixed appearance encoders"):
        associate_results(
            mixed,
            [cam_a, cam_b],
            [],
            0,
            uuid4(),
            encoder="epoch5-id:clip-reid-stage2-cls-proj-v1",
        )


def test_appearance_index_rejects_cross_model_1280d():
    v1 = _unit_vec(10, 1280)
    v2 = _unit_vec(11, 1280)
    index = AppearanceIndex(["t1", "t2"], [1, 2], np.stack([v1, v2]), "frozen-v1")
    with pytest.raises(ValueError, match="Model mismatch"):
        index.search(v1, 1, "stage2-epoch5-v1")
    ok = index.search(v1, 1, "frozen-v1", k=1)
    assert ok["hits"][0]["key"] == "t2"


def test_checked_vector_rejects_bad_embeddings():
    good = _unit_vec(7, 1280).tolist()
    assert checked_vector({"vector": good}, 1280) == good
    for bad in (
        {"vector": good[:512]},
        {"vector": [2.0] + [0.0] * 1279},
        {"vector": [float("nan")] + [0.0] * 1279},
        {"vector": [0.0] * 1280},
    ):
        with pytest.raises(HTTPException) as err:
            checked_vector(bad, 1280)
        assert err.value.status_code == 502


def test_missing_or_corrupted_encoder_never_falls_back(monkeypatch, tmp_path):
    monkeypatch.setattr(registry, "STORE", tmp_path)
    missing_id = "f" * 64
    monkeypatch.setenv("ARCHIVE_REID_MODEL", missing_id)
    with pytest.raises(ValueError):
        registry.archive_model()

    data = tmp_path / "visual.npz"
    data.write_bytes(b"valid-archive")
    cfg = registry.tuned_config(
        registry.resolve(), dict(kind="stage2", archive_sha256=registry.digest(data))
    )
    mid = registry.fingerprint(cfg)
    folder = tmp_path / mid
    folder.mkdir()
    data = data.rename(folder / "visual.npz")
    (folder / "model.json").write_text(json.dumps(cfg))
    monkeypatch.setenv("ARCHIVE_REID_MODEL", mid)
    assert registry.archive_model()["training"]["kind"] == "stage2"

    # Corrupt weights: must fail loudly, never silently resolve base.
    data.write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="Changed visual weights"):
        registry.archive_model()


def test_archive_association_uses_pinned_stage2_model(monkeypatch, tmp_path):
    monkeypatch.setattr(registry, "STORE", tmp_path)
    data = tmp_path / "visual.npz"
    data.write_bytes(b"weights")
    cfg = registry.tuned_config(
        registry.resolve(), dict(kind="stage2", archive_sha256=registry.digest(data))
    )
    mid = registry.fingerprint(cfg)
    folder = tmp_path / mid
    folder.mkdir()
    data.rename(folder / "visual.npz")
    (folder / "model.json").write_text(json.dumps(cfg))

    session = MagicMock()
    req_row = {
        "site_id": uuid4(),
        "plan_id": uuid4(),
        "topology_revision": 0,
        "scope": {"features": {"appearance": f"stage2:{mid}:{'a' * 64}"}},
    }
    session.execute.return_value.mappings.return_value.one.return_value = req_row
    session.execute.return_value.scalar_one_or_none.return_value = None
    monkeypatch.setattr(
        archive_association, "get_session_factory", lambda: lambda: session
    )
    with pytest.raises(ValueError, match="no completed appearance feature model"):
        archive_association.evaluate(uuid4(), tmp_path)

    model_query_params = session.execute.call_args_list[1].args[1]
    assert model_query_params["fingerprint"] == mid
    assert model_query_params["preprocessing"] == "clip-reid-stage2-cls-proj-v1"


def test_combined_fusion_and_text_only_unchanged():
    from uuid import UUID

    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    t1 = UUID("00000000-0000-0000-0000-000000000001")
    t2 = UUID("00000000-0000-0000-0000-000000000002")
    visual = [
        {"track_id": t1, "observed_at": now, "similarity": 0.9},
        {"track_id": t2, "observed_at": now, "similarity": 0.7},
    ]
    semantic = [
        {"track_id": t2, "observed_at": now, "similarity": 0.8},
        {"track_id": t1, "observed_at": now, "similarity": 0.6},
    ]
    fused = fusion(visual, semantic, "relevance", 10)
    assert len(fused) == 2
    assert fused[0]["track_id"] == t1
    assert fused[0]["ranks"] == {"image": 1, "text": 2}
    assert archive_search.ranking_info("text")["ranking_version"] == (
        "semantic-cosine-v1"
    )
    assert archive_search.ranking_info("image")["ranking_version"] == (
        "appearance-cosine-v1"
    )
    assert archive_search.ranking_info("combined")["ranking_version"] == "rrf-v1"
