"""Phase 5A tests for model-specific threshold policies and edge cases."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import numpy as np
import pytest
from app.association.archive import associate_results
from app.association.policy import (
    DEFAULT_MARGIN,
    DEFAULT_MIN_SCORE,
    ThresholdPolicy,
    check_cached_policy,
    classify_confidence,
    frozen_default_policy,
    load_policy,
    score_from_cosine,
)
from app.association.resolve import MARGIN, MIN_SCORE, Segment, resolve
from app.topology.scoring import View, score

EPOCH5_ID = "0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e"
FROZEN_ID = "cd31251e9f8aa5739581525d2a8f7f69de5890ad79a073d416175a407acee1ec"


def _unit_vec(seed: int, dim: int = 1280) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


def test_frozen_default_unchanged():
    assert MIN_SCORE == DEFAULT_MIN_SCORE == 0.85
    assert MARGIN == DEFAULT_MARGIN == 0.01
    p = frozen_default_policy(FROZEN_ID)
    assert p.min_score == 0.85
    assert p.margin == 0.01
    assert p.cosine_threshold == 0.7
    assert p.cosine_margin == 0.02
    assert p.auto_link_enabled is True
    assert p.status == "production_default"


def test_policy_selection_and_model_mismatch(tmp_path):
    cfg = tmp_path / "policies.yaml"
    cfg.write_text(
        f"""
policies:
  "{EPOCH5_ID}":
    policy_id: epoch5-experimental
    version: v1
    model_id: "{EPOCH5_ID}"
    min_score: 0.945
    margin: 0.01
    review_min_score: 0.88
    auto_link_enabled: false
    status: experimental
