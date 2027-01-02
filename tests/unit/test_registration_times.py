"""Validate registration times before creating archive sources or camera bindings."""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.api import archive_imports, discovery
from fastapi import HTTPException


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2027, 1, 1, tzinfo=UTC).astimezone(tz)


def batch(names):
    return archive_imports.Batch(
        root="/archive",
        mappings=[dict(folder="cam", name="Camera")],
        timezone="Asia/Kolkata",
        files=[
            dict(
                channel="cam",
                relative_path="cam/" + name,
                observed_bytes=1,
                observed_modified_ns="1",
            )
            for name in names
        ],
    )


@pytest.mark.parametrize("kind", ["shared", "mixed", "filename", "exact", "relative"])
def test_reject_before_registration(kind, monkeypatch):
    db = MagicMock()
    db.scalar.return_value = "Asia/Kolkata"
    monkeypatch.setattr(archive_imports, "require_site", MagicMock())
    connect = MagicMock()
    monkeypatch.setattr(archive_imports, "connect_source", connect)
    if kind != "relative":
        monkeypatch.setattr(archive_imports, "datetime", Clock)
    data = batch(["20270101_052959.mp4", "20270101_053001.mp4"])
    if kind in ("shared", "mixed"):
        for file in data.files:
            data.local_times[file.relative_path] = datetime(2027, 1, 30)
        if kind == "mixed":
            data.local_times[data.files[0].relative_path] = datetime(2026, 12, 30)
    if kind in ("relative", "exact"):
        data.files[1].starts_at = (
            datetime.now(UTC) + timedelta(days=1)
            if kind == "relative"
            else Clock.now(UTC)
        )
    with pytest.raises(HTTPException, match="future") as error:
        archive_imports.enqueue(uuid4(), data, db)
    assert error.value.status_code == 422
    connect.assert_not_called()
    db.execute.assert_not_called()
    db.commit.assert_not_called()
    if kind == "filename":
        assert data.files[0].starts_at == Clock.now(UTC) - timedelta(seconds=1)


def test_duration_still_checked_after_probe(monkeypatch, tmp_path):
    db = MagicMock()
    data = batch(["sample.mp4"])
    item = data.files[0]
    item.starts_at = Clock.now(UTC) - timedelta(seconds=2)
    monkeypatch.setattr(discovery, "datetime", Clock)
    monkeypatch.setattr(
        discovery, "source_config", lambda *a: ({"guided_setup": True}, "UTC")
    )
    monkeypatch.setattr(
        discovery, "prepare", lambda *a: (tmp_path, [], ["cam"], tmp_path)
    )
    monkeypatch.setattr(
        discovery,
        "safe_candidate",
        lambda *a: (tmp_path, tmp_path / item.relative_path),
    )
    monkeypatch.setattr(discovery, "check_channel_path", MagicMock())
    monkeypatch.setattr(discovery, "verify_observation", MagicMock())
    probe = MagicMock(
        return_value={"duration_us": 6000000, "bytes": 1, "modified_ns": 1}
    )
    monkeypatch.setattr(discovery, "inspect_video", probe)
    with pytest.raises(HTTPException, match="Recording end is in the future"):
        discovery.register_candidate(uuid4(), uuid4(), item, db)
    probe.assert_called_once()
    db.execute.assert_not_called()
