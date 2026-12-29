"""Browse registered archive intervals and render bounded browser media."""

import io
import json
import os
import re
from datetime import date, datetime, timedelta
from fractions import Fraction
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.api.registry import require_site
from app.api.runs import SessionDep
from app.api.search_plans import _features
from app.storage.discovery import check_channel_path, safe_candidate

router = APIRouter(prefix="/v2/sites/{site}", tags=["Archive review"])

SOURCE = """
SELECT r.id,r.starts_at,r.ends_at,r.raw_time,b.camera_id,b.channel,s.settings,s.adapter,
       a.external_key,f.file_bytes,f.modified_ns,r.fingerprint,f.fingerprint AS digest,
       st.available
FROM archive_recording_revisions r
JOIN archive_revision_status st ON st.revision_id=r.id AND st.current_revision
JOIN archive_recordings a ON a.id=r.recording_id
JOIN archive_sources s ON s.id=r.source_id
JOIN archive_channel_bindings b ON b.id=r.binding_id
LEFT JOIN archive_source_files f ON f.revision_id=r.id AND f.site_id=r.site_id
WHERE r.site_id=:site
"""


def source_path(row):
    if not row["available"] or row["adapter"] != "local-folder":
        raise HTTPException(410, "Recording unavailable from this source")
    settings = row["settings"]
    try:
        base, path = safe_candidate(
            settings["root"], row["external_key"], os.getenv("ARCHIVE_ROOT", "/archive")
        )
        check_channel_path(base, path, row["channel"], settings)
        stat = path.stat()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(
            410, "Check the archive connection and channel mapping"
        ) from exc
    if (stat.st_size, stat.st_mtime_ns, row["fingerprint"]) != (
        row["file_bytes"],
        row["modified_ns"],
        row["digest"],
    ):
        raise HTTPException(409, "Recording changed or unverified. Scan it again.")
    return path


def browser_ready(path, raw_time):
    try:
        metadata = json.loads(raw_time or "{}")
    except (ValueError, TypeError):
        return False
    return (
        path.suffix.lower() in {".mp4", ".m4v"}
        and isinstance(metadata, dict)
        and metadata.get("codec") == "h264"
    )


@router.get("/archive")
def archive_day(site: UUID, db: SessionDep, day: date | None = None):
    zone = db.scalar(
        text("SELECT timezone FROM archive_sites WHERE id=:site"), {"site": site}
    )
    if not zone:
        raise HTTPException(404, "Unknown site")
    tz = ZoneInfo(zone)
    latest = db.scalar(
        text("""
        SELECT max(r.starts_at) FROM archive_recording_revisions r
        JOIN archive_revision_status st ON st.revision_id=r.id
        WHERE r.site_id=:site AND st.current_revision AND st.available
    """),
        {"site": site},
    )
    if day and day.year not in range(2, 9999):
        raise HTTPException(422, "Invalid calendar year")
    day = day or (latest or datetime.now(tz)).astimezone(tz).date()
    start = datetime.combine(day, datetime.min.time(), tz)
    end = start + timedelta(days=1)
    params = dict(site=site, start=start, end=end, **_features())
    sources = (
        db.execute(
            text(
                SOURCE
                + """
        AND r.starts_at<:end AND r.ends_at>:start ORDER BY r.starts_at LIMIT 20001
    """
            ),
            params,
        )
        .mappings()
        .all()
    )
    if len(sources) > 20000:
        raise HTTPException(
            422, "Over 20,000 recordings in this day. Use scoped search."
        )
    recordings = {}
    for row in sources:
        issue = None
        native = False
        try:
            path = source_path(row)
            native = browser_ready(path, row["raw_time"])
        except HTTPException as exc:
            issue = exc.detail
        recordings[row["id"]] = dict(
            id=row["id"],
            camera=row["camera_id"],
            start=row["starts_at"],
            end=row["ends_at"],
            issue=issue,
            native=native,
            segments=[],
        )
    if recordings:
        rows = db.execute(
            text("""
            SELECT g.revision_id,g.starts_at,g.ends_at,
              jsonb_object_agg(w.stage,w.state) FILTER (WHERE w.stage IS NOT NULL)
                AS stages
            FROM archive_segments g LEFT JOIN archive_feature_work w
              ON w.segment_id=g.id AND w.fingerprint=CASE w.stage
                WHEN 'tracking' THEN :tracking WHEN 'appearance' THEN :appearance
                WHEN 'semantic' THEN :semantic END
            WHERE g.site_id=:site AND g.revision_id=ANY(:ids)
              AND g.starts_at<:end AND g.ends_at>:start AND g.version='utc5-v1'
            GROUP BY g.id ORDER BY g.starts_at
        """),
            dict(params, ids=list(recordings)),
        ).mappings()
        for row in rows:
            recordings[row["revision_id"]]["segments"].append(dict(row))
    return dict(day=day, start=start, end=end, recordings=list(recordings.values()))


