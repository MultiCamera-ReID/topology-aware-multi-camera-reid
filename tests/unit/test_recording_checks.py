from unittest.mock import Mock

import pytest
from app.storage import scheduler


@pytest.fixture
def recording(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_ROOT", str(tmp_path))
    folder = tmp_path / "cam_0"
    folder.mkdir()
    video = folder / "person.mp4"
    video.write_bytes(b"test")
    return {
        "adapter": "local-folder",
        "settings": {"root": str(tmp_path), "channel_paths": {"0": "cam_0"}},
        "channel": "0",
        "external_key": "cam_0/person.mp4",
        "file_bytes": 4,
        "modified_ns": video.stat().st_mtime_ns,
        "fingerprint": "current",
        "content_fingerprint": "current",
        "file_revision_id": 1,
        "revision_id": 1,
    }


def test_batch_order_and_fresh_inspection(recording, tmp_path, monkeypatch):
    root = Mock(wraps=scheduler.configured_root)
    monkeypatch.setattr(scheduler, "configured_root", root)
    rows = [dict(recording, index=i) for i in range(67)]
    rows[32]["external_key"] = "cam_0/missing.mp4"
    checks = list(scheduler._recording_checks(rows))
    assert [row for row, _ in checks] == rows
    assert [row["index"] for row, issue in checks if issue] == [32]
    assert root.call_count == 1
    (tmp_path / recording["external_key"]).write_bytes(b"changed")
    assert next(scheduler._recording_checks([recording]))[1]
    assert root.call_count == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"external_key": "../cam_0/person.mp4"},
        {"file_revision_id": 2},
        {"fingerprint": "different"},
        {"modified_ns": 0},
        {"channel": "other"},
        {"adapter": "unsupported"},
        {"settings": {"root": ""}},
    ],
)
def test_invalid_recording_does_not_hide_others(recording, changes):
    rows = [dict(recording, **changes), recording]
    bad, good = scheduler._recording_checks(rows)
    assert bad[1]
    assert good[1] is None


def test_mount_boundary_is_rechecked(recording, tmp_path, monkeypatch):
    assert next(scheduler._recording_checks([recording]))[1] is None
    monkeypatch.setenv("ARCHIVE_ROOT", str(tmp_path / "cam_0"))
    assert next(scheduler._recording_checks([recording]))[1]
