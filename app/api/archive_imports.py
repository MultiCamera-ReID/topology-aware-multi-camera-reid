"""Durable archive registration and opt-in scans of connected sources."""

import json
import logging
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, NaiveDatetime
from sqlalchemy import text

from app.api.archive_setup import Connect, connect_source, mounted_root
from app.api.discovery import (
    ImportCandidate,
    register_candidate,
    source_config,
    verify_observation,
)
from app.api.registry import require_site
from app.api.runs import SessionDep
from app.storage.database import get_session_factory
from app.storage.discovery import DiscoveryError, configured_root, safe_candidate
from app.storage.guided_archive import is_settling, recording_time, scan_page

router = APIRouter(tags=["Guided archive imports"])
SETUP = "/v2/sites/{site}/archive-setup"
PROBE = "/v2/processing/archive-setup/probe"
JOB_FIELDS = (
    "id,source_id,item_count,done,failures,waiting_reason,created_at,updated_at,"
    "items->(done::int)->>'channel' AS current_channel,"
    "extract(epoch FROM (CASE WHEN done=item_count THEN updated_at"
    " ELSE clock_timestamp() END"
    " - created_at))::float AS elapsed_seconds"
)
LOG = logging.getLogger(__name__)


class Batch(Connect):
    local_times: dict[str, NaiveDatetime] = Field(default_factory=dict, max_length=100)
    timezone: str | None = None
    files: list[ImportCandidate] = Field(min_length=1, max_length=100)


class DiscoveryControl(BaseModel):
    enabled: bool


class ProbeRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1024)


class ProbeReport(BaseModel):
    source: UUID
    token: UUID
    readable: bool


@router.post(SETUP + "/imports", status_code=202)
def enqueue(site: UUID, body: Batch, db: SessionDep):
    channels = {item.folder for item in body.mappings}
    files = {item.relative_path: item for item in body.files}
    if len(files) != len(body.files) or any(
        item.channel not in channels for item in body.files
    ):
        raise HTTPException(
            422, "Each selected file needs one reviewed camera mapping."
        )
    require_site(db, site)
    zone = db.scalar(
        text("SELECT timezone FROM archive_sites WHERE id=:site"), {"site": site}
    )
    if (body.timezone or body.local_times) and zone != body.timezone:
        raise HTTPException(409, "Site time zone changed. Scan again.")
    if body.local_times:
        from app.api.search_plans import absolute_local

        for name, local in body.local_times.items():
            if name not in files or files[name].starts_at is not None:
                raise HTTPException(422, "Choose one time per selected recording.")
            files[name].starts_at = absolute_local(local, zone)
    for item in body.files:
        if item.starts_at is None:
            item.starts_at, _ = recording_time(
                Path(item.relative_path), body.filename_time_format, zone
            )
            if item.starts_at is None:
                raise HTTPException(
                    422, "Confirm each recording start before connecting."
                )
    # Reject impossible starts before creating a source or any camera bindings.
    # The importer still checks the exact end after probing the file duration.
    now = datetime.now(UTC)
    if any(item.starts_at and item.starts_at >= now for item in body.files):
        raise HTTPException(
            422,
            "A selected video starts in the future. Check the recording date, "
            "year and time before connecting.",
        )
    for item in body.files:
        try:
            _, path = safe_candidate(body.root, item.relative_path, mounted_root())
            verify_observation(path, item)
        except (DiscoveryError, OSError) as error:
            raise HTTPException(
                422, "A selected recording is unavailable. Scan again."
            ) from error
        if is_settling(item.observed_modified_ns):
            raise HTTPException(
                409,
                "A recording was recently modified. "
                "Wait for it to finish and scan again.",
            )
    source = connect_source(site, body, db)
    payload = body.model_dump_json(include={"files"})
    row = (
        db.execute(
            text(f"""
        SELECT {JOB_FIELDS} FROM archive_import_jobs WHERE source_id=:source
        AND done<item_count AND items=CAST(:items AS jsonb)->'files'
        ORDER BY created_at DESC LIMIT 1
    """),
            {"source": source, "items": payload},
        )
        .mappings()
        .first()
    )
    if row is None:
        row = (
            db.execute(
                text(f"""
            INSERT INTO archive_import_jobs(site_id,source_id,items,item_count)
            VALUES(:site,:source,CAST(:items AS jsonb)->'files',:count)
            RETURNING {JOB_FIELDS}
        """),
                {
                    "site": site,
                    "source": source,
                    "items": payload,
                    "count": len(body.files),
                },
            )
            .mappings()
            .one()
        )
    db.commit()
    return row