HistoryStatus = Literal["finished", "partial", "in_progress", "expired", "paused", "cancelled", "failed"]


@router.get("/investigations")
def history(
    site: UUID,
    db: SessionDep,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=26),
    keyword: str = Query("", max_length=200),
    submitted_from: date | None = None,
    submitted_to: date | None = None,
    camera: UUID | None = None,
    mode: Literal["text", "image", "combined"] | None = None,
    status: HistoryStatus | None = None,
    journeys: bool = False,
    pinned: bool = False,
):
    require_site(db, site)
    if submitted_from and submitted_to and submitted_to < submitted_from:
        raise HTTPException(422, "Choose an end date on or after the start date.")
    return db.execute(
        text("""
        WITH history AS (
          SELECT q.id,p.original_prompt AS prompt,q.created_at,q.state,
            q.review_expires_at <= now() AS review_expired,
            (SELECT j.id FROM archive_journeys j
             WHERE j.site_id=q.site_id AND j.request_id=q.id
               AND j.reviewed_at IS NOT NULL AND j.expires_at>now()
             ORDER BY j.reviewed_at DESC,j.id LIMIT 1) AS saved_journey_id,
            coalesce(p.interpretation->>'input_mode','text') AS input_mode,
            p.scope->>'starts_at' AS start,p.scope->>'ends_at' AS "end",
            jsonb_array_length(p.scope->'camera_ids') AS camera_count,
            CASE WHEN q.review_expires_at > now() AND jobs.evicted=0
                 THEN jsonb_array_length(q.result_refs)
                 END AS match_count,
            m.name,coalesce(m.pinned,false) AS pinned,coalesce(m.version,0) AS version,
            jobs.total,jobs.done,jobs.failed,jobs.evicted
          FROM archive_processing_requests q
          JOIN archive_sites s ON s.id=q.site_id
          JOIN archive_processing_plans p ON p.site_id=q.site_id AND p.id=q.plan_id
          LEFT JOIN archive_investigation_metadata m
            ON m.site_id=q.site_id AND m.request_id=q.id
          CROSS JOIN LATERAL (
            SELECT count(w.id) AS total,
              count(*) FILTER(WHERE w.state='complete') AS done,
              count(*) FILTER(WHERE w.state IN ('failed','blocked')) AS failed,
              count(*) FILTER(WHERE w.state='evicted') AS evicted
            FROM archive_request_work rw
            JOIN archive_feature_work w ON w.site_id=rw.site_id AND w.id=rw.work_id
            WHERE rw.site_id=q.site_id AND rw.request_id=q.id
          ) jobs
          WHERE q.site_id=:site
            AND (nullif(btrim(p.original_prompt),'') IS NOT NULL OR
                 p.interpretation->>'photo_revision' IS NOT NULL)
            AND (:keyword='' OR strpos(lower(coalesce(m.name,'')),lower(:keyword))>0
                  OR strpos(lower(coalesce(p.original_prompt,'')),lower(:keyword))>0)
            AND (CAST(:first AS date) IS NULL OR
                  q.created_at >= (CAST(:first AS date)::timestamp AT TIME ZONE s.timezone))
            AND (CAST(:last AS date) IS NULL OR
                  q.created_at < ((CAST(:last AS date)+1)::timestamp AT TIME ZONE s.timezone))
            AND (CAST(:camera AS text) IS NULL OR
                  jsonb_exists(p.scope->'camera_ids',CAST(:camera AS text)))
        ), outcomes AS (
          SELECT *, CASE
            WHEN state IN ('cancelled','paused') THEN state
            WHEN review_expired OR evicted>0 THEN 'expired'
            WHEN state='failed' OR (failed>0 AND done=0 AND failed=total) THEN 'failed'
            WHEN state='partial' AND done+failed=total THEN 'partial'
            WHEN done+failed<total OR (total=0 AND state IN ('running','queued'))
                THEN 'in_progress'
            WHEN failed>0 THEN 'partial'
            ELSE 'finished'
          END AS outcome
          FROM history
        )
        SELECT * FROM outcomes
        WHERE (CAST(:mode AS text) IS NULL OR input_mode=:mode)
          AND (CAST(:status AS text) IS NULL OR outcome=:status)
          AND (NOT :journeys OR saved_journey_id IS NOT NULL)
          AND (NOT :pinned OR pinned)
        ORDER BY created_at DESC,id DESC LIMIT :limit OFFSET :offset
        """),
        dict(site=site, offset=offset, limit=limit, keyword=keyword.strip(),
             first=submitted_from, last=submitted_to, camera=str(camera) if camera else None,
             mode=mode, status=status, journeys=journeys, pinned=pinned),
    ).mappings().all()


class InvestigationMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=100)
    pinned: bool
    version: int = Field(ge=0, le=2**53 - 1)


@router.put("/investigations/{investigation}/metadata")
def update_investigation(site: UUID, investigation: UUID, body: InvestigationMetadata,
                         db: SessionDep):
    require_site(db, site)
    # Update only the shared label and pin. A stale editor cannot overwrite either field.
    params = dict(site=site, request=investigation,
                  name=(body.name or "").strip() or None,
                  pinned=body.pinned, version=body.version)
    exists = db.scalar(text("""
        SELECT true FROM archive_processing_requests
        WHERE site_id=:site AND id=:request
    """), params)
    if not exists:
        raise HTTPException(404, "Investigation unavailable for this site.")
    if body.version == 0:
        sql = """
            INSERT INTO archive_investigation_metadata(site_id,request_id,name,pinned)
            VALUES (:site,:request,:name,:pinned)
            ON CONFLICT (site_id,request_id) DO NOTHING
        """
    else:
        sql = """
            UPDATE archive_investigation_metadata
            SET name=:name,pinned=:pinned,version=version+1
            WHERE site_id=:site AND request_id=:request AND version=:version
        """
    row = db.execute(text(sql + " RETURNING name,pinned,version"), params).mappings().one_or_none()
    if row is None:
        raise HTTPException(409, "History details changed. Refresh History and try again.")
    db.commit()
    return dict(row)


def presented_frames(src, video, offset, length, rate):
    """Keep the original frame for each presentation tick emitted by the preview."""
    origin = video.start_time or 0
    if offset:
        src.seek(origin + int(offset / video.time_base), stream=video)
    last = -1
    for index, frame in enumerate(src.decode(video)):
        if index >= 12000:
            raise HTTPException(422, "Video timestamps could not be resolved")
        if frame.pts is None:
            continue
        delta = float((frame.pts - origin) * video.time_base) - offset
        if delta < -0.000001:
            continue
        if delta >= length:
            break
        tick = max(0, int(delta * rate + 0.00001))
        if tick <= last:
            continue
        yield tick, frame, offset + delta
        last = tick


def render(path, offset, length, poster, max_width=960):
    """Seek from a keyframe and omit all preroll and audio."""
    import av

    data = io.BytesIO()
    with av.open(str(path)) as src:
        video = src.streams.video[0]
        rate = min(30, max(1, round(video.average_rate or 10)))
        width = min(max_width, video.width) // 2 * 2
        height = min(1080, round(width * video.height / video.width)) // 2 * 2
        with av.open(data, "w", format="mp4") as out:
            stream = out.add_stream("libx264", rate=rate)
            stream.width, stream.height = width, height
            stream.pix_fmt = "yuv420p"
            stream.options = {"preset": "ultrafast", "crf": "23", "tune": "zerolatency"}
            if max_width == 480:
                stream.options = {"preset": "ultrafast", "crf": "25", "tune": "zerolatency"}
                stream.codec_context.thread_count = 1
            last = -1
            for tick, frame, _ in presented_frames(src, video, offset, length, rate):
                if poster:
                    image = frame.to_image()
                    image.thumbnail((480, 270))
                    jpg = io.BytesIO()
                    image.save(jpg, format="JPEG")
                    return jpg.getvalue()
                frame = frame.reformat(width, height, format="yuv420p")
                frame.pict_type = av.video.frame.PictureType.NONE
                frame.pts, frame.time_base = tick, Fraction(1, rate)
                out.mux(stream.encode(frame))
                last = tick
            if last < 0:
                raise HTTPException(422, "No decodable frames in this interval")
            out.mux(stream.encode())
    return data.getvalue()


