import pytest
from app.reid.metrics import retrieval


def test_same_camera_exclusion_and_average_precision():
    query = [("q", 1, 0, 0)]
    gallery = [("a", 1, 0, 0), ("b", 2, 1, 0), ("c", 1, 1, 0), ("d", 1, 2, 0)]
    result = retrieval([[1, 0.9, 0.8, 0.7]], query, gallery)
    assert result["rank_1"] == 0
    assert result["rank_5"] == 1
    assert result["mAP"] == pytest.approx((1 / 2 + 2 / 3) / 2)
    with pytest.raises(ValueError, match="positive"):
        retrieval([[1, 0.9]], query, gallery[:2])
