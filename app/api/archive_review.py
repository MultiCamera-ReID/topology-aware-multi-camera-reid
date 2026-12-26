"""Browse registered archive intervals and render bounded browser media."""

import io
import os
from datetime import date, datetime, timedelta
from fractions import Fraction
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import text

from app.api.registry import require_site
from app.api.runs import SessionDep
from app.api.search_plans import _features
from app.storage.discovery import channel_directories, safe_candidate

router = APIRouter(prefix="/v2/sites/{site}", tags=["Archive review"])

SOURCE = """
SELECT r.id,r.starts_at,r.ends_at,b.camera_id,b.channel,s.settings,s.adapter,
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
        channel = row["channel"]
        folder = channel_directories(
            base, {channel: settings["channel_paths"][channel]}
        )
        path.relative_to(folder[channel])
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
        try:
            source_path(row)
        except HTTPException as exc:
            issue = exc.detail
        recordings[row["id"]] = dict(
            id=row["id"],
            camera=row["camera_id"],
            start=row["starts_at"],
            end=row["ends_at"],
            issue=issue,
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


@router.get("/investigations")
def history(site: UUID, db: SessionDep, offset: int = Query(0, ge=0)):
    require_site(db, site)
    return (
        db.execute(
            text("""
        SELECT q.id,p.original_prompt AS prompt,q.created_at,q.state,
          p.scope->>'starts_at' AS start,p.scope->>'ends_at' AS "end",
          count(w.id) AS total,count(*) FILTER(WHERE w.state='complete') AS done,
          count(*) FILTER(WHERE w.state IN ('failed','blocked')) AS failed,
          count(*) FILTER(WHERE w.state='evicted') AS evicted
        FROM archive_processing_requests q
        JOIN archive_processing_plans p ON p.id=q.plan_id
        LEFT JOIN archive_request_work rw ON rw.request_id=q.id
        LEFT JOIN archive_feature_work w ON w.id=rw.work_id
        WHERE q.site_id=:site AND nullif(btrim(p.original_prompt),'') IS NOT NULL
        GROUP BY q.id,p.id ORDER BY q.created_at DESC,q.id LIMIT 25 OFFSET :offset
    """),
            dict(site=site, offset=offset),
        )
        .mappings()
        .all()
    )


def render(path, offset, length, poster):
    """Seek from a keyframe and omit all preroll and audio."""
    import av

    data = io.BytesIO()
    with av.open(str(path)) as src:
        video = src.streams.video[0]
        origin = video.start_time or 0
        if offset:
            src.seek(origin + int(offset / video.time_base), stream=video)
        rate = min(30, max(1, round(video.average_rate or 10)))
        width = min(960, video.width) // 2 * 2
        height = min(1080, round(width * video.height / video.width)) // 2 * 2
        with av.open(data, "w", format="mp4") as out:
            stream = out.add_stream("libx264", rate=rate)
            stream.width, stream.height = width, height
            stream.pix_fmt = "yuv420p"
            stream.options = {"preset": "veryfast", "crf": "23"}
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
                if poster:
                    image = frame.to_image()
                    image.thumbnail((480, 270))
                    jpg = io.BytesIO()
                    image.save(jpg, format="JPEG")
                    return jpg.getvalue()
                tick = max(0, int(delta * rate + 0.00001))
                if tick <= last:
                    continue
                frame = frame.reformat(width, height, format="yuv420p")
                frame.pts, frame.time_base = tick, Fraction(1, rate)
                out.mux(stream.encode(frame))
                last = tick
            if last < 0:
                raise HTTPException(422, "No decodable frames in this interval")
            out.mux(stream.encode())
    return data.getvalue()


@router.get("/archive/{revision}/playback")
def playback(
    site: UUID,
    revision: UUID,
    db: SessionDep,
    offset: float = Query(0, ge=0, le=31536000),
    seconds: float = Query(15, gt=0, le=30),
    poster: bool = False,
):
    import av

    row = (
        db.execute(
            text(SOURCE + " AND r.id=:revision"), dict(site=site, revision=revision)
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise HTTPException(404, "Recording no longer current. Refresh the archive.")
    path = source_path(row)
    length = min(seconds, (row["ends_at"] - row["starts_at"]).total_seconds() - offset)
    if length <= 0:
        raise HTTPException(416, "Outside recording interval")
    db.close()
    try:
        payload = render(path, offset, length, poster)
    except (av.FFmpegError, OSError, ValueError, IndexError, ZeroDivisionError) as exc:
        raise HTTPException(422, "Cannot decode this recording interval") from exc
    source_path(row)
    return Response(
        payload,
        media_type="image/jpeg" if poster else "video/mp4",
        headers={"Cache-Control": "private, no-store"},
    )
