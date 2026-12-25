"""On-demand discovery and registration for configured local archive folders."""

import json
import os
from datetime import UTC, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import text

from app.api.runs import SessionDep
from app.storage.archive import activate_revision, register_segments
from app.storage.discovery import (
    DiscoveryError,
    channel_directories,
    configured_root,
    inspect_video,
    parse_filename_time,
    preview_video,
    safe_candidate,
    scan_folder,
)

router = APIRouter(
    prefix="/v2/sites/{site}/sources/{source}/discovery", tags=["Archive discovery"]
)
Label = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
]
Channel = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
]
RelativePath = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=1024),
]


class Scan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=1000, ge=1, le=5000)


class ImportCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: Channel
    relative_path: RelativePath
    observed_bytes: int = Field(ge=0)
    observed_modified_ns: Annotated[str, StringConstraints(pattern=r"^[0-9]+$")]
    starts_at: AwareDatetime | None = None
    clock_revision: Label | None = None


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: Channel
    relative_path: RelativePath
    observed_bytes: int = Field(ge=0)
    observed_modified_ns: Annotated[str, StringConstraints(pattern=r"^[0-9]+$")]


def verify_observation(path, body):
    stat = path.stat()
    if (
        stat.st_size != body.observed_bytes
        or str(stat.st_mtime_ns) != body.observed_modified_ns
    ):
        raise HTTPException(409, "Candidate changed after the scan; scan again")


