"""Preview clock tests using a synthetic SCOUT folder with missing frames."""

import json
from types import SimpleNamespace
from uuid import uuid4

import av
import cv2
import numpy as np
from app.api.contracts import Registration
from scripts.processing import playback


def test_scout_frame_mapping(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rid = str(uuid4())
    root = tmp_path / "scout"
    images = root / "images/sequence_1/cam_0"
    images.mkdir(parents=True)
    (root / "timestamps").mkdir()
    (root / "calibrations").mkdir()
    (root / "calibrations/cam_0.json").write_text('{"view_id":"phone_0"}')
    clock = [780000000, 780100000, 780200000, None, 780400000, 780500000]
    times = {"0": {"phone": 0}}
    tracking = tmp_path / "artifacts/jobs" / rid / "1/tracking" / rid
    tracking.mkdir(parents=True)
    with (tracking / "detections.jsonl").open("w") as f:
        for i, stamp in enumerate(clock, 7800):
            times[str(i)] = {"phone": stamp / 1e6 if stamp else None}
            if i != 7802:
                assert cv2.imwrite(
                    str(images / f"image_{i}.jpg"), np.zeros((90, 160, 3), np.uint8)
                )
            print(json.dumps(dict(frame=i, camera=0, timestamp_us=stamp)), file=f)
    (root / "timestamps/timestamps_sequence_1.json").write_text(json.dumps(times))
    job = SimpleNamespace(
        id=rid,
        checkpoint={"tracking": 1},
        payload=Registration(
            mode="scout", sources=[dict(camera=0)], start=7800, end=7806
        ),
    )
    playback.prepare(job, SimpleNamespace(scout_root=root))
    dest = playback.ROOT / rid / "1"
    data = json.loads((dest / "0.json").read_text())
    assert data["period"] == 100000
    assert data["timeline"] == [
        [7800, 780000000],
        [7801, 780100000],
        [7804, 780400000],
        [7805, 780500000],
    ]
    with av.open(str(dest / "0.mp4")) as video:
        assert [round(frame.time * 1e6) for frame in video.decode(video=0)] == [
            0,
            100000,
            400000,
            500000,
        ]
    assert not list(dest.glob("*.part"))
