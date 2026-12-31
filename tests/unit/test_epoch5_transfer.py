import numpy as np
import pytest
from scripts.evaluation.audit_epoch5_transfer import (
    condition_on_pairs,
    measure,
    reviewer_map,
    sample_pairs,
)


def pairs():
    return [
        dict(pid=i, camera=c, sha256=str(i * 2 + c))
        for i in range(41)
        for c in range(2)
    ]


def test_pair_selection():
    pool = pairs() + [dict(pid=42, camera=0)]
    rows = sample_pairs(pool, 12, count=41)
    assert rows == sample_pairs(pool, 12, count=41)
    assert len({r["pid"] for r in rows}) == 41
    for a, b in zip(rows[::2], rows[1::2], strict=True):
        assert a["pid"] == b["pid"] != 42 and a["camera"] != b["camera"]


def test_measure_identity_and_camera():
    rows = pairs()
    x = np.repeat(np.eye(41), 2, axis=0)
    result, hits = measure(rows, x)
    assert np.all(hits == 1) and result["positive"] == 1
    assert result["chance"] == 0.5
    by_cam = np.tile(np.eye(2), (41, 1))
    result, hits = measure(rows, by_cam)
    assert result["nearest_same_cam"] == 1 and np.all(hits == 0)
    with pytest.raises(ValueError):
        measure(rows[1:], x[1:])


def test_pair_filter_cannot_keep_one_direction():
    with pytest.raises(AssertionError):
        condition_on_pairs(pairs(), {}, {"1"})


def test_review_validates_all_labels_and_key():
    a = dict(
        case="1",
        key_sha="abc",
        usable_left="yes",
        usable_right="yes",
        same_different_uncertain="same",
    )
    b = dict(a, case="2", usable_left="no")
    assert reviewer_map([a, b], "abc", 2) == {1: "same", 2: "unusable"}
    for bad in [
        [a],
        [a, a],
        [a, dict(b, key_sha="stale")],
        [a, dict(b, usable_left="")],
        [a, dict(b, same_different_uncertain="")],
    ]:
        with pytest.raises(ValueError):
            reviewer_map(bad, "abc", 2)
