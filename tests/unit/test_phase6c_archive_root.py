"""Archive worker input roots for Docker and the native Windows API."""

import os

import pytest
from scripts.processing.archive_worker import archive_path


def test_container_and_host_boundaries(tmp_path, monkeypatch):
    host = tmp_path / "library"
    host.mkdir()
    monkeypatch.setenv("ARCHIVE_HOST_ROOT", str(host))
    assert archive_path("/archive/cam", "film.mp4") == (
        host / "cam",
        host / "cam/film.mp4",
    )
    for bad in (
        "/archive/../other",
        "/outside",
        str(tmp_path / "elsewhere"),
        "library",
    ):
        with pytest.raises(ValueError):
            archive_path(bad, "film.mp4")
    for key in ("../film.mp4", "/other/film.mp4"):
        with pytest.raises(ValueError):
            archive_path("/archive/cam", key)


@pytest.mark.skipif(os.name != "nt", reason="Native Windows API")
def test_native_requires_configured_root(tmp_path, monkeypatch):
    monkeypatch.delenv("ARCHIVE_HOST_ROOT", raising=False)
    with pytest.raises(ValueError):
        archive_path(str(tmp_path), "film.mp4")
    monkeypatch.setenv("ARCHIVE_HOST_ROOT", str(tmp_path))
    for folder in (tmp_path, tmp_path / "cam0"):
        assert archive_path(str(folder), "recording.mp4") == (
            folder,
            folder / "recording.mp4",
        )
    with pytest.raises(ValueError):
        archive_path(str(tmp_path), str(tmp_path.parent / "outside.mp4"))
