import json

import pytest
from scripts.data import check_scout_sources as sources
from scripts.data.convert_scout_video import convert, discover, write_concat


def test_external_images_and_missing_frames(tmp_path, monkeypatch):
    dataset = tmp_path / "metadata"
    clocks = dataset / "timestamps"
    clocks.mkdir(parents=True)
    images = tmp_path / "external" / "sequence_2"
    camera = images / "cam_0"
    camera.mkdir(parents=True)
    monkeypatch.setattr(sources, "EXPECTED", {0, 1, 2})
    monkeypatch.setattr(sources, "CAMERAS", {"sequence_2": (0,)})
    (clocks / "timestamps_sequence_2.json").write_text(
        json.dumps({"0": {"cam0": 0}, "1": {"cam0": 0}, "2": {"cam0": 0.2}})
    )
    for frame in (0, 2, 3):
        (camera / f"image_{frame}.jpg").write_bytes(b"fixture")
    report = sources.inventory(dataset, images)
    assert not report["ready"]
    assert report["cameras"]["cam_0"]["missing_images"] == [[1, 1]]
    assert report["cameras"]["cam_0"]["untimed_images"] == [[3, 3]]
    rows = discover(dataset, "sequence_2", "cam_0", images)
    assert [row.frame for row in rows] == [0, 2]
    playlist = tmp_path / "frames.ffconcat"
    write_concat(playlist, camera, rows, 10)
    lines = playlist.read_text().splitlines()
    assert lines.count("option framerate 10") == 2
    assert [line for line in lines if line.startswith("duration")] == [
        "duration 0.200000000",
        "duration 0.100000000",
    ]
    (camera / "image_1.jpg").write_bytes(b"fixture")
    assert sources.inventory(dataset, images)["ready"]
    with pytest.raises(ValueError, match="outside"):
        convert(
            dataset,
            images / "video",
            "sequence_2",
            ["cam_0"],
            "ffmpeg",
            "ffprobe",
            10,
            images,
        )


def test_missing_camera_cannot_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "timestamp_map", lambda *args: {})
    report = sources.inventory(tmp_path, tmp_path)
    assert not report["ready"]
    assert report["present"] == 0
    assert report["required_frames"] == 263120
    assert report["cameras"]["cam_24"]["missing_images"] == [[0, 11959]]
