"""Run the real detector and tracker against unlabelled generated video."""

import json
import os
import subprocess
import sys

import cv2
import numpy as np
import pytest
from app.pipeline.verify import verify


@pytest.mark.skipif(
    os.getenv("RUN_WORKER_INTEGRATION") != "1",
    reason="Explicit local weights and worker required",
)
def test_unlabelled_video_and_isolation(tmp_path):
    path = tmp_path / "blank.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (160, 120))
    assert writer.isOpened()
    for _ in range(4):
        writer.write(np.zeros((120, 160, 3), dtype=np.uint8))
    writer.release()
    videos = tmp_path / "videos.json"
    videos.write_text(json.dumps({"27": {"path": str(path), "offset_us": 300000}}))
    out = tmp_path / "runs"
    command = [
        sys.executable,
        "-m",
        "scripts.processing.run_pipeline",
        "--dataset",
        "video",
        "--video-manifest",
        str(videos),
        "--cameras",
        "27",
        "--end-frame",
        "4",
        "--run-id",
        "blank",
        "--output",
        str(out),
        "--threads",
        "1",
    ]
    subprocess.run(command, check=True, timeout=180)
    folder = out / "blank"
    report = verify(folder)
    assert report["frames"] == 4 and report["tracks"] == report["descriptors"] == 0
    first = json.loads((folder / "detections.jsonl").read_text().splitlines()[0])
    assert first["timestamp_us"] == 300000
    duplicate = subprocess.run(command, capture_output=True, text=True, timeout=60)
    assert duplicate.returncode != 0 and "already exists" in duplicate.stderr
    assert report == verify(folder)