@router.get(SETUP + "/imports")
def imports(site: UUID, db: SessionDep):
    require_site(db, site)
    return (
        db.execute(
            text(f"""
        SELECT {JOB_FIELDS} FROM (
            SELECT *, row_number() OVER (
                PARTITION BY source_id ORDER BY created_at DESC, id DESC
            ) AS attempt
            FROM archive_import_jobs WHERE site_id=:site
        ) recent
        WHERE attempt <= 20 OR done < item_count
        ORDER BY created_at DESC, id DESC
    """),
            {"site": site},
        )
        .mappings()
        .all()
    )


@router.get(SETUP + "/discovery")
def discovery_state(site: UUID, db: SessionDep, check_access: bool = False):
    require_site(db, site)
    rows = (
        db.execute(
            text("""
        SELECT s.id AS source_id,s.settings->>'root' AS root,
               s.settings->>'filename_time_format' AS filename_time_format,
               coalesce(d.enabled,false) AS enabled, d.summary,
               d.probe_result, d.probe IS NOT NULL AS probe_pending,
               (SELECT max(j.created_at) FROM archive_import_jobs j
                WHERE j.site_id=s.site_id AND j.source_id=s.id) AS last_import,
               (SELECT f.external_key FROM archive_source_files f
                WHERE f.source_id=s.id ORDER BY f.external_key LIMIT 1) AS sample
        FROM archive_sources s
        LEFT JOIN archive_discovery_settings d ON d.source_id=s.id
        WHERE s.site_id=:site AND s.settings->>'guided_setup'='true'
        ORDER BY s.id
    """),
            {"site": site},
        )
        .mappings()
        .all()
    )

    if not check_access:
        return rows
    # Check only registered server-side roots. Never enumerate their contents here.
    result = []
    for row in rows:
        try:
            root = configured_root(row["root"], mounted_root())
            with os.scandir(root):
                pass
            accessible = True
        except (DiscoveryError, OSError):
            accessible = False
        result.append(dict(row, accessible=accessible))
    return result


def guided_source(db, site, source):
    settings, zone = source_config(db, site, source)
    if not settings.get("guided_setup"):
        raise HTTPException(422, "Choose a source created through guided setup.")
    return settings, zone


@router.put(SETUP + "/discovery/{source}")
def configure_discovery(
    site: UUID, source: UUID, body: DiscoveryControl, db: SessionDep
):
    guided_source(db, site, source)
    db.execute(
        text("""
        INSERT INTO archive_discovery_settings(site_id,source_id,enabled)
        VALUES(:site,:source,:enabled)
        ON CONFLICT(source_id) DO UPDATE SET enabled=EXCLUDED.enabled,next_scan=now()
    """),
        {"site": site, "source": source, "enabled": body.enabled},
    )
    db.commit()
    return body


@router.post(SETUP + "/discovery/{source}/probe", status_code=202)
def request_probe(site: UUID, source: UUID, body: ProbeRequest, db: SessionDep):
    settings, _ = guided_source(db, site, source)
    try:
        _, path = safe_candidate(settings["root"], body.path, mounted_root())
        stat = path.stat()
    except (DiscoveryError, OSError) as error:
        raise HTTPException(422, "The server cannot read the selected file.") from error
    probe = {
        "token": str(uuid4()),
        "root": settings["root"],
        "path": body.path,
        "bytes": stat.st_size,
        "modified_ns": str(stat.st_mtime_ns),
        "expires_at": (datetime.now(UTC) + timedelta(minutes=2)).isoformat(),
    }
    db.execute(
        text("""
        INSERT INTO archive_discovery_settings(site_id,source_id,probe)
        VALUES(:site,:source,CAST(:probe AS jsonb))
        ON CONFLICT(source_id) DO UPDATE SET probe=EXCLUDED.probe,probe_result=NULL
    """),
        {"site": site, "source": source, "probe": json.dumps(probe)},
    )
    db.commit()
    return {"queued": True}


