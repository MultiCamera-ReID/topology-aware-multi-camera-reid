from types import SimpleNamespace
from uuid import uuid4

import pytest
from starlette.requests import Request

from app.api import archive_review
from app.core.archive_media import media_path


def test_configured_media_root_preserves_existing_locator(tmp_path, monkeypatch):
    root = tmp_path / "preview"
    monkeypatch.setenv("ARCHIVE_MEDIA_ROOT", str(root))
    locator = "v2_media/site/segment/attempt/person.jpg"
    assert media_path(locator, "site") == root / "site/segment/attempt/person.jpg"


@pytest.mark.parametrize(
    "locator",
    [
        "v2_media/another-site/person.jpg",
        "v2_media/site/../../person.jpg",
        r"v2_media/site/..\person.jpg",
        "v2_media/site/person.jpg:stream",
        "/v2_media/site/person.jpg",
        "v2_media/site/person.mp4",
    ],
)
def test_invalid_locator_cannot_escape_site(locator, tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_MEDIA_ROOT", str(tmp_path))
    with pytest.raises(ValueError):
        media_path(locator, "site")


@pytest.mark.parametrize(
    ("header", "expected_end"),
    [
        (b"bytes=0-", 2 * 1024 * 1024 - 1),
        (b"bytes=444000000-", 444000000 + 32 * 1024 * 1024 - 1),
    ],
)
def test_stream_recording_bounds_open_ended_range(header, expected_end, tmp_path, monkeypatch):
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"ftypmp42")
    monkeypatch.setattr(
        archive_review,
        "current_recording",
        lambda *_args: {"raw_time": False},
    )
    monkeypatch.setattr(archive_review, "source_path", lambda _row: clip)
    monkeypatch.setattr(archive_review, "browser_ready", lambda *_args: True)

    scope = {"type": "http", "method": "GET", "path": "/stream", "headers": [(b"range", header)]}
    request = Request(scope)
    db = SimpleNamespace(close=lambda: None)
    response = archive_review.stream_recording(uuid4(), uuid4(), request, db)
    assert response.chunk_size == (128 if header == b"bytes=0-" else 512) * 1024

    assert dict(request.scope["headers"])[b"range"] == f"bytes={header.decode().split('=')[1].rstrip('-')}-{expected_end}".encode()
