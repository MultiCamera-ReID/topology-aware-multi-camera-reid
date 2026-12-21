import pytest
from scripts.evaluation.compare_detectors import protocol, rank, summarize
from scripts.processing.benchmark_detector import CAMERAS, END, HASHES, START


@pytest.fixture
def baseline():
    return dict(
        status="complete",
        args=dict(
            dataset="scout",
            sequence=1,
            run_id="a_n640",
            cameras=CAMERAS,
            start_frame=START,
            end_frame=END,
            threads=4,
        ),
        detector_sha256=HASHES["n"],
        config=dict(
            detector=dict(
                size=640, weights="yolov8n.pt", confidence=0.1, nms_iou=0.7, batch=4
            ),
            tracker={},
            selection={},
        ),
        cameras={
            str(cam): dict(frames=END - START, missing=0, errors=0, seconds=2)
            for cam in CAMERAS
        },
        inputs={},
        environment={},
        source_hashes={},
        device="cpu",
        encoder={},
    )


def test_protocol_rejects_mixed_runs(baseline):
    original = protocol("a_n640", baseline)
    with pytest.raises(ValueError):
        protocol("b_n960", baseline)
    baseline["config"]["tracker"] = {"track_buffer": 11}
    assert protocol("a_n640", baseline) != original
    baseline["args"]["end_frame"] += 1
    with pytest.raises(ValueError):
        protocol("a_n640", baseline)


@pytest.mark.parametrize("field", ["missing", "errors", "frames"])
def test_incomplete_camera(baseline, field):
    baseline["cameras"]["7"][field] = 1
    with pytest.raises(ValueError):
        protocol("a_n640", baseline)


def test_pooled_recall_and_rates(baseline):
    row = dict(
        reference_boxes=6,
        height64_boxes=2,
        height64_recall=0.5,
        tp=3,
        tracking_tp=2,
        id_switches=1,
        fragmentations=0,
        predicted_ids=1,
    )
    result = dict(macro={}, per_camera={"0": row, "1": dict(row, reference_boxes=10)})
    perf = dict(frames_per_second=2, peak_bytes=1024**2, descriptors=1)
    summary = summarize(result, baseline, perf)
    assert summary["pooled_small_recall"] == pytest.approx(4 / 12)
    assert summary["switches_per_1k"] == 500
    assert summary["camera_fps"] == 24
    assert summary["peak_mib"] == 1


def test_ranking():
    rows = {
        "a": dict(idf1=0.2, hota=0.9),
        "b": dict(idf1=0.3, hota=0.2),
        "c": dict(idf1=0.3, hota=0.3),
    }
    assert rank(rows) == ["c", "b", "a"]


def test_coverage_counts_boxes_instead_of_tracks():
    from scripts.evaluation.compare_detectors import coverage

    tracks = [
        dict(observations=[1, 2, 3], exclusion=None),
        dict(observations=[4], exclusion="too_small"),
    ]
    assert coverage(tracks)["descriptor_coverage"] == 0.75
    assert coverage([])["descriptor_coverage"] is None