@router.get(PROBE)
def next_probe(db: SessionDep):
    row = (
        db.execute(
            text("""
        SELECT source_id,probe FROM archive_discovery_settings
        WHERE probe IS NOT NULL AND (probe->>'expires_at')::timestamptz>now()
        ORDER BY (probe->>'expires_at')::timestamptz,source_id LIMIT 1
    """)
        )
        .mappings()
        .first()
    )
    return {"probe": {**row["probe"], "source": row["source_id"]} if row else None}


@router.post(PROBE)
def complete_probe(body: ProbeReport, db: SessionDep):
    db.execute(
        text("""
        UPDATE archive_discovery_settings SET probe=NULL,
          probe_result=jsonb_build_object(
            'readable',CAST(:readable AS boolean),'checked_at',now())
        WHERE source_id=:source AND probe->>'token'=:token
          AND (probe->>'expires_at')::timestamptz>now()
    """),
        {"source": body.source, "token": str(body.token), "readable": body.readable},
    )
    db.commit()
    return {"ok": True}


def import_one(db, site, source, item):
    try:
        with db.begin_nested():
            register_candidate(site, source, ImportCandidate.model_validate(item), db)
    except HTTPException as error:
        return str(error.detail)
    except (OSError, ValueError):
        LOG.exception("Cannot inspect or register %s", item["relative_path"])
        return "Check the video file, capture time and source connection."
    return None


def advance_import(db):
    row = (
        db.execute(
            text("""
        SELECT * FROM archive_import_jobs WHERE done<item_count AND retry_after<=now()
        ORDER BY updated_at,id LIMIT 1 FOR UPDATE SKIP LOCKED
    """)
        )
        .mappings()
        .first()
    )
    if row is None:
        return False
    settings, _ = guided_source(db, row["site_id"], row["source_id"])
    try:
        configured_root(settings["root"], mounted_root())
    except DiscoveryError:
        db.execute(
            text("""
            UPDATE archive_import_jobs SET retry_after=now()+interval '15 seconds',
              waiting_reason='Archive folder unavailable. Retrying after it returns.'
            WHERE id=:id
        """),
            {"id": row["id"]},
        )
        return False
    item = row["items"][row["done"]]
    failure = import_one(db, row["site_id"], row["source_id"], item)
    failures = {item["relative_path"]: failure} if failure else {}
    db.execute(
        text("""
        UPDATE archive_import_jobs SET done=done+1,
          failures=failures || CAST(:failures AS jsonb),updated_at=clock_timestamp(),
          waiting_reason=NULL
        WHERE id=:id
    """),
        {"id": row["id"], "failures": json.dumps(failures)},
    )
    if not failure and row["done"] + 1 == row["item_count"]:
        # Refresh stale exceptions after an operator corrects a recording.
        db.execute(
            text("""
            UPDATE archive_discovery_settings SET next_scan=now()
            WHERE source_id=:source AND enabled AND cursor_path IS NULL
              AND coalesce((summary->>'awaiting_review')::int,0)>0
            """),
            {"source": row["source_id"]},
        )
    return True


