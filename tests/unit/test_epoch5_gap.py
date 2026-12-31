"""Synthetic checks for the isolated Phase 6B.1 diagnostics."""

from itertools import combinations

import numpy as np
import pytest
from scripts.evaluation.diagnose_epoch5_gap import (
    cluster_ci,
    group_views,
    matched_draws,
    overlap,
    rank,
    screen_summary,
    size_control,
)


def test_rank_and_ap_with_stable_tie():
    scores = np.array([0.8, 0.8, 0.9, 0.6])
    assert rank(scores, np.array([False, True, True, False])) == pytest.approx(
        (1, (1 + 2 / 3) / 2)
    )
    with pytest.raises(ValueError):
        rank(scores, np.zeros(4, dtype=bool))


@pytest.mark.parametrize("k", range(5))
def test_exact_size_control_matches_enumeration(k):
    scores = np.array([0.8, 0.8, 0.2, 0.8, 0.9, 0.7])
    pos = np.array([False, True, True, False, False, False])
    hits = []
    for subset in combinations(np.flatnonzero(~pos), k):
        mask = pos.copy()
        mask[list(subset)] = True
        hits.append(rank(scores[mask], pos[mask])[0] == 1)
    assert size_control(scores, pos, ~pos, k) == pytest.approx(np.mean(hits))


def test_balanced_draws():
    ids = np.array([1, 2, 1, 3, 3, 4, 5])
    p, n = matched_draws(ids, 1, np.random.default_rng(4), competitors=3)
    assert np.all(ids[p] == 1) and np.all(ids[n] != 1)
    assert all(len(set(row)) == 3 for row in ids[n])
    assert np.array_equal(
        n, matched_draws(ids, 1, np.random.default_rng(4), competitors=3)[1]
    )
    with pytest.raises(ValueError):
        matched_draws(ids, 1, np.random.default_rng(4), competitors=5)


def test_cluster_resamples_whole_ids():
    assert cluster_ci([1, 0, 0, 1], [10, 10, 20, 20]) == [0.5, 0.5]


def test_view_order_and_camera_separation():
    rows = [
        dict(pid=1, camera=c, frame=f, index=i)
        for i, (c, f) in enumerate([(1, 9), (2, 2), (1, 1)])
    ]
    assert group_views(rows) == {(1, 1): [2, 0], (1, 2): [1]}


def test_overlap_is_max_fraction_of_target():
    assert overlap((0, 0, 10, 10), [(5, 0, 20, 20), (1, 1, 2, 2)]) == 0.5
    assert overlap((0, 0, 10, 10), []) == 0


def test_visibility_key_is_one_based_and_sequence_specific():
    key = [["a", 1], ["b", 1], ["b", 2]]
    cases = [dict(idx=1, rank=1), dict(idx=2, rank=3)]
    result = screen_summary(key, cases, [1, 3])
    assert result == dict(no_clear_person={"a": 1, "b": 1}, flagged_b_hits=0)
    for bad in ([1, 1], [0], [4]):
        with pytest.raises(ValueError):
            screen_summary(key, cases, bad)
