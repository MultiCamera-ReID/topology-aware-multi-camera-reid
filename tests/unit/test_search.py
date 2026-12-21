import numpy as np
import pytest
from app.reid.search import AppearanceIndex, descriptor, unit


def test_camera_filter_tie_and_rejection():
    index = AppearanceIndex(
        ["self", "b", "a"], [0, 1, 2], [[1, 0], [1, 1], [1, -1]], "v"
    )
    match = index.search([1, 0], 0, "v", k=1, margin=0.01)
    assert match["decision"] == "ambiguous"
    assert [h["key"] for h in match["hits"]] == ["a"]
    assert index.search([1, 0], 0, "v", threshold=0.8)["decision"] == "below_threshold"
    assert index.search([1, 1], 0, "v", threshold=0.9)["decision"] == "accepted"
    with pytest.raises(ValueError, match="Model"):
        index.search([1, 0], 0, "other")


def test_empty():
    index = AppearanceIndex([], [], np.empty((0, 2)), "v")
    assert index.search([1, 0], 0, "v") == dict(decision="no_candidates", hits=[])


def test_mean_uses_unit_descriptors():
    np.testing.assert_allclose(descriptor([[2, 0], [0, 1]]), [2**-0.5] * 2)
    with pytest.raises(ValueError):
        descriptor([[1, 0], [-1, 0]])


@pytest.mark.parametrize("row", [[0, 0], [np.nan, 1], [np.inf, 0]])
def test_invalid(row):
    with pytest.raises(ValueError):
        unit([row])