def scan_next_source(db):
    state = (
        db.execute(
            text("""
        SELECT d.* FROM archive_discovery_settings d
        JOIN archive_sources s ON s.id=d.source_id
        WHERE d.enabled AND d.next_scan<=now() AND s.settings->>'guided_setup'='true'
        ORDER BY d.next_scan,d.source_id LIMIT 1 FOR UPDATE OF d SKIP LOCKED
    """)
        )
        .mappings()
        .first()
    )
    if state is None:
        return
    site, source = state["site_id"], state["source_id"]
    settings, zone = guided_source(db, site, source)
    cursor = state["cursor_path"]
    summary = {
        "checked": 0,
        "imported": 0,
        "awaiting_review": 0,
        "waiting": 0,
        "issues": [],
    }
    try:
        root = configured_root(settings["root"], mounted_root())
        page, next_path, issues = scan_page(
            root, settings.get("filename_time_format", ""), zone, cursor, 50
        )
    except DiscoveryError as error:
        summary.update(state="unreachable", message=str(error))
        delay = 60
    else:
        if cursor and state["summary"].get("state") == "scanning":
            for key in ("checked", "imported", "awaiting_review", "waiting"):
                summary[key] = state["summary"].get(key, 0)
            summary["issues"] = state["summary"].get("issues", [])[-10:]
        known = {
            row["external_key"]: row
            for row in db.execute(
                text("""
            SELECT external_key,file_bytes,modified_ns FROM archive_source_files
            WHERE source_id=:source AND external_key=ANY(CAST(:paths AS text[]))
        """),
                {"source": source, "paths": [file["relative_path"] for file in page]},
            ).mappings()
        }
        # Import a limited number of videos per pass. Continue at the last visited file.
        attempted = 0
        last_path = cursor
        for file in page:
            if attempted == 3:
                next_path = last_path
                break
            last_path = file["relative_path"]
            summary["checked"] += 1
            if last_path in known:
                previous = known[last_path]
                if (
                    previous["file_bytes"] != file["observed_bytes"]
                    or str(previous["modified_ns"]) != file["observed_modified_ns"]
                ):
                    summary["awaiting_review"] += 1
                    summary["issues"].append(
                        {"path": last_path, "reason": "File changed since registration"}
                    )
                continue
            if (
                not file["folder"]
                or file["folder"] not in settings["channel_paths"]
                or not file["starts_at"]
            ):
                summary["awaiting_review"] += 1
                summary["issues"].append(
                    {"path": last_path, "reason": file["issue"] or "Unmapped camera"}
                )
                continue
            if file["settling"]:
                summary["waiting"] += 1
                continue
            attempted += 1
            problem = import_one(
                db,
                site,
                source,
                {
                    **{
                        key: file[key]
                        for key in (
                            "relative_path",
                            "observed_bytes",
                            "observed_modified_ns",
                        )
                    },
                    "starts_at": file["starts_at"],
                    "channel": file["folder"],
                },
            )
            if problem:
                summary["awaiting_review"] += 1
                summary["issues"].append({"path": last_path, "reason": problem})
            else:
                summary["imported"] += 1
        summary["issues"] = (summary["issues"] + issues)[-10:]
        summary["state"] = "scanning" if next_path else "checked"
        cursor = next_path
        delay = 3 if cursor else 60
    summary["checked_at"] = datetime.now(UTC).isoformat()
    previous = state["summary"] or {}
    summary["last_success"] = (
        summary["checked_at"]
        if summary.get("state") == "checked"
        else previous.get("last_success")
        or (previous.get("checked_at") if previous.get("state") == "checked" else None)
    )
    db.execute(
        text("""
        UPDATE archive_discovery_settings SET cursor_path=:cursor,
          summary=CAST(:summary AS jsonb),next_scan=now()+:delay*interval '1 second'
        WHERE source_id=:source
    """),
        {
            "source": source,
            "cursor": cursor,
            "summary": json.dumps(summary),
            "delay": delay,
        },
    )


def import_loop(stop):
    factory = get_session_factory()
    while not stop.is_set():
        try:
            with factory.begin() as db:
                db.execute(
                    text("""
                    UPDATE archive_discovery_settings SET probe=NULL,
                      probe_result=jsonb_build_object('timed_out',true,'checked_at',now())
                    WHERE probe IS NOT NULL
                      AND (probe->>'expires_at')::timestamptz<=now()
                """)
                )
                if advance_import(db):
                    continue
            with factory.begin() as db:
                scan_next_source(db)
        except Exception:
            LOG.exception("Guided archive registration pass failed")
        stop.wait(2)