""",
        encoding="utf-8",
    )
    pol = load_policy(cfg, EPOCH5_ID)
    assert pol.cosine_threshold == 0.89
    assert pol.auto_link_enabled is False
    with pytest.raises(ValueError, match="No threshold policy registered"):
        load_policy(cfg, FROZEN_ID)
    with pytest.raises(ValueError, match="expects model"):
        pol.check_model(FROZEN_ID)
    with pytest.raises(FileNotFoundError):
        load_policy(tmp_path / "missing.yaml", EPOCH5_ID)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(min_score=1.5),
        dict(min_score=-0.1),
        dict(margin=-0.01),
        dict(margin=1.1),
        dict(review_min_score=0.98, min_score=0.90),
        dict(min_score=float("nan")),
        dict(min_score=float("inf")),
        dict(min_score=True),
        dict(model_id="invalid"),
        dict(score_space="cosine"),
    ],
)
def test_invalid_policy_values_rejected(kwargs):
    base = dict(
        policy_id="test",
        version="v1",
        model_id=EPOCH5_ID,
        min_score=0.94,
        margin=0.01,
        review_min_score=0.88,
    )
    base.update(kwargs)
    with pytest.raises(ValueError):
        ThresholdPolicy(**base)


def test_boundary_confidence_tiers_and_ambiguity():
    pol = ThresholdPolicy(
        policy_id="epoch5-test",
        version="v1",
        model_id=EPOCH5_ID,
        min_score=0.94,  # cos 0.88
        margin=0.01,  # dcos 0.02
        review_min_score=0.88,  # cos 0.76
        auto_link_enabled=True,
    )
    # Exact boundary accepted (high)
    r = classify_confidence(pol, 0.94, 0.92)
    assert r["tier"] == "high" and r["auto_link_eligible"] is True
    # Very high similarity
    assert classify_confidence(pol, 0.995, 0.80)["tier"] == "high"
    # Just below threshold -> medium review
    r = classify_confidence(pol, 0.9399, 0.80)
    assert r["tier"] == "medium" and r["auto_link_eligible"] is False
    # Exact review boundary -> medium review
    assert classify_confidence(pol, 0.88, 0.70)["tier"] == "medium"
    # Below review floor -> low
    r = classify_confidence(pol, 0.8799, 0.70)
    assert r["tier"] == "low" and r["review_recommended"] is False
    # Equal similarity tie -> medium ambiguous
    r = classify_confidence(pol, 0.97, 0.97)
    assert r["tier"] == "medium" and r["reason"] == "ambiguous_runner_up"
    # Ambiguous runner-up within margin
    r = classify_confidence(pol, 0.95, 0.945)
    assert r["tier"] == "medium" and r["reason"] == "ambiguous_runner_up"
    # Topology conflict blocks auto-link even at very high similarity
    r = classify_confidence(pol, 0.99, 0.50, topology_conflict=True)
    assert r["tier"] == "low" and r["auto_link_eligible"] is False
    assert r["reason"] == "topology_conflict"

    # Experimental policy with auto_link_enabled=False never auto-links.
    exp = ThresholdPolicy(
        policy_id="epoch5-exp",
        version="v1",
        model_id=EPOCH5_ID,
        min_score=0.94,
        margin=0.01,
        review_min_score=0.88,
        auto_link_enabled=False,
    )
    r = classify_confidence(exp, 0.99, 0.70)
    assert r["tier"] == "high"
    assert r["auto_link_eligible"] is False
    assert r["review_recommended"] is True


def test_invalid_cosine_and_nonfinite_rejected():
    for bad in (float("nan"), float("inf"), float("-inf"), True):
        with pytest.raises(ValueError):
            score_from_cosine(bad)
    pol = frozen_default_policy(FROZEN_ID)
    with pytest.raises(ValueError):
        classify_confidence(pol, float("nan"))
    with pytest.raises(ValueError):
        classify_confidence(pol, 0.95, float("inf"))


def test_stale_cached_policy_rejected_and_model_switch():
    pol_a = ThresholdPolicy(
        policy_id="epoch5-a",
        version="v1",
        model_id=EPOCH5_ID,
        min_score=0.94,
        margin=0.01,
        review_min_score=0.88,
    )
    pol_b = ThresholdPolicy(
        policy_id="epoch5-a",
        version="v2",
        model_id=EPOCH5_ID,
        min_score=0.95,
        margin=0.01,
        review_min_score=0.88,
    )
    check_cached_policy(pol_a.identity, pol_a)
    with pytest.raises(ValueError, match="Stale or incompatible"):
        check_cached_policy(pol_a.identity, pol_b)
    with pytest.raises(ValueError, match="Stale or incompatible"):
        check_cached_policy(None, pol_a)


def test_associate_results_respects_policy_and_rejects_mismatch():
    cam_a, cam_b = str(uuid4()), str(uuid4())
    now = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
    v1 = _unit_vec(1)
    # Construct v2 with cosine similarity ~0.82 (score ~0.91):
    # accepted by frozen default (0.85), rejected by epoch5 policy (0.94).
    ortho = _unit_vec(2)
    ortho = ortho - np.dot(ortho, v1) * v1
    ortho /= np.linalg.norm(ortho)
    c = 0.82
    v2 = c * v1 + np.sqrt(1 - c * c) * ortho

    def make_rows():
        return [
            {
                "track_id": uuid4(),
                "camera_id": cam_a,
                "camera": "cam 1",
                "track_start": now,
                "track_end": now,
                "observed_at": now,
                "appearance_vector": v1.tolist(),
            },
            {
                "track_id": uuid4(),
                "camera_id": cam_b,
                "camera": "cam 2",
                "track_start": now,
                "track_end": now,
                "observed_at": now,
                "appearance_vector": v2.tolist(),
            },
        ]

    frozen_pol = frozen_default_policy(FROZEN_ID)
    epoch5_pol = ThresholdPolicy(
        policy_id="epoch5-strict",
        version="v1",
        model_id=EPOCH5_ID,
        min_score=0.94,
        margin=0.01,
        review_min_score=0.88,
    )
    rows_f, sum_f = associate_results(
        make_rows(),
        [cam_a, cam_b],
        [],
        0,
        uuid4(),
        encoder=f"{FROZEN_ID}:clip-reid-frozen-cls-proj-v1",
        policy=frozen_pol,
    )
    rows_e, sum_e = associate_results(
        make_rows(),
        [cam_a, cam_b],
        [],
        0,
        uuid4(),
        encoder=f"{EPOCH5_ID}:clip-reid-stage2-cls-proj-v1",
        policy=epoch5_pol,
    )
    assert rows_f[0]["appearance_group"] == rows_f[1]["appearance_group"]
    assert rows_e[0]["appearance_group"] != rows_e[1]["appearance_group"]
    assert sum_f["policy_identity"] == frozen_pol.identity
    assert sum_e["policy_identity"] == epoch5_pol.identity

    # Mismatched encoder-policy pair rejected.
    with pytest.raises(ValueError, match="expects model"):
        associate_results(
            make_rows(),
            [cam_a, cam_b],
            [],
            0,
            uuid4(),
            encoder=f"{FROZEN_ID}:clip-reid-frozen-cls-proj-v1",
            policy=epoch5_pol,
        )


def test_resolve_absent_person_and_determinism_and_impossible_transition():
    import networkx as nx

    t0 = Segment("a", "r", "e", View(0, 0.0, 2.0), None)
    t1 = Segment("b", "r", "e", View(1, 0.5, 2.5), None)
    mat = np.array([[-np.inf, 0.90], [0.90, -np.inf]], dtype=np.float32)

    # Absent person rejected at higher epoch5 floor (0.94), linked at default (0.85).
    g_def, _ = resolve(None, [t0, t1], mat)
    g_strict, _ = resolve(None, [t0, t1], mat, min_score=0.94, margin=0.01)
    assert g_def["a"] == g_def["b"]
    assert g_strict["a"] != g_strict["b"]

    # Deterministic repeated execution.
    g_strict2, _ = resolve(None, [t0, t1], mat, min_score=0.94, margin=0.01)
    assert g_strict == g_strict2

    # Impossible temporal transition (too fast) blocked by topology scoring.
    graph = nx.DiGraph()
    graph.graph.update(
        version="scout-geometry-v1",
        config={
            "clock_tolerance_s": 1.0,
            "generic_limit_s": 120.0,
            "spatial_tolerance_m": 3.0,
            "max_speed_mps": 4.0,
            "adjacency_weight": 0.02,
            "timing_weight": 0.09,
        },
    )
    graph.add_edge(0, 1, adjacent=True, overlap=False, gap_m=50.0, seconds=[8, 12, 20])
    detail = score(
        graph,
        View(0, 0.0, 2.0),
        View(1, 2.1, 4.0),
        0.96,
        generic=True,
        adjacency=True,
        timing=True,
    )
    assert detail["score"] is None
    assert detail["reason"] == "too_fast"