def source_config(db, site: UUID, source: UUID):
    row = (
        db.execute(
            text(
                """SELECT s.adapter,s.settings,st.timezone FROM archive_sources s
            JOIN archive_sites st ON st.id=s.site_id
            WHERE s.site_id=:site AND s.id=:source"""
            ),
            {"site": site, "source": source},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Unknown site source")
    if row["adapter"] != "local-folder":
        raise HTTPException(422, "Discovery currently supports local-folder sources")
    settings = row["settings"] or {}
    if not isinstance(settings, dict):
        raise HTTPException(422, "Source settings must be a JSON object")
    return settings, row["timezone"]


def prepare(settings, timezone):
    root = settings.get("root")
    paths = settings.get("channel_paths")
    if not isinstance(root, str) or not isinstance(paths, dict):
        raise HTTPException(
            422,
            "Configure an absolute root and channel_paths in the local-folder source",
        )
    try:
        allowed_root = os.getenv("ARCHIVE_ROOT", "/archive")
        base = configured_root(root, allowed_root)
        folders = channel_directories(base, paths)
    except DiscoveryError as error:
        raise HTTPException(422, str(error)) from error
    return root, paths, folders, allowed_root


@router.post("")
def discover(site: UUID, source: UUID, body: Scan, db: SessionDep):
    """Enumerate configured channel folders without reading video content."""
    settings, timezone = source_config(db, site, source)
    root, paths, _, allowed_root = prepare(settings, timezone)
    try:
        result = scan_folder(
            root,
            paths,
            timezone,
            settings.get("filename_time_format"),
            body.limit,
            allowed_root,
        )
    except DiscoveryError as error:
        raise HTTPException(422, str(error)) from error
    mapped = set(
        db.scalars(
            text(
                "SELECT channel FROM archive_channel_bindings "
                "WHERE site_id=:site AND source_id=:source"
            ),
            {"site": site, "source": source},
        ).all()
    )
    source_files = {
        row["external_key"]: row
        for row in db.execute(
            text(
                """SELECT f.external_key,f.file_bytes,f.modified_ns,f.revision_id,
                    coalesce(r.current_revision,false) AS current_revision
                FROM archive_source_files f LEFT JOIN archive_revision_status r
                    ON r.site_id=f.site_id AND r.revision_id=f.revision_id
                WHERE f.site_id=:site AND f.source_id=:source"""
            ),
            {"site": site, "source": source},
        ).mappings()
    }
    for item in result["candidates"]:
        item["channel_mapped"] = item["channel"] in mapped
        prior = source_files.get(item["relative_path"])
        same_signature = bool(
            prior
            and prior["file_bytes"] == item["bytes"]
            and prior["modified_ns"] == int(item["modified_ns"])
        )
        item["registered"] = bool(same_signature and prior["current_revision"])
        item["changed_since_registration"] = bool(prior and not same_signature)
        item["needs_review"] = bool(
            same_signature and prior and not prior["current_revision"]
        )
    found = {item["relative_path"] for item in result["candidates"]}
    result["missing_registered"] = [
        {"relative_path": path, "revision_id": row["revision_id"]}
        for path, row in source_files.items()
        if path not in found
    ]
    return result


@router.post("/import")
def import_candidate(site: UUID, source: UUID, body: ImportCandidate, db: SessionDep):
    """Hash and probe one reviewed file, then register its confirmed interval."""
    settings, timezone = source_config(db, site, source)
    root, paths, folders, allowed_root = prepare(settings, timezone)
    if body.channel not in folders:
        raise HTTPException(422, "Channel has no configured archive folder")
    try:
        _, path = safe_candidate(root, body.relative_path, allowed_root)
        path.relative_to(folders[body.channel])
        verify_observation(path, body)
        metadata = inspect_video(root, body.relative_path, allowed_root)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except DiscoveryError as error:
        raise HTTPException(422, str(error)) from error

    parsed, _ = parse_filename_time(
        path.stem, settings.get("filename_time_format"), timezone
    )
    start = body.starts_at or parsed
    if start is None:
        raise HTTPException(
            422,
            "Recording time is unknown; provide starts_at with an explicit UTC offset",
        )
    start = start.astimezone(UTC)
    end = start + timedelta(microseconds=metadata["duration_us"])
    binding = db.scalar(
        text(
            """SELECT id FROM archive_channel_bindings
            WHERE site_id=:site AND source_id=:source AND channel=:channel
              AND active @> tstzrange(:starts_at,:ends_at,'[)')"""
        ),
        {
            "site": site,
            "source": source,
            "channel": body.channel,
            "starts_at": start,
            "ends_at": end,
        },
    )
    if binding is None:
        raise HTTPException(422, "No channel assignment covers the recording interval")

    clock_revision = (
        body.clock_revision
        or settings.get("clock_revision")
        or ("filename-time-v1" if parsed else "manual-time-v1")
    )
    raw_time = json.dumps(
        {
            "filename_stem": path.stem,
            "filename_time_format": settings.get("filename_time_format"),
            "site_timezone": timezone,
            "duration_us": metadata["duration_us"],
            "codec": metadata["codec"],
            "width": metadata["width"],
            "height": metadata["height"],
            "fps": metadata["fps"],
        },
        sort_keys=True,
    )
    params = {
        "site": site,
        "source": source,
        "binding": binding,
        "external_key": body.relative_path,
        "fingerprint": metadata["fingerprint"],
        "clock_revision": clock_revision,
        "starts_at": start,
        "ends_at": end,
        "raw_time": raw_time,
        "time_base_num": metadata["time_base_num"],
        "time_base_den": metadata["time_base_den"],
    }
    recording = db.scalar(
        text(
            """INSERT INTO archive_recordings(site_id,source_id,external_key)
            VALUES (:site,:source,:external_key) ON CONFLICT DO NOTHING
            RETURNING id"""
        ),
        params,
    )
    if recording is None:
        recording = db.scalar(
            text(
                """SELECT id FROM archive_recordings WHERE site_id=:site
                AND source_id=:source AND external_key=:external_key"""
            ),
            params,
        )
    params["recording"] = recording
    revision = db.scalar(
        text(
            """INSERT INTO archive_recording_revisions(site_id,recording_id,
                binding_id,source_id,fingerprint,raw_time,time_base_num,time_base_den,
                clock_revision,starts_at,ends_at)
            VALUES (:site,:recording,:binding,:source,:fingerprint,:raw_time,
                :time_base_num,:time_base_den,:clock_revision,:starts_at,:ends_at)
            ON CONFLICT DO NOTHING RETURNING id"""
        ),
        params,
    )
    created = revision is not None
    if revision is None:
        revision = db.scalar(
            text(
                """SELECT r.id FROM archive_recording_revisions r
                JOIN archive_revision_status s ON s.revision_id=r.id
                WHERE r.recording_id=:recording AND r.binding_id=:binding
                  AND r.fingerprint=:fingerprint AND r.clock_revision=:clock_revision
                  AND r.starts_at=:starts_at AND r.ends_at=:ends_at
                  AND s.current_revision"""
            ),
            params,
        )
        if revision is None:
            db.rollback()
            raise HTTPException(409, "Stale recording revision or changed metadata")
    else:
        activate_revision(db, site, revision)
        register_segments(db, site, revision)
    db.execute(
        text(
            """INSERT INTO archive_source_files(
                site_id,source_id,recording_id,external_key,
                file_bytes,modified_ns,fingerprint,revision_id)
            VALUES (:site,:source,:recording,:external_key,:file_bytes,:modified_ns,
                :fingerprint,:revision)
            ON CONFLICT (site_id,source_id,external_key) DO UPDATE SET
                file_bytes=EXCLUDED.file_bytes, modified_ns=EXCLUDED.modified_ns,
                fingerprint=EXCLUDED.fingerprint, revision_id=EXCLUDED.revision_id,
                checked_at=clock_timestamp()"""
        ),
        {
            **params,
            "file_bytes": metadata["bytes"],
            "modified_ns": metadata["modified_ns"],
            "revision": revision,
        },
    )
    db.commit()
    return {
        "recording_id": recording,
        "revision_id": revision,
        "created": created,
        "relative_path": body.relative_path,
        "fingerprint": metadata["fingerprint"],
        "starts_at": start,
        "ends_at": end,
        "duration_us": metadata["duration_us"],
        "media": {
            key: metadata[key] for key in ("codec", "width", "height", "fps", "bytes")
        },
    }


@router.post("/preview")
def preview_candidate(site: UUID, source: UUID, body: Candidate, db: SessionDep):
    """Decode one frame from a reviewed candidate without storing the image."""
    settings, timezone = source_config(db, site, source)
    root, _, folders, allowed_root = prepare(settings, timezone)
    if body.channel not in folders:
        raise HTTPException(422, "Channel has no configured archive folder")
    try:
        _, path = safe_candidate(root, body.relative_path, allowed_root)
        path.relative_to(folders[body.channel])
        verify_observation(path, body)
        return preview_video(root, body.relative_path, allowed_root)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except DiscoveryError as error:
        raise HTTPException(422, str(error)) from error
