"""Review a mounted archive before creating its camera registry entries."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath, PureWindowsPath
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.api.registry import Label, require_site
from app.api.runs import SessionDep
from app.storage.discovery import (
    DiscoveryError,
    configured_root,
    preview_video,
)
from app.storage.guided_archive import MISSING_TIMESTAMP, scan_page

router = APIRouter(prefix="/v2/sites/{site}/archive-setup", tags=["Archive setup"])
LIMIT = 100


class ArchiveRoot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    root: str = Field(min_length=1, max_length=500)
    filename_time_format: str = Field(default="auto", min_length=1, max_length=100)


class MountFile(BaseModel):
    root: str = Field(min_length=1, max_length=500)
    relative_path: str = Field(min_length=1, max_length=1024)


class Mapping(BaseModel):
    folder: Label
    name: Label
    location_id: UUID | None = None
    camera_id: UUID | None = None


class Connect(ArchiveRoot):
    mappings: list[Mapping] = Field(min_length=1, max_length=256)


def mounted_root():
    return os.getenv("ARCHIVE_ROOT", "/archive")


@router.get("/mount")
def mount_info(site: UUID, db: SessionDep):
    require_site(db, site)
    return {
        "root": mounted_root(),
        "display": os.getenv("ARCHIVE_DISPLAY_ROOT") or mounted_root(),
    }


def setup_root(value: str) -> Path:
    """Translate only the installed host prefix. Store the canonical mount path."""
    outside = "Choose the configured recording folder or a folder inside it."
    unavailable = (
        "Recording folder unavailable. Reconnect the drive or share, "
        "check read access and scan again."
    )
    try:
        boundary = configured_root(mounted_root())
    except (DiscoveryError, RuntimeError, ValueError) as error:
        raise DiscoveryError(unavailable) from error
    host = os.getenv("ARCHIVE_DISPLAY_ROOT")
    if "\0" in value or ".." in value.replace("\\", "/").split("/"):
        raise DiscoveryError(outside)
    path = Path(value)
    if host:
        style = PureWindowsPath if PureWindowsPath(host).drive else PurePosixPath
        candidate = style(value)
        prefix = style(host)
        if prefix.is_absolute() and candidate.is_relative_to(prefix):
            path = boundary.joinpath(*candidate.relative_to(prefix).parts)
    if not path.is_relative_to(boundary):
        raise DiscoveryError(outside)
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError, ValueError) as error:
        raise DiscoveryError(unavailable) from error
    if not resolved.is_relative_to(boundary):
        raise DiscoveryError(outside)
    try:
        return configured_root(str(resolved), str(boundary))
    except DiscoveryError as error:
        raise DiscoveryError(unavailable) from error


@router.get("/folders")
def browse_folders(site: UUID, db: SessionDep, path: str | None = None):
    require_site(db, site)
    try:
        boundary = setup_root(mounted_root())
        folder = setup_root(path) if path else boundary
        with os.scandir(folder) as entries:
            names = sorted(
                entry.name for entry in entries
                if entry.is_dir(follow_symlinks=False)
                and not entry.name.startswith(".")
            )
    except DiscoveryError as error:
        raise HTTPException(422, str(error)) from error
    except OSError as error:
        raise HTTPException(
            422, "Reconnect the drive or share and check folder permissions."
        ) from error
    return {
        "path": folder.as_posix(),
        "parent": folder.parent.as_posix() if folder != boundary else None,
        "folders": [
            {"name": name, "path": (folder / name).as_posix()} for name in names[:250]
        ],
        "truncated": len(names) > 250,
    }


class Scan(ArchiveRoot):
    after: str | None = Field(default=None, max_length=1024)
    limit: int = Field(default=LIMIT, ge=1, le=100)


@router.post("/scan")
def scan(site: UUID, body: Scan, db: SessionDep):
    require_site(db, site)
    zone = db.scalar(
        text("SELECT timezone FROM archive_sites WHERE id=:site"), {"site": site}
    )
    try:
        root = setup_root(body.root)
        files, next_path, issues = scan_page(
            root, body.filename_time_format, zone, body.after, body.limit
        )
    except DiscoveryError as error:
        raise HTTPException(422, str(error)) from error
    keys = [item["relative_path"] for item in files]
    prior = {
        row["external_key"]: row
        for row in db.execute(
            text("""
            SELECT f.external_key,f.file_bytes,f.modified_ns,
                   r.available,r.current_revision
            FROM archive_source_files f
            JOIN archive_sources s ON s.id=f.source_id AND s.site_id=f.site_id
            LEFT JOIN archive_revision_status r ON r.revision_id=f.revision_id
            WHERE f.site_id=:site AND s.settings->>'root'=:root
              AND f.external_key=ANY(CAST(:keys AS text[]))
        """),
            {"site": site, "root": root.as_posix(), "keys": keys},
        ).mappings()
    }
    saved = db.execute(
        text("""
        SELECT b.channel,c.id,c.name,c.location_id
        FROM archive_sources s JOIN archive_channel_bindings b ON b.source_id=s.id
        JOIN archive_cameras c ON c.id=b.camera_id
        WHERE s.site_id=:site AND s.settings->>'root'=:root
        ORDER BY lower(b.active),b.id
    """),
        {"site": site, "root": root.as_posix()},
    ).mappings()
    names = {row["channel"]: row for row in saved}
    locations = (
        db.execute(
            text("SELECT id,name FROM archive_locations WHERE site_id=:site"),
            {"site": site},
        )
        .mappings()
        .all()
    )
    cameras = {}
    for item in files:
        folder = item["folder"]
        existing = names.get(folder)
        if folder and folder not in cameras:
            parents = {part.casefold() for part in Path(folder).parts[:-1]}
            matching = [
                row["id"] for row in locations if row["name"].casefold() in parents
            ]
            cameras[folder] = {
                "folder": folder,
                "sample": item["relative_path"],
                "name": existing["name"] if existing else folder,
                "location_id": existing["location_id"]
                if existing
                else (matching[0] if len(matching) == 1 else None),
                "saved": existing is not None,
                "camera_id": existing["id"] if existing else None,
            }
        known = prior.get(item["relative_path"])
        item["registered"] = bool(
            known
            and known["current_revision"]
            and known["available"]
            and known["file_bytes"] == item["observed_bytes"]
            and str(known["modified_ns"]) == item["observed_modified_ns"]
        )
        item["needs_review"] = bool(known and not item["registered"])
        item["missing_time"] = item["issue"] == MISSING_TIMESTAMP
    return {
        "root": root.as_posix(),
        "cameras": list(cameras.values()),
        "files": files,
        "next_path": next_path,
        "truncated": next_path is not None,
        "timezone": zone,
        "issues": issues,
    }


@router.post("/preview")
def preview(site: UUID, body: MountFile, db: SessionDep):
    require_site(db, site)
    try:
        return preview_video(body.root, body.relative_path, mounted_root())
    except DiscoveryError as error:
        raise HTTPException(422, str(error)) from error


@router.post("/connect")
def connect(site: UUID, body: Connect, db: SessionDep):
    source = connect_source(site, body, db)
    db.commit()
    return {"source_id": source}


def connect_source(site, body, db):
    require_site(db, site, lock=True)
    paths = {mapping.folder: mapping.folder for mapping in body.mappings}
    from app.storage.guided_archive import camera_folder

    if any(
        camera_folder(Path(folder) / "sample.mp4") != folder
        or Path(folder).is_absolute()
        or ".." in Path(folder).parts
        for folder in paths
    ):
        raise HTTPException(422, "Choose valid camera folders from the scan.")
    if len(paths) != len(body.mappings):
        raise HTTPException(422, "Each camera folder can be mapped once")
    try:
        root = configured_root(body.root, mounted_root())
    except DiscoveryError as error:
        raise HTTPException(422, str(error)) from error
    sources = (
        db.execute(
            text("""
        SELECT id,settings FROM archive_sources
        WHERE site_id=:site AND adapter='local-folder'
    """),
            {"site": site},
        )
        .mappings()
        .all()
    )
    matches = [
        row for row in sources if Path(row["settings"]["root"]).resolve() == root
    ]
    if len(matches) > 1 or (matches and not matches[0]["settings"].get("guided_setup")):
        raise HTTPException(
            409, "This root is already connected. Use the existing source to scan it."
        )
    current = matches[0] if matches else None
    settings = (
        dict(current["settings"])
        if current
        else {
            "root": root.as_posix(),
            "guided_setup": True,
            "automatic_indexing": True,
            "clock_revision": "guided-filename-v1",
        }
    )
    if current and settings["filename_time_format"] != body.filename_time_format:
        raise HTTPException(
            409, "Use the saved filename format when reconnecting this archive."
        )
    settings["filename_time_format"] = body.filename_time_format
    settings["channel_paths"] = {**settings.get("channel_paths", {}), **paths}
    settings["guided_layout"] = 2
    params = {"site": site, "settings": json.dumps(settings)}
    if current:
        source = current["id"]
        db.execute(
            text("""
            UPDATE archive_sources SET settings=CAST(:settings AS jsonb)
            WHERE site_id=:site AND id=:source
        """),
            {**params, "source": source},
        )
    else:
        source = db.scalar(
            text("""
            INSERT INTO archive_sources(site_id,adapter,settings)
            VALUES(:site,'local-folder',CAST(:settings AS jsonb)) RETURNING id
        """),
            params,
        )
    for mapping in body.mappings:
        key = {"site": site, "source": source, "channel": mapping.folder}
        exists = db.scalar(
            text("""
            SELECT id FROM archive_channel_bindings
            WHERE site_id=:site AND source_id=:source AND channel=:channel LIMIT 1
        """),
            key,
        )
        if exists:
            continue
        if mapping.location_id and not db.scalar(
            text("""
            SELECT id FROM archive_locations WHERE site_id=:site AND id=:location
        """),
            {"site": site, "location": mapping.location_id},
        ):
            raise HTTPException(422, "Choose a location from this site")
        camera = mapping.camera_id
        if camera and not db.scalar(
            text("""
            SELECT id FROM archive_cameras WHERE site_id=:site AND id=:camera
        """),
            {"site": site, "camera": camera},
        ):
            raise HTTPException(422, "Choose a camera from this site")
        if camera is None:
            camera = db.scalar(
                text("""
            INSERT INTO archive_cameras(site_id,name,location_id)
            VALUES(:site,:name,:location_id) RETURNING id
        """),
                {"site": site, **mapping.model_dump()},
            )
        db.execute(
            text("""
            INSERT INTO archive_channel_bindings
                (site_id,source_id,channel,camera_id,active)
            VALUES(:site,:source,:channel,:camera,tstzrange(:start,NULL,'[)'))
        """),
            {**key, "camera": camera, "start": datetime(1970, 1, 1, tzinfo=UTC)},
        )
    db.execute(
        text("""
        INSERT INTO archive_discovery_settings(site_id,source_id,enabled)
        VALUES(:site,:source,:enabled) ON CONFLICT DO NOTHING
    """),
        {"site": site, "source": source, "enabled": not current},
    )
    return source
