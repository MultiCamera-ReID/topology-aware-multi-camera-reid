from pathlib import Path

import pytest
from app.api.archive_setup import setup_root
from app.storage.discovery import DiscoveryError
from app.storage.guided_archive import MISSING_TIMESTAMP, recording_time


@pytest.fixture
def mount(tmp_path, monkeypatch):
    base = tmp_path / "mounted"
    (base / "Front gate").mkdir(parents=True)
    monkeypatch.setenv("ARCHIVE_ROOT", str(base))
    monkeypatch.setenv("ARCHIVE_DISPLAY_ROOT", r"D:\Site recordings")
    return base.resolve()


def test_root_aliases(mount, monkeypatch):
    assert setup_root("d:/site recordings/") == mount
    assert setup_root(r"D:\Site recordings\Front gate") == mount / "Front gate"
    assert setup_root(mount.as_posix()) == mount
    monkeypatch.setenv("ARCHIVE_DISPLAY_ROOT", r"\\nas\share\recordings")
    assert setup_root(r"\\nas\share\recordings\Front gate") == mount / "Front gate"
    monkeypatch.setenv("ARCHIVE_DISPLAY_ROOT", "/srv/recordings")
    assert setup_root("/srv/recordings/Front gate") == mount / "Front gate"
    monkeypatch.delenv("ARCHIVE_DISPLAY_ROOT")
    assert setup_root(mount.as_posix()) == mount


@pytest.mark.parametrize(
    "value",
    [
        r"D:\Site recordings old",
        r"E:\Site recordings",
        "relative",
        r"D:\Site recordings\..\Site recordings",
        "/etc",
        "folder\x00",
    ],
)
def test_outside_or_unsafe(mount, value):
    with pytest.raises(DiscoveryError, match="configured recording folder"):
        setup_root(value)


def test_unavailable(mount):
    with pytest.raises(DiscoveryError, match="Reconnect"):
        setup_root(r"D:\Site recordings\missing")
    mount.rename(mount.with_name("disconnected"))
    with pytest.raises(DiscoveryError, match="Reconnect"):
        setup_root(r"D:\Site recordings")


def test_link_escape(mount, monkeypatch):
    # Simulate a resolved external target even on hosts without symlink rights.
    target = mount / "Front gate"
    resolve = Path.resolve
    monkeypatch.setattr(
        Path,
        "resolve",
        lambda p, **kw: mount.parent if p == target else resolve(p, **kw),
    )
    with pytest.raises(DiscoveryError, match="configured recording folder"):
        setup_root(r"D:\Site recordings\Front gate")


def test_conflicting_clock_is_not_a_missing_clock():
    assert recording_time(Path("cam_0/sequence1_cam_0.mp4"), "auto", "UTC") == (
        None,
        MISSING_TIMESTAMP,
    )
    for relative in (
        "20261225/20261226/cam_0/sequence1_cam_0.mp4",
        "20261225/cam_0/cam_0_20261226_120000.mp4",
        "cam_0/CH01_20261225_250000.mp4",
        "cam_0/123456.mp4",
    ):
        start, issue = recording_time(Path(relative), "auto", "UTC")
        assert start is None and issue and issue != MISSING_TIMESTAMP
