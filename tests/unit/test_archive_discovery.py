from pathlib import Path

import av
import numpy as np
import pytest
from app.storage.discovery import (
    DiscoveryError,
    inspect_video,
    parse_filename_time,
    preview_video,
    safe_candidate,
    scan_folder,
)


def make_video(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with av.open(str(path), mode="w", format="mp4") as container:
        stream = container.add_stream("mpeg4", rate=10)
        stream.width = 160
        stream.height = 96
        stream.pix_fmt = "yuv420p"
        for index in range(10):
            image = np.full((96, 160, 3), index * 10, dtype=np.uint8)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)


def test_folder_scan_uses_configured_channel_and_filename_time(tmp_path):
    make_video(tmp_path / "CAM01" / "20260102_101200.mp4")
    (tmp_path / "CAM01" / "notes.txt").write_text("ignored")
    (tmp_path / "CAM01" / "unknown.mp4").write_bytes(b"not opened during scan")

    result = scan_folder(
        str(tmp_path),
        {"1": "CAM01"},
        "Asia/Kolkata",
        "%Y%m%d_%H%M%S",
    )

    assert result["candidate_count"] == 2
    known = next(row for row in result["candidates"] if row["time_issue"] is None)
    assert known["relative_path"] == "CAM01/20260102_101200.mp4"
    assert known["starts_at"] == "2026-01-02T04:42:00+00:00"
    assert (
        next(row for row in result["candidates"] if row["time_issue"])["starts_at"]
        is None
    )


def test_folder_scan_pages_candidates_without_duplicates(tmp_path):
    for _, name in (("1", "cam1"), ("2", "cam2")):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "part.mp4").write_bytes(b"listed without decode")

    first = scan_folder(str(tmp_path), {"1": "cam1", "2": "cam2"}, "UTC", None, limit=1)
    assert first["candidate_count"] == 1
    assert first["returned_count"] == 1
    assert first["truncated"] is True
    second = scan_folder(
        str(tmp_path),
        {"1": "cam1", "2": "cam2"},
        "UTC",
        None,
        limit=1,
        after_channel=first["next_cursor"]["channel"],
        after_path=first["next_cursor"]["path"],
    )
    assert second["candidate_count"] == 1
    assert second["returned_count"] == 1
    assert second["truncated"] is False
    assert (
        first["candidates"][0]["relative_path"]
        != second["candidates"][0]["relative_path"]
    )


def test_scan_requires_explicit_channel_paths_and_stays_under_root(tmp_path):
    (tmp_path / "CAM01").mkdir()
    with pytest.raises(DiscoveryError, match="channel_paths"):
        scan_folder(str(tmp_path), {}, "UTC", None)
    with pytest.raises(DiscoveryError, match="outside the root"):
        scan_folder(str(tmp_path), {"1": "../outside"}, "UTC", None)
    with pytest.raises(DiscoveryError, match="inside the configured root"):
        safe_candidate(str(tmp_path), "../outside.mp4")


def test_configured_root_must_be_inside_the_server_mount(tmp_path):
    allowed = tmp_path / "mounted"
    allowed.mkdir()
    permitted = allowed / "site-a"
    permitted.mkdir()
    elsewhere = tmp_path / "private"
    elsewhere.mkdir()
    assert (
        scan_folder(str(permitted), {"1": "."}, "UTC", None, allowed_root=str(allowed))[
            "channels_scanned"
        ]
        == 1
    )
    with pytest.raises(DiscoveryError, match="mounted archive root"):
        scan_folder(str(elsewhere), {"1": "."}, "UTC", None, allowed_root=str(allowed))


def test_filename_times_flag_ambiguous_daylight_transition():
    parsed, issue = parse_filename_time(
        "20261101_013000", "%Y%m%d_%H%M%S", "America/New_York"
    )
    assert parsed is None
    assert "ambiguous" in issue


def test_selected_video_is_hashed_and_probed(tmp_path):
    path = tmp_path / "CAM01" / "clip.mp4"
    make_video(path)
    info = inspect_video(str(tmp_path), "CAM01/clip.mp4")
    assert (
        info["fingerprint"]
        == inspect_video(str(tmp_path), "CAM01/clip.mp4")["fingerprint"]
    )
    assert info["duration_us"] == 1_000_000
    assert info["codec"] == "mpeg4"
    assert (info["width"], info["height"]) == (160, 96)
    preview = preview_video(str(tmp_path), "CAM01/clip.mp4")
    assert preview["duration_us"] == 1_000_000
    assert len(preview["jpeg_base64"]) > 100
