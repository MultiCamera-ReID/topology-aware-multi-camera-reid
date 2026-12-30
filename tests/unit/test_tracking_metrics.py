import pytest
from app.evaluation.tracking import detection_metrics, tracking_metrics
from scripts.evaluation.evaluate_tracking import ground_truth

BOX = (0, 0, 25, 80)
PRED = {"confidence": 0.9, "box": BOX}


def test_duplicate_and_missed_detections():
    gt = [[(1, BOX)], [(1, BOX)]]
    m = detection_metrics(gt, [[PRED, PRED], []])
    assert m["precision"] == m["recall"] == 0.5
    assert m["ap50"] == pytest.approx(51 / 101)
    assert detection_metrics(gt, [[PRED], [PRED]])["ap50"] == 1
    assert detection_metrics(gt, [[], []])["ap50"] == 0


def test_mot_flag_and_range(tmp_path):
    path = tmp_path / "example.txt"
    path.write_text(
        "9,4,1,1,10,20,-1,0,0,0\n10,0,-2,1,10,20,-1,0,0,0\n11,9,1,1,0,0,-1,0,0,0\n"
    )
    frames, ignored = ground_truth(path, 10, 12)
    assert frames == [[(0, (0, 1, 8, 21))], []] and ignored == 1


def test_trackeval_identity_and_fragmentation():
    pytest.importorskip("trackeval")
    gt = [[(1, BOX)]] * 4
    perfect = tracking_metrics(gt, gt)
    assert perfect["idf1"] == perfect["mota"] == perfect["hota"] == 1
    switched = tracking_metrics(gt, [[(2, BOX)]] * 2 + [[(3, BOX)]] * 2)
    assert switched["id_switches"] == 1 and switched["idf1"] == 0.5
    missing = tracking_metrics(gt, [[(2, BOX)], [], [(2, BOX)], [(2, BOX)]])
    assert missing["fragmentations"] == 1 and missing["tracking_fn"] == 1
    assert tracking_metrics(gt, [[], [], [], []])["tracking_fn"] == 4
    with pytest.raises(ValueError, match="Duplicate"):
        tracking_metrics(gt, [[(2, BOX), (2, BOX)]] * 4)
