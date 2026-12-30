"""Phase 5 worker boundaries, using generated frames and no trained weights."""

import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from app.core.contracts import Detection, Frame, Tracklet, TrackObservation
from app.pipeline.ingestion import ScoutReader, VideoReader
from app.pipeline.runner import process_camera
from app.processing.selection import select
from app.reid.descriptor import aggregate

SELECT = dict(min_width=16, min_height=48, max_samples=3, batch=2)


def synthetic(tmp_path):
    for folder in ("timestamps", "images/sequence_1/cam_0", "calibrations"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "calibrations/cam_0.json").write_text('{"view_id":"test_0"}')
    clock = {str(i): {"test": 45 + i / 10} for i in range(12)}
    del clock["10"]["test"]
    (tmp_path / "timestamps/timestamps_sequence_1.json").write_text(json.dumps(clock))
    folder = tmp_path / "images/sequence_1/cam_0"
    for i in [11, 9, 10]:
        assert cv2.imwrite(
            str(folder / f"image_{i}.jpg"), np.full((100, 80, 3), i, np.uint8)
        )
    (folder / "image_8.jpg").write_bytes(b"invalid")
    return ScoutReader(tmp_path, 1)


def test_missing_and_order(tmp_path):
    frames = list(synthetic(tmp_path).frames(0, 7, 12))
    assert [f.index for f in frames] == [7, 8, 9, 10, 11]
    assert frames[0].image is frames[1].image is None
    assert frames[3].error == "missing_time" and frames[3].timestamp_us is None
    assert frames[-1].timestamp_us == 1100000


def test_video(tmp_path):
    path = tmp_path / "example.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (80, 100))
    assert writer.isOpened()
    for _ in range(5):
        writer.write(np.zeros((100, 80, 3), np.uint8))
    writer.release()
    reader = VideoReader({1: path}, {1: 500})
    assert [f.timestamp_us for f in reader.frames(1, 1, 5, only={1, 4})] == [
        100500,
        400500,
    ]
    with pytest.raises(ValueError, match="Premature"):
        list(reader.frames(1, 0, 7))


def test_variable_timestamps(monkeypatch):
    times = iter([0, 42.5, 130.0, 190.2])
    cap = SimpleNamespace(
        isOpened=lambda: True,
        read=lambda: (True, None),
        get=lambda prop: 24 if prop == cv2.CAP_PROP_FPS else next(times),
        release=lambda: None,
    )
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: cap)
    assert [f.timestamp_us for f in VideoReader({1: "v"}, {}).frames(1, 0, 4)] == [
        0,
        42500,
        130000,
        190200,
    ]


def test_selection(tmp_path):
    track = Tracklet("x", 0, 1)
    for i, conf in enumerate([0.3, 0.9, 0.8, 0.1, 0.4, 0.9]):
        track.observations.append(
            TrackObservation(i, None, Detection((-1, 2, 55, 120), conf), 80, 100)
        )
    chosen = select(track, SELECT, tmp_path)
    assert [o.frame for o in chosen] == [1, 2, 5]
    assert chosen[0].box == (0, 2, 55, 100)
    assert not select(track, dict(SELECT, min_width=70), tmp_path)
    with pytest.raises(ValueError):
        Detection((0, 0, 0, 5), 1)


def test_worker_without_labels(tmp_path):
    reader = synthetic(tmp_path)
    out = tmp_path / "out"
    (out / "crops").mkdir(parents=True)
    track = Tracklet("synthetic-c0-t1", 0, 1)
    seen = []

    def update(frame, boxes):
        seen.append(frame.index)
        for box in boxes:
            track.observations.append(
                TrackObservation(frame.index, frame.timestamp_us, box, 80, 100)
            )

    tracker = SimpleNamespace(tracks={1: track}, update=update)

    def detector(batch):
        return [
            [Detection((10, 10, 65, 90), 0.9)] if f.image is not None else []
            for f in batch
        ]

    obs, stats = process_camera(
        reader,
        0,
        7,
        12,
        tracker,
        detector,
        dict(selection=SELECT, detector=dict(batch=2)),
        out,
    )
    assert seen == list(range(7, 12))
    assert stats["missing"] == 2 and stats["errors"] == 3
    assert len(obs) == 3 and all(o.path.exists() for o in obs)
    assert len((out / "detections.jsonl").read_text().splitlines()) == 5
    encoder = SimpleNamespace(
        encode=lambda paths, batch_size: np.ones((len(paths), 1280))
    )
    keys, vec = aggregate(obs, encoder, 2, 1280)
    assert keys == [track.key] and np.isclose(np.linalg.norm(vec), 1)
    with pytest.raises(ValueError, match="dimension"):
        aggregate(obs, encoder, 2, 512)
    assert aggregate([], None, 2, 1280)[1].shape == (0, 1280)


def test_byte_tracker_gaps_and_reset():
    pytest.importorskip("ultralytics")
    from pathlib import Path

    import yaml
    from app.tracking.bytetrack import Tracker

    cfg = yaml.safe_load(Path("configs/pipeline.yaml").read_text())
    for cam in (0, 1):
        tracker = Tracker(cam, "demo", cfg["tracker"])
        image = np.zeros((100, 100, 3), np.uint8)
        for i in range(18):
            boxes = (
                [Detection((10, 20, 45, 90), 0.95)] if i in (0, 1, 3, 16, 17) else []
            )
            tracker.update(Frame(cam, i, i * 100000, image), boxes)
        assert len(tracker.tracks) == 2
        assert [o.frame for o in tracker.tracks[1].observations] == [0, 1, 3]
        assert tracker.tracks[1].key == f"demo-c{cam}-t1"
        with pytest.raises(ValueError):
            tracker.update(Frame(cam, 22, None, image), [])
