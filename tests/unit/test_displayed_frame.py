"""R10c verifies exact source selection even when a preview drops frames."""

import io
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from types import SimpleNamespace
from uuid import uuid4

import av
import pytest
from app.api import archive_review
from fastapi import HTTPException


def test_preview_uses_first_frame_per_tick_and_keeps_original_time():
    video = SimpleNamespace(start_time=50, time_base=Fraction(1, 1000))
    frames = [
        SimpleNamespace(pts=value) for value in (None, 90, 151, 155, 181, 201, 250)
    ]
    seeks = []
    source = SimpleNamespace(
        seek=lambda value, stream: seeks.append((value, stream)),
        decode=lambda stream: iter(frames),
    )
    selected = list(archive_review.presented_frames(source, video, 0.1, 0.1, 30))
    assert seeks == [(150, video)]
    assert [item[0] for item in selected] == [0, 1]
    assert selected[0][1] is frames[2]
    assert selected[1][1] is frames[5]
    assert [item[2] for item in selected] == pytest.approx([0.101, 0.151])


def test_frame_uses_current_revision_and_rejects_off_tick(tmp_path, monkeypatch):
    from PIL import Image

    path = tmp_path / "sample.mp4"
    with av.open(str(path), "w") as output:
        stream = output.add_stream("libx264", rate=10)
        stream.width, stream.height = 128, 64
        stream.pix_fmt = "yuv420p"
        for index in range(15):
            image = Image.new("RGB", (128, 64), (index * 16,) * 3)
            frame = av.VideoFrame.from_image(image)
            frame.pts = index
            for packet in stream.encode(frame):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)

    start = datetime(2026, 12, 25, tzinfo=UTC)
    recording = {"starts_at": start, "ends_at": start + timedelta(seconds=1.5)}
    site, revision = uuid4(), uuid4()
    db = SimpleNamespace(close=lambda: None)
    calls = []

    def current(owner, key, session):
        calls.append((owner, key))
        return recording

    monkeypatch.setattr(archive_review, "current_recording", current)
    monkeypatch.setattr(archive_review, "source_path", lambda row: path)
    response = archive_review.displayed_frame(site, revision, db, 0.5, 15, 0.3)
    assert calls == [(site, revision)]
    assert response.headers["cache-control"] == "private, no-store"
    observed = datetime.fromisoformat(response.headers["X-Recording-Time"])
    assert observed == start + timedelta(seconds=0.8)
    decoded = Image.open(io.BytesIO(response.body))
    assert decoded.size == (128, 64)
    assert decoded.getpixel((12, 10))[0] == pytest.approx(128, abs=4)
    for instant, code in [(0.31, 422), (1.0, 416)]:
        with pytest.raises(HTTPException) as caught:
            archive_review.displayed_frame(site, revision, db, 0.5, 15, instant)
        assert caught.value.status_code == code

    def missing(*args):
        raise HTTPException(404, "Removed recording")

    monkeypatch.setattr(archive_review, "current_recording", missing)
    with pytest.raises(HTTPException) as caught:
        archive_review.displayed_frame(site, revision, db, 0.5, 15, 0.3)
    assert caught.value.status_code == 404