def current_recording(site, revision, db):
    row = (
        db.execute(
            text(SOURCE + " AND r.id=:revision"), dict(site=site, revision=revision)
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise HTTPException(404, "Recording no longer current. Refresh the archive.")
    return row


@router.get("/archive/{revision}/stream")
def stream_recording(site: UUID, revision: UUID, request: Request, db: SessionDep):
    """Serve registered browser-ready MP4s with byte ranges for native seeking."""
    row = current_recording(site, revision, db)
    path = source_path(row)
    if not browser_ready(path, row["raw_time"]):
        raise HTTPException(415, "This recording requires a converted preview.")
    db.close()
    # Release scarce HTTP/1.1 connections between reads on multi-camera walls.
    requested = request.headers.get("range", "")
    match = re.fullmatch(r"bytes=(\d{1,19})-", requested)
    if match:
        start = int(match[1])
        chunk_bytes = 2 * 1024 * 1024 if start == 0 else 32 * 1024 * 1024
        end = start + chunk_bytes - 1
        request.scope["headers"] = [
            (key, f"bytes={start}-{end}".encode() if key == b"range" else value)
            for key, value in request.scope["headers"]
        ]
    response = FileResponse(
        path, media_type="video/mp4", headers={"Cache-Control": "private, no-store"}
    )
    # Read large seek ranges in fewer thread-pool and mounted-volume operations.
    # Keep the initial metadata read small for prompt first-byte delivery.
    if match:
        response.chunk_size = (128 if start == 0 else 512) * 1024
    return response


@router.head("/archive/{revision}/playback", status_code=204)
def playback_source(site: UUID, revision: UUID, db: SessionDep):
    """Check that the recording is still readable without generating video."""
    source_path(current_recording(site, revision, db))
    return Response(status_code=204, headers={"Cache-Control": "private, no-store"})


@router.post("/archive/{revision}/frame")
def displayed_frame(
    site: UUID,
    revision: UUID,
    db: SessionDep,
    offset: float = Query(ge=0, le=31536000),
    seconds: int = Query(ge=1, le=30),
    presented: float = Query(ge=0, le=30),
):
    """Resolve a converted preview timestamp against its current recording."""
    import av

    row = current_recording(site, revision, db)
    path = source_path(row)
    length = min(seconds, (row["ends_at"] - row["starts_at"]).total_seconds() - offset)
    db.close()
    if not 0 <= presented < length:
        raise HTTPException(416, "Outside recording interval")
    try:
        with av.open(str(path)) as src:
            video = src.streams.video[0]
            rate = min(30, max(1, round(video.average_rate or 10)))
            for tick, frame, elapsed in presented_frames(src, video, offset, length, rate):
                if tick / rate < presented - 0.00001:
                    continue
                if abs(tick / rate - presented) > 0.00001:
                    break
                if frame.width * frame.height > 16_000_000:
                    raise HTTPException(413, "Frame exceeds the 16 megapixel photo limit.")
                image = io.BytesIO()
                frame.to_image().save(image, format="JPEG", quality=95)
                source_path(row)
                return Response(image.getvalue(), media_type="image/jpeg", headers={
                    "Cache-Control": "private, no-store",
                    "X-Recording-Time": (row["starts_at"] + timedelta(seconds=elapsed)).isoformat(),
                })
    except (av.FFmpegError, OSError, ValueError, IndexError, ZeroDivisionError) as exc:
        raise HTTPException(422, "Unable to decode this recording.") from exc
    raise HTTPException(422, "The displayed frame could not be verified.")


@router.get("/archive/{revision}/playback")
def playback(
    site: UUID,
    revision: UUID,
    db: SessionDep,
    offset: float = Query(0, ge=0, le=31536000),
    seconds: float = Query(15, gt=0, le=30),
    poster: bool = False,
    preview: bool = False,
):
    import av

    row = current_recording(site, revision, db)
    path = source_path(row)
    length = min(seconds, (row["ends_at"] - row["starts_at"]).total_seconds() - offset)
    if length <= 0:
        raise HTTPException(416, "Outside recording interval")
    db.close()
    try:
        payload = render(path, offset, length, poster, 480 if preview else 960)
    except (av.FFmpegError, OSError, ValueError, IndexError, ZeroDivisionError) as exc:
        raise HTTPException(422, "Cannot decode this recording interval") from exc
    source_path(row)
    return Response(
        payload,
        media_type="image/jpeg" if poster else "video/mp4",
        headers={"Cache-Control": "private, no-store"},
    )
