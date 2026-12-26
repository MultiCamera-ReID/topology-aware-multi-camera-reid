import pytest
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
