"""On-demand discovery and registration for configured local archive folders."""

import json
import os
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from sqlalchemy import text

from app.api.runs import SessionDep
from app.storage.archive import activate_revision, register_segments
from app.storage.discovery import (
    VIDEO_EXTENSIONS,
    DiscoveryError,
    channel_directories,
    check_channel_path,
    configured_root,
    inspect_video,
    parse_filename_time,
    preview_video,
    safe_candidate,
    scan_folder,
)
from app.storage.guided_archive import recording_time, scan_page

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
    after_channel: Channel | None = None
    after_path: RelativePath | None = None

    @model_validator(mode="after")
    def cursor_pair(self):
        if (self.after_channel is None) != (self.after_path is None):
            raise ValueError("Supply both cursor fields or neither")
        return self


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


class Reconcile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=1000, ge=1, le=5000)
    after_path: RelativePath | None = None


@router.get("/capabilities")
def capabilities(site: UUID, source: UUID, db: SessionDep):
    """Report local-folder adapter support and mounted-root availability."""
    settings, timezone = source_config(db, site, source)
    try:
        _, _, folders, _ = prepare(settings, timezone)
        root_available = True
        channel_count = len(folders)
    except HTTPException:
        root_available = False
        channel_count = 0
    return {
        "adapter": "local-folder",
        "read_only": True,
        "root_available": root_available,
        "configured_channels": channel_count,
        "supports_scan": True,
        "supports_preview": True,
        "supports_video_probe": True,
        "supports_fingerprint": True,
        "supports_recording_import": True,
        "supports_remote_recorder_api": False,
        "supported_extensions": sorted(VIDEO_EXTENSIONS),
    }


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
        folders = (
            paths if settings.get("guided_setup") else channel_directories(base, paths)
        )
    except DiscoveryError as error:
        raise HTTPException(422, str(error)) from error
    return root, paths, folders, allowed_root


