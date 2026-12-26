"""Resolve V2 evidence locators against the deployment's media directory."""

import os
from pathlib import Path, PurePosixPath


def media_root() -> Path:
    return Path(os.getenv("ARCHIVE_MEDIA_ROOT") or "artifacts/v2_media").resolve()


def media_path(locator: str, site) -> Path:
    parts = PurePosixPath(locator).parts
    if (
        len(parts) < 3
        or parts[:2] != ("v2_media", str(site))
        or ".." in parts
        or "\\" in locator
        or ":" in locator
        or PurePosixPath(locator).suffix.lower() != ".jpg"
    ):
        raise ValueError("Invalid archive media locator")
    root = media_root()
    path = root.joinpath(*parts[1:])
    if path.resolve() != path:
        raise ValueError("Archive media locator traverses a link")
    return path
