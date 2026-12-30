from datetime import UTC, datetime
from pathlib import Path

from app.storage.guided_archive import camera_folder, recording_time, scan_page


def test_camera_prefixed_timestamps_keep_clock_checks():
    for stem in ("cam_0_20261225_120000", "CH02-20261225-120000", "20261225120000"):
        video = Path("cam/20261225") / (stem + ".mp4")
        assert recording_time(video, "auto", "Asia/Kolkata") == (
            datetime(2026, 12, 25, 6, 30, tzinfo=UTC),
            None,
        )
    for stem in (
        "cam_0_20261226_120000",
        "sequence1_cam_0",
        "CH02_20261225_120000_130000",
        "cam_0_20261225_250000",
    ):
        assert (
            recording_time(Path("cam/20261225") / (stem + ".mp4"), "auto", "UTC")[0]
            is None
        )


def test_camera_keys_preserve_recorder_and_ignore_date():
    first = Path("NVR-A/2026-12-24/CH01/090000.mp4")
    later = Path("NVR-A/CH01/20261225/090000.mp4")
    other = Path("NVR-B/20261225/CH01/090000.mp4")
    assert camera_folder(first) == camera_folder(later) == "NVR-A/CH01"
    assert camera_folder(other) == "NVR-B/CH01"
    nested = Path("NVR-A/2026/12/24/CH01/090000.mp4")
    assert camera_folder(nested) == "NVR-A/CH01"
    assert recording_time(nested, "auto", "UTC")[0] == datetime(
        2026, 12, 24, 9, 0, tzinfo=UTC
    )
    assert camera_folder(Path("20261225/090000.mp4")) is None


def test_time_only_names_use_folder_date_and_site_zone():
    path = Path("NVR-A/2026-12-24/CH01/090000.mp4")
    assert recording_time(path, "%H%M%S", "Asia/Kolkata") == (
        datetime(2026, 12, 24, 3, 30, tzinfo=UTC),
        None,
    )
    conflict = path.with_name("20261225_090000.mp4")
    start, reason = recording_time(conflict, "%Y%m%d_%H%M%S", "Asia/Kolkata")
    assert start is None and "disagree" in reason
    ambiguous = Path("cam/2026-11-01/013000.mp4")
    start, reason = recording_time(ambiguous, "%H%M%S", "America/New_York")
    assert start is None and "ambiguous" in reason


def test_page_continues_when_cursor_file_disappears(tmp_path):
    channel = tmp_path / "camera"
    channel.mkdir()
    for name in ("20261224_090000.mp4", "20261224_091000.mp4", "20261224_092000.mp4"):
        (channel / name).touch()
    first, cursor, _ = scan_page(tmp_path, "%Y%m%d_%H%M%S", "UTC", None, 1)
    assert cursor == first[0]["relative_path"]
    (tmp_path / cursor).unlink()
    remaining, next_path, _ = scan_page(tmp_path, "%Y%m%d_%H%M%S", "UTC", cursor, 2)
    assert [item["starts_at"].minute for item in remaining] == [10, 20]
    assert next_path is None