@router.post("")
def discover(site: UUID, source: UUID, body: Scan, db: SessionDep):
    """Enumerate configured channel folders without reading video content."""
    settings, timezone = source_config(db, site, source)
    root, paths, _, allowed_root = prepare(settings, timezone)
    try:
        if settings.get("guided_setup"):
            base = configured_root(root, allowed_root)
            page, next_path, issues = scan_page(
                base,
                settings.get("filename_time_format", ""),
                timezone,
                body.after_path,
                body.limit,
            )
            result = {
                "candidate_count": len(page),
                "truncated": next_path is not None,
                "next_cursor": {"channel": "guided", "path": next_path}
                if next_path
                else None,
                "candidates": [
                    {
                        "channel": item["folder"] or "(unmapped)",
                        "relative_path": item["relative_path"],
                        "bytes": item["observed_bytes"],
                        "modified_ns": item["observed_modified_ns"],
                        "starts_at": item["starts_at"],
                        "time_issue": item["issue"],
                    }
                    for item in page
                ],
                "issues": [
                    {
                        "channel": "Archive",
                        "file": item["path"],
                        "reason": item["reason"],
                    }
                    for item in issues
                ],
            }
        else:
            result = scan_folder(
                root,
                paths,
                timezone,
                settings.get("filename_time_format"),
                body.limit,
                allowed_root,
                body.after_channel,
                body.after_path,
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
    paths_in_page = [item["relative_path"] for item in result["candidates"]]
    source_files = {}
    if paths_in_page:
        source_files = {
            row["external_key"]: row
            for row in db.execute(
                text(
                    """SELECT f.external_key,f.file_bytes,f.modified_ns,
                        coalesce(r.current_revision,false) AS current_revision
                    FROM archive_source_files f LEFT JOIN archive_revision_status r
                        ON r.site_id=f.site_id AND r.revision_id=f.revision_id
                    WHERE f.site_id=:site AND f.source_id=:source
                      AND f.external_key=ANY(CAST(:paths AS text[]))"""
                ),
                {"site": site, "source": source, "paths": paths_in_page},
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
    return result


@router.post("/import")
def import_candidate(site: UUID, source: UUID, body: ImportCandidate, db: SessionDep):
    return register_candidate(site, source, body, db, commit=True)


def register_candidate(site, source, body, db, *, commit=False):
    """Hash and probe one reviewed file, then register its confirmed interval."""
    settings, timezone = source_config(db, site, source)
    root, paths, folders, allowed_root = prepare(settings, timezone)
    if body.channel not in folders:
        raise HTTPException(422, "Channel has no configured archive folder")
    try:
        base, path = safe_candidate(root, body.relative_path, allowed_root)
        check_channel_path(base, path, body.channel, settings)
        verify_observation(path, body)
        metadata = inspect_video(root, body.relative_path, allowed_root)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except (DiscoveryError, OSError) as error:
        raise HTTPException(422, str(error)) from error

    if settings.get("guided_setup"):
        parsed, _ = recording_time(
            path.relative_to(base), settings.get("filename_time_format", ""), timezone
        )
    else:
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
    if settings.get("guided_setup"):
        if (metadata["bytes"], str(metadata["modified_ns"])) != (
            body.observed_bytes,
            body.observed_modified_ns,
        ):
            raise HTTPException(409, "Candidate changed after the scan; scan again")
        if end > datetime.now(UTC):
            raise HTTPException(
                422, "Recording end is in the future. Check the recording time."
            )
        # Serialize imports for this camera before checking its current intervals.
        camera = db.scalar(
            text("""
            SELECT c.id FROM archive_cameras c
            JOIN archive_channel_bindings b ON b.site_id=c.site_id AND b.camera_id=c.id
            WHERE b.site_id=:site AND b.id=:binding FOR UPDATE OF c
        """),
            {"site": site, "binding": binding},
        )
        conflict = db.scalar(
            text("""
            SELECT a.external_key FROM archive_recording_revisions r
            JOIN archive_revision_status st
                ON st.revision_id=r.id AND st.current_revision
            JOIN archive_recordings a ON a.id=r.recording_id
            JOIN archive_channel_bindings b ON b.id=r.binding_id
            WHERE r.site_id=:site AND b.camera_id=:camera AND st.available
              AND r.starts_at<:end AND r.ends_at>:start
              AND (a.source_id<>:source OR a.external_key<>:path)
            LIMIT 1
        """),
            {
                "site": site,
                "camera": camera,
                "start": start,
                "end": end,
                "source": source,
                "path": body.relative_path,
            },
        )
        if conflict:
            raise HTTPException(409, f"Recording overlaps {conflict} on this camera.")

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
            raise HTTPException(409, "Stale recording revision or changed metadata")
    else:
        activate_revision(db, site, revision)
        register_segments(db, site, revision)
        db.execute(
            text("""
            UPDATE archive_index_schedules schedule
            SET start_after=r.starts_at
            FROM archive_recording_revisions r
            JOIN archive_channel_bindings b ON b.id=r.binding_id
            WHERE r.id=:revision AND schedule.site_id=r.site_id
              AND schedule.source_id=r.source_id AND schedule.camera_id=b.camera_id
              AND schedule.automatic AND r.starts_at<schedule.start_after
            """),
            {"revision": revision},
        )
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
    if commit:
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


@router.post("/reconcile")
def reconcile_source(site: UUID, source: UUID, body: Reconcile, db: SessionDep):
    """Check prior catalogue paths without altering recording availability."""
    settings, timezone = source_config(db, site, source)
    root, _, _, allowed_root = prepare(settings, timezone)
    rows = (
        db.execute(
            text(
                """SELECT f.external_key,f.file_bytes,f.modified_ns,f.revision_id,
                coalesce(r.current_revision,false) AS current_revision
            FROM archive_source_files f LEFT JOIN archive_revision_status r
                ON r.site_id=f.site_id AND r.revision_id=f.revision_id
            WHERE f.site_id=:site AND f.source_id=:source
              AND (
                CAST(:after_path AS text) IS NULL
                OR f.external_key>CAST(:after_path AS text)
              )
            ORDER BY f.external_key LIMIT :limit_plus_one"""
            ),
            {
                "site": site,
                "source": source,
                "after_path": body.after_path,
                "limit_plus_one": body.limit + 1,
            },
        )
        .mappings()
        .all()
    )
    has_more = len(rows) > body.limit
    rows = rows[: body.limit]
    missing = []
    changed = []
    needs_review = []
    for row in rows:
        try:
            _, path = safe_candidate(root, row["external_key"], allowed_root)
            stat = path.stat()
        except (DiscoveryError, OSError):
            missing.append(
                {
                    "relative_path": row["external_key"],
                    "revision_id": row["revision_id"],
                }
            )
            continue
        same_signature = (
            stat.st_size == row["file_bytes"] and stat.st_mtime_ns == row["modified_ns"]
        )
        if not same_signature:
            changed.append(
                {
                    "relative_path": row["external_key"],
                    "revision_id": row["revision_id"],
                }
            )
        elif not row["current_revision"]:
            needs_review.append(
                {
                    "relative_path": row["external_key"],
                    "revision_id": row["revision_id"],
                }
            )
    return {
        "checked_count": len(rows),
        "missing": missing,
        "changed": changed,
        "needs_review": needs_review,
        "has_more": has_more,
        "next_cursor": rows[-1]["external_key"] if has_more and rows else None,
    }


@router.post("/preview")
def preview_candidate(site: UUID, source: UUID, body: Candidate, db: SessionDep):
    """Decode one frame from a reviewed candidate without storing the image."""
    settings, timezone = source_config(db, site, source)
    root, _, folders, allowed_root = prepare(settings, timezone)
    if body.channel not in folders:
        raise HTTPException(422, "Channel has no configured archive folder")
    try:
        base, path = safe_candidate(root, body.relative_path, allowed_root)
        check_channel_path(base, path, body.channel, settings)
        verify_observation(path, body)
        return preview_video(root, body.relative_path, allowed_root)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except DiscoveryError as error:
        raise HTTPException(422, str(error)) from error
