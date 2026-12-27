"""Per-site budgets, capacity forecasts, and retention-aware cache cleanup."""

import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.api.registry import require_site
from app.api.runs import SessionDep
from app.core.archive_media import media_path, media_root
from app.storage.discovery import DiscoveryError, check_channel_path, safe_candidate
from app.storage.indexing_health import media_volume

router = APIRouter(prefix="/v2/sites/{site}/cache", tags=["Archive storage"])


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_bytes: int = Field(ge=64 * 1024**2, le=1024**4)
    max_age_days: int = Field(ge=1, le=365)
    crop_retention_days: int = Field(ge=1, le=365)
    rolling_days: int | None = Field(default=None, ge=1, le=365)


def _vector_bytes(db, site):
    # Separate aggregates avoid multiplying rows across the two vector tables.
    return (
        db.execute(
            text("""
        SELECT
          (SELECT coalesce(sum(pg_column_size(embedding)),0)::bigint
           FROM archive_semantic_vectors WHERE site_id=:site) AS semantic,
          (SELECT coalesce(sum(pg_column_size(embedding)),0)::bigint
           FROM archive_appearance_vectors WHERE site_id=:site) AS appearance
        """),
            {"site": site},
        )
        .mappings()
        .one()
    )


def _site_files(site):
    base = media_root()
    root = base / str(site)
    if root.resolve() != root:
        return []
    found = []
    directories = [root]
    while directories:
        directory = directories.pop()
        try:
            entries = os.scandir(directory)
        except OSError:
            continue
        with entries:
            for entry in entries:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        directories.append(Path(entry.path))
                    elif entry.is_file(follow_symlinks=False):
                        stat = entry.stat(follow_symlinks=False)
                        path = Path(entry.path)
                        found.append(
                            (
                                "v2_media/" + path.relative_to(base).as_posix(),
                                stat.st_size,
                                stat.st_mtime,
                            )
                        )
                except OSError:
                    continue
    return found


def status(db, site, sample=True):
    require_site(db, site)
    policy = (
        db.execute(
            text("""
        SELECT max_bytes,
          extract(epoch FROM max_age)/86400 AS max_age_days,
          extract(epoch FROM crop_retention)/86400 AS crop_retention_days,
          rolling_days,updated_at
        FROM archive_cache_policies WHERE site_id=:site
    """),
            {"site": site},
        )
        .mappings()
        .one_or_none()
    )
    if policy is None:
        raise HTTPException(404, "Cache policy not found")
    vectors = _vector_bytes(db, site)
    crops = (
        db.execute(
            text("""
        SELECT coalesce(sum(file_bytes),0) AS bytes,
               count(*) FILTER (WHERE file_bytes>0) AS count,
               count(*) FILTER (WHERE file_bytes IS NULL) AS unmeasured
        FROM archive_media WHERE site_id=:site
    """),
            {"site": site},
        )
        .mappings()
        .one()
    )
    crop_bytes = int(crops["bytes"])
    crop_count = crops["count"]
    vector_bytes = int(vectors["semantic"] or 0) + int(vectors["appearance"] or 0)
    total = vector_bytes + crop_bytes
    limit = int(policy["max_bytes"])

    # Keep at most one sample per hour. Forecasts are withheld until a full day
    # of samples exists, and use a seven-day (or shorter available) window.
    if sample:
        db.execute(
            text("""
            INSERT INTO archive_cache_samples(site_id,vector_bytes,crop_bytes)
            SELECT :site,:vectors,:crops
            WHERE NOT EXISTS (SELECT 1 FROM archive_cache_samples
              WHERE site_id=:site AND sampled_at > clock_timestamp()-interval '1 hour')
        """),
            {"site": site, "vectors": vector_bytes, "crops": crop_bytes},
        )
        db.execute(
            text("""
            DELETE FROM archive_cache_samples WHERE site_id=:site
              AND sampled_at < clock_timestamp()-interval '30 days'
        """),
            {"site": site},
        )
    sample = (
        db.execute(
            text("""
        WITH bounds AS (
          SELECT min(sampled_at) AS first_at,max(sampled_at) AS last_at,
            (array_agg(vector_bytes+crop_bytes ORDER BY sampled_at))[1] AS first_bytes,
            (array_agg(vector_bytes+crop_bytes ORDER BY sampled_at DESC))[1]
              AS last_bytes,
            count(*) AS points
          FROM archive_cache_samples WHERE site_id=:site
            AND sampled_at >= clock_timestamp()-interval '7 days'
        ) SELECT *,extract(epoch FROM last_at-first_at)/86400 AS days,
          CASE WHEN last_at>first_at THEN
            (last_bytes-first_bytes)::double precision /
            (extract(epoch FROM last_at-first_at)/86400) ELSE NULL END AS daily_bytes
          FROM bounds
    """),
            {"site": site},
        )
        .mappings()
        .one()
    )
    daily = sample["daily_bytes"]
    forecast = None
    if daily is not None and sample["days"] >= 1 and daily > 0:
        forecast = round(max(0, limit - total) / daily, 1)

    active = (
        db.execute(
            text("""
        SELECT count(*) FILTER(WHERE state='complete') AS completed_jobs,
          count(*) FILTER(WHERE state IN ('pending','leased','partial')) AS pending_jobs
        FROM archive_feature_work WHERE site_id=:site
    """),
            {"site": site},
        )
        .mappings()
        .one()
    )
    pending, failed = db.execute(
        text("""
        SELECT count(*),count(*) FILTER(WHERE attempts>0)
        FROM archive_cache_file_deletions WHERE site_id=:site
    """),
        {"site": site},
    ).one()
    disk = media_volume()
    db_bytes = db.scalar(text("SELECT pg_database_size(current_database())"))
    source_bytes = db.scalar(
        text("""
            SELECT coalesce(sum(f.file_bytes),0)
            FROM archive_source_files f
            JOIN archive_revision_status r
                ON r.site_id=f.site_id AND r.revision_id=f.revision_id
            WHERE f.site_id=:site AND r.current_revision AND r.available
        """),
        {"site": site},
    )
    extra = (
        db.execute(
            text("""
        SELECT
          (SELECT coalesce(sum(pg_column_size(edges)+pg_column_size(layout)),0)
             FROM archive_topology_revisions WHERE site_id=:site) AS map_bytes,
          (SELECT coalesce(sum(pg_column_size(result)+pg_column_size(decisions)),0)
             FROM archive_journeys WHERE site_id=:site AND reviewed_at IS NOT NULL
               AND expires_at>clock_timestamp()) AS journey_bytes
    """),
            {"site": site},
        )
        .mappings()
        .one()
    )
    last_cleanup = (
        db.execute(
            text("""
        SELECT ran_at,summary FROM archive_cache_outcomes WHERE site_id=:site
    """),
            {"site": site},
        )
        .mappings()
        .one_or_none()
    )
    return {
        "pending_files": pending,
        "volume": disk,
        "database_bytes": db_bytes,
        "source_bytes": source_bytes,
        "saved_metadata": dict(extra),
        "last_cleanup": dict(last_cleanup) if last_cleanup else None,
        "failed_files": failed,
        "policy": dict(policy),
        "usage": {
            "vector_bytes": vector_bytes,
            "crop_bytes": crop_bytes,
            "total_bytes": total,
            "crop_count": crop_count,
            "unmeasured_crops": crops["unmeasured"],
        },
        "capacity": {
            "limit_bytes": limit,
            "remaining_bytes": max(0, limit - total),
            "utilization": round(total / limit, 4),
            "estimated_days_to_limit": forecast,
            "forecast_samples": int(sample["points"] or 0),
        },
        "work": dict(active),
    }


@router.get("")
def get_cache(site: UUID, db: SessionDep):
    result = status(db, site)
    db.commit()
    return result


@router.put("")
def set_cache(site: UUID, body: Policy, db: SessionDep):
    require_site(db, site, lock=True)
    db.execute(
        text("""
        INSERT INTO archive_cache_policies(
            site_id,max_bytes,max_age,crop_retention,rolling_days
        )
        VALUES(:site,:bytes,make_interval(days=>:age),make_interval(days=>:crops),:rolling)
        ON CONFLICT(site_id) DO UPDATE SET max_bytes=excluded.max_bytes,
          max_age=excluded.max_age,crop_retention=excluded.crop_retention,
          rolling_days=CASE WHEN :update_rolling THEN excluded.rolling_days
                            ELSE archive_cache_policies.rolling_days END,
          updated_at=clock_timestamp()
    """),
        {
            "site": site,
            "bytes": body.max_bytes,
            "age": body.max_age_days,
            "crops": body.crop_retention_days,
            "rolling": body.rolling_days,
            "update_rolling": "rolling_days" in body.model_fields_set,
        },
    )
    db.commit()
    result = status(db, site)
    db.commit()
    return result


def _safe_file(locator, site):
    # Locators are database values, so validate them again at the filesystem edge.
    try:
        return media_path(locator, site)
    except ValueError:
        return None


def _segment_bytes(db, site, tracking_id, include_crops=True):
    return _tracking_bytes(db, site, [tracking_id], include_crops)


def _tracking_bytes(db, site, tracking_ids, include_crops=True):
    if not tracking_ids:
        return 0
    params = {"site": site, "work": tracking_ids}
    vectors = db.execute(
        text("""
        SELECT
          (SELECT coalesce(sum(pg_column_size(v.embedding)),0)
           FROM archive_semantic_vectors v JOIN archive_media m
             ON m.site_id=v.site_id AND m.id=v.owner_id
           JOIN archive_observations o ON o.site_id=m.site_id AND o.id=m.observation_id
           JOIN archive_tracks t ON t.site_id=o.site_id AND t.id=o.track_id
           WHERE t.site_id=:site AND t.work_id=ANY(CAST(:work AS uuid[]))) +
          (SELECT coalesce(sum(pg_column_size(v.embedding)),0)
           FROM archive_appearance_vectors v JOIN archive_tracks t
             ON t.site_id=v.site_id AND t.id=v.owner_id
           WHERE t.site_id=:site AND t.work_id=ANY(CAST(:work AS uuid[]))) AS bytes
    """),
        params,
    ).scalar_one()
    if not include_crops:
        return int(vectors)
    crops = db.scalar(
        text("""
        SELECT coalesce(sum(m.file_bytes),0) FROM archive_media m
        JOIN archive_observations o ON o.site_id=m.site_id AND o.id=m.observation_id
        JOIN archive_tracks t ON t.site_id=o.site_id AND t.id=o.track_id
        WHERE t.site_id=:site AND t.work_id=ANY(CAST(:work AS uuid[]))
    """),
        params,
    )
    return int(vectors) + int(crops)


def _discard_tracking_output(db, site, tracking_ids):
    if not tracking_ids:
        return 0
    queued = db.execute(
        text("""
        INSERT INTO archive_cache_file_deletions(site_id,locator)
        SELECT DISTINCT :site,m.locator FROM archive_media m
        JOIN archive_observations o ON o.site_id=m.site_id AND o.id=m.observation_id
        JOIN archive_tracks t ON t.site_id=o.site_id AND t.id=o.track_id
        WHERE t.site_id=:site AND t.work_id=ANY(CAST(:work AS uuid[]))
        ON CONFLICT(site_id,locator) DO NOTHING
        """),
        {"site": site, "work": tracking_ids},
    )
    # Delete vector/media children in FK order, then track observations.
    db.execute(
        text("""
        DELETE FROM archive_semantic_vectors v USING archive_media m,
          archive_observations o,archive_tracks t
        WHERE v.site_id=:site AND v.owner_id=m.id AND m.site_id=:site
          AND m.observation_id=o.id AND o.site_id=:site AND o.track_id=t.id
          AND t.site_id=:site AND t.work_id=ANY(CAST(:work AS uuid[]))
    """),
        {"site": site, "work": tracking_ids},
    )
    db.execute(
        text("""
        DELETE FROM archive_appearance_vectors v USING archive_tracks t
        WHERE v.site_id=:site AND v.owner_id=t.id AND t.site_id=:site
          AND t.work_id=ANY(CAST(:work AS uuid[]))
    """),
        {"site": site, "work": tracking_ids},
    )
    db.execute(
        text("""
        DELETE FROM archive_media m USING archive_observations o,archive_tracks t
        WHERE m.site_id=:site AND m.observation_id=o.id AND o.site_id=:site
          AND o.track_id=t.id AND t.site_id=:site AND t.work_id=ANY(CAST(:work AS uuid[]))
    """),
        {"site": site, "work": tracking_ids},
    )
    db.execute(
        text("""
        DELETE FROM archive_observations o USING archive_tracks t
        WHERE o.site_id=:site AND o.track_id=t.id AND t.site_id=:site
          AND t.work_id=ANY(CAST(:work AS uuid[]))
    """),
        {"site": site, "work": tracking_ids},
    )
    db.execute(
        text("DELETE FROM archive_tracks WHERE site_id=:site AND work_id=ANY(CAST(:work AS uuid[]))"),
        {"site": site, "work": tracking_ids},
    )
    return queued.rowcount


def _measure_existing_media(db):
    rows = (
        db.execute(
            text("""
        SELECT id,site_id,locator FROM archive_media
        WHERE file_bytes IS NULL ORDER BY site_id,id LIMIT 128
    """)
        )
        .mappings()
        .all()
    )
    sizes = []
    for row in rows:
        path = _safe_file(row["locator"], row["site_id"])
        try:
            size = path.stat().st_size if path else 0
        except OSError:
            size = 0
        sizes.append({"id": row["id"], "bytes": size})
    if sizes:
        db.execute(
            text("""
            UPDATE archive_media SET file_bytes=:bytes
            WHERE id=:id AND file_bytes IS NULL
        """),
            sizes,
        )
        db.commit()


def _drain_deletions(db, site):
    pending = (
        db.execute(
            text("""
        SELECT id,locator FROM archive_cache_file_deletions
        WHERE site_id=:site AND retry_after<=clock_timestamp()
        ORDER BY retry_after,id LIMIT 500 FOR UPDATE SKIP LOCKED
    """),
            {"site": site},
        )
        .mappings()
        .all()
    )
    removed = errors = 0
    for item in pending:
        path = _safe_file(item["locator"], site)
        try:
            if path is None:
                raise ValueError("Crop locator resolves outside the managed cache")
            if db.scalar(
                text(
                    "SELECT 1 FROM archive_media "
                    "WHERE site_id=:site AND locator=:locator"
                ),
                {"site": site, "locator": item["locator"]},
            ):
                # A restored reference takes ownership of the file again.
                db.execute(
                    text("DELETE FROM archive_cache_file_deletions WHERE id=:id"),
                    {"id": item["id"]},
                )
                continue
            path.unlink(missing_ok=True)
            db.execute(
                text("DELETE FROM archive_cache_file_deletions WHERE id=:id"),
                {"id": item["id"]},
            )
            removed += 1
        except (OSError, ValueError) as error:
            db.execute(
                text("""
                UPDATE archive_cache_file_deletions SET attempts=attempts+1,
                  last_error=:error,
                  retry_after=clock_timestamp()+
                      least(3600,30*power(2,least(attempts,7))) * interval '1 second'
                WHERE id=:id
            """),
                {"id": item["id"], "error": str(error)[:500]},
            )
            errors += 1
    db.commit()
    return removed, errors


class CleanupConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_key: str = Field(pattern=r"^[0-9]{10}[.][0-9a-f]{64}$")


# Cleanup reviews are short-lived. Restarting the local API invalidates them.
_review_secret = secrets.token_bytes(32)


def _review_key(site, policy, scope, expires):
    payload = json.dumps(
        [str(site), expires, dict(policy), scope], sort_keys=True, default=str
    ).encode()
    return f"{expires}." + hmac.new(_review_secret, payload, hashlib.sha256).hexdigest()


class CameraReset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    camera_id: UUID
    action: Literal["clear", "rebuild"]


class ConfirmCameraReset(CameraReset, CleanupConfirmation):
    pass


CAMERA_SEGMENTS = """
    SELECT seg.id FROM archive_segments seg
    JOIN archive_recording_revisions r ON r.id=seg.revision_id
    JOIN archive_channel_bindings b ON b.id=r.binding_id
    WHERE seg.site_id=:site AND b.camera_id=:camera
"""


def _camera_reset_scope(site, body, db, *, lock=False):
    from app.api.on_demand import _estimate
    from app.api.search_plans import _features

    require_site(db, site, lock=lock)
    params = {"site": site, "camera": body.camera_id}
    name = db.scalar(text("""
        SELECT name FROM archive_cameras WHERE site_id=:site AND id=:camera
    """), params)
    if name is None:
        raise HTTPException(404, "Unknown camera at this site")
    if lock:
        db.execute(text("""
            SELECT id FROM archive_index_schedules
            WHERE site_id=:site AND camera_id=:camera ORDER BY id FOR UPDATE
        """), params).all()
    work = db.execute(text("""
        SELECT id,segment_id,stage,state,attempt,last_accessed FROM archive_feature_work
        WHERE site_id=:site AND segment_id IN (""" + CAMERA_SEGMENTS + """)
        ORDER BY id
    """ + (" FOR UPDATE" if lock else "")), params).all()
    recordings = db.execute(text("""
        SELECT r.id,r.starts_at,r.ends_at,rs.available,src.adapter,src.settings,b.channel,
               f.external_key,f.modified_ns,f.file_bytes
        FROM archive_recording_revisions r
        JOIN archive_revision_status rs ON rs.revision_id=r.id AND rs.current_revision
        JOIN archive_channel_bindings b ON b.id=r.binding_id
        JOIN archive_sources src ON src.id=r.source_id
        LEFT JOIN archive_source_files f ON f.revision_id=r.id
        WHERE r.site_id=:site AND b.camera_id=:camera
          AND r.ends_at<=clock_timestamp()
        ORDER BY r.starts_at,r.id
    """), params).mappings().all()
    readable = []
    for row in recordings:
        if not row["available"] or row["adapter"] != "local-folder" or row["external_key"] is None:
            continue
        try:
            root, path = safe_candidate(
                row["settings"].get("root", ""), row["external_key"],
                os.getenv("ARCHIVE_ROOT", "/archive"),
            )
            check_channel_path(root, path, row["channel"], row["settings"])
            stat = path.stat()
            if (stat.st_size, stat.st_mtime_ns) == (row["file_bytes"], row["modified_ns"]):
                readable.append(row["id"])
        except (DiscoveryError, OSError, ValueError):
            continue
    tracking = [row.id for row in work if row.stage == "tracking"]
    estimate_bytes = _tracking_bytes(db, site, tracking)
    shared = db.scalars(text("""
        WITH selected AS (""" + CAMERA_SEGMENTS + """)
        SELECT q.id FROM archive_processing_requests q
        WHERE q.site_id=:site AND q.schedule_id IS NULL
          AND q.state IN ('queued','running','paused')
          AND EXISTS (
            SELECT 1 FROM archive_request_work rw JOIN archive_feature_work w ON w.id=rw.work_id
            JOIN selected ON selected.id=w.segment_id WHERE rw.request_id=q.id)
          AND EXISTS (
            SELECT 1 FROM archive_request_work rw JOIN archive_feature_work w ON w.id=rw.work_id
            WHERE rw.request_id=q.id AND w.segment_id NOT IN (SELECT id FROM selected))
        ORDER BY q.id
    """), params).all()
    reviews = db.scalar(text("""
        SELECT count(*) FROM archive_journeys j
        WHERE j.site_id=:site AND j.reviewed_at IS NOT NULL
          AND (
            j.result->'reference'->>'camera_id'=CAST(:camera AS text)
            OR j.result->'candidates' @> jsonb_build_array(
                jsonb_build_object('camera_id', CAST(:camera AS text)))
          )
    """), params)
    policy = db.execute(text("""
        SELECT rolling_days,updated_at FROM archive_cache_policies WHERE site_id=:site
    """), params).mappings().one()
    duration = db.scalar(text("""
        SELECT coalesce(sum(extract(epoch FROM seg.ends_at-seg.starts_at)),0)
        FROM archive_segments seg
        WHERE seg.site_id=:site AND seg.revision_id=ANY(CAST(:readable AS uuid[]))
          AND seg.version='utc5-v1' AND (CAST(:days AS integer) IS NULL OR
              seg.ends_at>=clock_timestamp()-CAST(:days AS integer)*interval '1 day')
    """), {**params, "readable": readable, "days": policy["rolling_days"]})
    features = _features()
    estimate = _estimate(db, site, {"scope": {"features": features},
        "fresh_seconds": dict.fromkeys(features, float(duration))})
    hold = db.execute(text("""
        SELECT held,reviewed_at FROM archive_index_resets WHERE site_id=:site AND camera_id=:camera
    """), params).one_or_none()
    payload = {
        "camera": name, "action": body.action, "estimated_bytes": estimate_bytes,
        "first_recording": recordings[0]["starts_at"] if recordings else None,
        "last_recording": max((row["ends_at"] for row in recordings), default=None),
        "recordings": len(recordings), "unavailable": len(recordings) - len(readable),
        "eligible_seconds": float(duration), "work_items": len(work),
        "running": sum(row.state == "leased" for row in work), "saved_reviews": reviews,
        "shared_requests": len(shared), "already_held": bool(hold and hold.held),
        **estimate,
    }
    signature = [str(body.camera_id), {key: value for key, value in payload.items() if key not in estimate}, [tuple(row) for row in work],
                 [tuple(row.values()) for row in recordings], readable, shared,
                 tuple(hold) if hold else None, features]
    return params, policy, payload, signature


@router.post("/camera-reset/preview")
def preview_camera_reset(site: UUID, body: CameraReset, db: SessionDep):
    _, policy, preview, signature = _camera_reset_scope(site, body, db)
    expiry = int(time.time()) + 300
    return {**preview, "review_key": _review_key(site, policy, signature, expiry), "expires_at": expiry}


@router.post("/camera-reset")
def apply_camera_reset(site: UUID, body: ConfirmCameraReset, db: SessionDep):
    expiry = int(body.review_key.split(".")[0])
    if expiry <= time.time():
        raise HTTPException(409, "Review expired. Preview the camera reset again.")
    params, policy, preview, signature = _camera_reset_scope(site, body, db, lock=True)
    key = _review_key(site, policy, signature, expiry)
    if not hmac.compare_digest(key, body.review_key):
        raise HTTPException(409, "Camera or index changed. Preview the reset again.")
    if preview["shared_requests"]:
        raise HTTPException(409, "Finish or cancel the shared video-processing requests before clearing this camera.")
    if body.action == "rebuild" and not preview["eligible_seconds"]:
        raise HTTPException(409, "No readable recordings match this camera and retention window.")

    db.execute(text("""
        INSERT INTO archive_index_resets(site_id,camera_id,held) VALUES(:site,:camera,:held)
        ON CONFLICT(site_id,camera_id) DO UPDATE
            SET held=EXCLUDED.held,reviewed_at=clock_timestamp()
    """), {**params, "held": body.action == "clear"})
    if body.action == "clear":
        db.execute(text("""
            INSERT INTO archive_index_camera_pauses(site_id,camera_id) VALUES(:site,:camera)
            ON CONFLICT DO NOTHING
        """), params)
    else:
        db.execute(text("""
            DELETE FROM archive_index_camera_pauses WHERE site_id=:site AND camera_id=:camera
        """), params)
    db.execute(text("""
        UPDATE archive_processing_requests q SET state='cancelled',finished_at=clock_timestamp()
        WHERE q.site_id=:site AND q.state IN ('queued','running','paused')
          AND EXISTS (
            SELECT 1 FROM archive_request_work rw JOIN archive_feature_work w ON w.id=rw.work_id
            WHERE rw.request_id=q.id AND w.segment_id IN (""" + CAMERA_SEGMENTS + """))
    """), params)
    db.execute(text("""
        UPDATE archive_request_work rw SET active=false FROM archive_feature_work w
        WHERE rw.site_id=:site AND rw.work_id=w.id
          AND w.segment_id IN (""" + CAMERA_SEGMENTS + """)
    """), params)
    db.execute(text("""
        UPDATE archive_index_schedules SET state='completed',last_error=NULL,
            updated_at=clock_timestamp()
        WHERE site_id=:site AND camera_id=:camera AND state<>'completed'
    """), params)
    db.execute(text("""
        UPDATE archive_attempts a SET finished_at=clock_timestamp(),outcome='failed',
            error_text='Revoked by an operator camera reset'
        FROM archive_feature_work w WHERE a.work_id=w.id AND a.number=w.attempt
          AND a.finished_at IS NULL AND w.site_id=:site
          AND w.segment_id IN (""" + CAMERA_SEGMENTS + """)
    """), params)
    tracking_ids = db.scalars(text("""
        SELECT id FROM archive_feature_work WHERE site_id=:site AND stage='tracking'
          AND segment_id IN (""" + CAMERA_SEGMENTS + """)
    """), params).all()
    queued_files = _discard_tracking_output(db, site, tracking_ids)
    db.execute(text("""
        UPDATE archive_feature_work SET state='evicted',output_count=NULL,
            expires=NULL,lease_owner=NULL,last_accessed=clock_timestamp()
        WHERE site_id=:site AND segment_id IN (""" + CAMERA_SEGMENTS + """)
    """), params)
    db.commit()
    return {"held": body.action == "clear", "queued_files": queued_files,
            "work_items": preview["work_items"], "unavailable": preview["unavailable"]}


@router.get("/cleanup-preview")
def preview_cleanup(site: UUID, db: SessionDep):
    return _cleanup(site, db, preview=True)


@router.post("/cleanup")
def cleanup(site: UUID, body: CleanupConfirmation, db: SessionDep):
    return _cleanup(site, db, confirmation=body.review_key)


def _cleanup(site, db, *, preview=False, confirmation=None):
    """Choose the same inactive segments for preview and execution."""
    require_site(db, site, lock=True)
    if not preview and confirmation is None:
        db.execute(
            text("""UPDATE archive_processing_requests SET result_refs=NULL
                    WHERE site_id=:site AND review_expires_at<=now()
                      AND result_refs IS NOT NULL"""),
            {"site": site},
        )
        db.execute(
            text(
                "DELETE FROM archive_journeys WHERE site_id=:site AND expires_at<=now()"
            ),
            {"site": site},
        )
    policy = (
        db.execute(
            text("""
        SELECT max_bytes,max_age,crop_retention,rolling_days,updated_at FROM archive_cache_policies
        WHERE site_id=:site FOR UPDATE
    """),
            {"site": site},
        )
        .mappings()
        .one_or_none()
    )
    if policy is None:
        raise HTTPException(404, "Cache policy not found")
    before = status(db, site, sample=not preview and confirmation is None)["usage"]["total_bytes"]
    over_budget = before > int(policy["max_bytes"])
    candidates = (
        db.execute(
            text("""
        SELECT tracking.id AS tracking_id,tracking.segment_id,
          max(w.last_accessed) AS last_accessed
        FROM archive_feature_work tracking
        JOIN archive_feature_work w ON w.site_id=tracking.site_id
          AND w.segment_id=tracking.segment_id
        WHERE tracking.site_id=:site AND tracking.stage='tracking'
          AND tracking.state='complete'
          AND tracking.last_accessed < clock_timestamp()-:age
          AND EXISTS (SELECT 1 FROM archive_feature_work cached
            WHERE cached.site_id=tracking.site_id
              AND cached.segment_id=tracking.segment_id
              AND cached.stage IN ('semantic','appearance')
              AND cached.state='complete')
          AND NOT EXISTS (
            SELECT 1 FROM archive_request_work rw
            JOIN archive_processing_requests q ON q.id=rw.request_id
            JOIN archive_feature_work sibling ON sibling.id=rw.work_id
            WHERE sibling.segment_id=tracking.segment_id AND (
              q.state='paused' OR (rw.active AND q.state IN ('queued','running')
                AND (q.schedule_id IS NOT NULL OR EXISTS (
                  SELECT 1 FROM archive_request_work link
                  JOIN archive_feature_work job ON job.id=link.work_id
                  WHERE link.request_id=q.id AND link.active
                    AND job.state IN ('pending','partial','leased','failed'))))))
          AND NOT EXISTS (
            SELECT 1 FROM archive_feature_work other
            WHERE other.segment_id=tracking.segment_id AND other.stage='tracking'
              AND other.id<>tracking.id)
          AND NOT EXISTS (SELECT 1 FROM archive_feature_work running
            WHERE running.site_id=tracking.site_id
              AND running.segment_id=tracking.segment_id AND running.state='leased')
        GROUP BY tracking.id,tracking.segment_id
        HAVING bool_and(w.last_accessed < clock_timestamp()-:age)
        ORDER BY max(w.last_accessed),tracking.id
    """),
            {"site": site, "age": policy["max_age"]},
        )
        .mappings()
        .all()
    )

    # Evidence expires only after crop_retention. Budget pressure uses the
    # shorter idle expiry to remove vectors while preserving younger evidence.
    expired = (
        db.execute(
            text("""
        SELECT tracking.id AS tracking_id,tracking.segment_id,
          max(w.last_accessed) AS last_accessed
        FROM archive_feature_work tracking
        JOIN archive_feature_work w ON w.site_id=tracking.site_id
          AND w.segment_id=tracking.segment_id
        WHERE tracking.site_id=:site AND tracking.stage='tracking'
          AND tracking.state='complete'
          AND (tracking.last_accessed < clock_timestamp()-:retention
               OR EXISTS (
                   SELECT 1 FROM archive_segments seg
                   WHERE seg.site_id=tracking.site_id AND seg.id=tracking.segment_id
                     AND seg.ends_at<clock_timestamp()
                         -CAST(:rolling AS integer)*interval '1 day'
               ))
          AND NOT EXISTS (
            SELECT 1 FROM archive_request_work rw
            JOIN archive_processing_requests q ON q.id=rw.request_id
            JOIN archive_feature_work sibling ON sibling.id=rw.work_id
            WHERE sibling.segment_id=tracking.segment_id AND (
              q.state='paused' OR (rw.active AND q.state IN ('queued','running')
                AND (q.schedule_id IS NOT NULL OR EXISTS (
                  SELECT 1 FROM archive_request_work link
                  JOIN archive_feature_work job ON job.id=link.work_id
                  WHERE link.request_id=q.id AND link.active
                    AND job.state IN ('pending','partial','leased','failed'))))))
          AND NOT EXISTS (
            SELECT 1 FROM archive_feature_work other
            WHERE other.segment_id=tracking.segment_id AND other.stage='tracking'
              AND other.id<>tracking.id)
          AND NOT EXISTS (SELECT 1 FROM archive_feature_work running
            WHERE running.site_id=tracking.site_id
              AND running.segment_id=tracking.segment_id AND running.state='leased')
        GROUP BY tracking.id,tracking.segment_id
        HAVING bool_and(w.last_accessed < clock_timestamp()-:retention)
            OR (bool_and(w.last_accessed < clock_timestamp()-interval '5 minutes')
                AND EXISTS (
                    SELECT 1 FROM archive_segments seg
                    WHERE seg.site_id=:site AND seg.id=tracking.segment_id
                      AND seg.ends_at<clock_timestamp()
                         -CAST(:rolling AS integer)*interval '1 day'
                ))
        ORDER BY max(w.last_accessed),tracking.id
    """),
            {
                "site": site,
                "retention": policy["crop_retention"],
                "rolling": policy["rolling_days"],
            },
        )
        .mappings()
        .all()
    )

    expired_ids = {row["tracking_id"] for row in expired}
    # Union candidates, but only remove cache while over budget or when evidence
    # has reached its explicit retention deadline.
    chosen = []
    seen = set()
    for row in sorted([*candidates, *expired], key=lambda x: (x["last_accessed"], x["tracking_id"])):
        if row["tracking_id"] in seen:
            continue
        is_expired = row["tracking_id"] in expired_ids
        if not over_budget and not is_expired:
            continue
        seen.add(row["tracking_id"])
        chosen.append(row)

    if preview or confirmation is not None:
        projected = before
        vectors = expired_segments = 0
        examples = {}
        scope = []
        reviewed = []
        for item in chosen:
            whole = item["tracking_id"] in expired_ids
            if not whole and projected <= int(policy["max_bytes"]):
                continue
            size = _segment_bytes(
                db, site, item["tracking_id"], include_crops=whole
            )
            projected -= size
            reviewed.append(item)
            scope.append((item["tracking_id"], item["segment_id"], item["last_accessed"], whole, size))
            if len(examples) < 12:
                examples[item["segment_id"]] = (
                    "Images and index" if whole else "Index only"
                )
            if whole:
                expired_segments += 1
            else:
                vectors += 1
        expires = int(time.time()) + 300 if preview else int(confirmation.split(".")[0])
        key = _review_key(site, policy, scope, expires)
        if confirmation is not None:
            if expires <= time.time() or not hmac.compare_digest(key, confirmation):
                raise HTTPException(409, "Cleanup scope changed or expired. Preview cleanup again.")
            # A newly protected item can be skipped, never replaced with a
            # different segment that was outside the operator's review.
            chosen = reviewed
    if preview:
        affected = (
            db.execute(
                text("""
                    SELECT s.id,c.name AS camera,s.starts_at,s.ends_at
                    FROM archive_segments s
                    JOIN archive_recording_revisions r
                        ON r.site_id=s.site_id AND r.id=s.revision_id
                    JOIN archive_channel_bindings b
                        ON b.site_id=r.site_id AND b.id=r.binding_id
                    JOIN archive_cameras c ON c.site_id=b.site_id AND c.id=b.camera_id
                    WHERE s.site_id=:site AND s.id=ANY(:segments)
                    ORDER BY c.name,s.starts_at
                """),
                {"site": site, "segments": list(examples)},
            )
            .mappings()
            .all()
            if examples
            else []
        )
        return {
            "review_key": key,
            "expires_at": expires,
            "vector_only_segments": vectors,
            "expired_evidence_segments": expired_segments,
            "estimated_managed_bytes_released": max(0, before - projected),
            "examples": [{**row, "action": examples[row["id"]]} for row in affected],
            "deletions_already_queued": db.scalar(
                text(
                    "SELECT count(*) FROM archive_cache_file_deletions "
                    "WHERE site_id=:site"
                ),
                {"site": site},
            ),
        }

    files_queued = segments = 0
    projected_bytes = before
    for item in chosen:
        locked = db.execute(
            text("""
            SELECT state,last_accessed FROM archive_feature_work
            WHERE site_id=:site AND segment_id=:segment ORDER BY id FOR UPDATE
        """),
            {"site": site, "segment": item["segment_id"]},
        ).all()
        if any(
            row.state == "leased" or row.last_accessed > item["last_accessed"]
            for row in locked
        ):
            continue
        if db.scalar(
            text("""
            SELECT EXISTS (
                SELECT 1 FROM archive_request_work rw
                JOIN archive_processing_requests q ON q.id=rw.request_id
                JOIN archive_feature_work sibling ON sibling.id=rw.work_id
                WHERE rw.site_id=:site AND sibling.segment_id=:segment
                  AND (q.state='paused' OR (rw.active
                    AND q.state IN ('queued','running')
                    AND (q.schedule_id IS NOT NULL OR EXISTS (
                        SELECT 1 FROM archive_request_work link
                        JOIN archive_feature_work job ON job.id=link.work_id
                        WHERE link.request_id=q.id AND link.active
                          AND job.state IN ('pending','partial','leased','failed')
                    ))))
            )
        """),
            {"site": site, "segment": item["segment_id"]},
        ):
            continue
        if not over_budget and item["tracking_id"] not in expired_ids:
            continue
        if over_budget and item["tracking_id"] not in expired_ids:
            if projected_bytes <= int(policy["max_bytes"]):
                continue
        projected_bytes -= _segment_bytes(
            db, site, item["tracking_id"], include_crops=item["tracking_id"] in expired_ids
        )
        db.execute(
            text("""
            UPDATE archive_request_work rw SET active=false
            FROM archive_feature_work w
            WHERE rw.work_id=w.id AND w.segment_id=:segment AND rw.active
        """),
            {"segment": item["segment_id"]},
        )
        if item["tracking_id"] not in expired_ids:
            # Budget pressure may discard recomputable vectors, while evidence
            # crops stay available until their independent retention deadline.
            db.execute(
                text("""
                DELETE FROM archive_semantic_vectors v USING archive_media m,
                  archive_observations o,archive_tracks t
                WHERE v.site_id=:site AND v.owner_id=m.id AND m.site_id=:site
                  AND m.observation_id=o.id AND o.site_id=:site AND o.track_id=t.id
                  AND t.site_id=:site AND t.work_id=:work
            """),
                {"site": site, "work": item["tracking_id"]},
            )
            db.execute(
                text("""
                DELETE FROM archive_appearance_vectors v USING archive_tracks t
                WHERE v.site_id=:site AND v.owner_id=t.id AND t.site_id=:site
                  AND t.work_id=:work
            """),
                {"site": site, "work": item["tracking_id"]},
            )
            db.execute(
                text("""
                UPDATE archive_feature_work SET state='evicted',output_count=NULL,
                  expires=NULL,lease_owner=NULL
                WHERE site_id=:site AND segment_id=:segment
                  AND stage IN ('semantic','appearance') AND state='complete'
            """),
                {"site": site, "segment": item["segment_id"]},
            )
            segments += 1
            continue
        files_queued += _discard_tracking_output(db, site, [item["tracking_id"]])
        db.execute(
            text("""
            UPDATE archive_feature_work SET state='evicted',output_count=NULL,
              expires=NULL,lease_owner=NULL
            WHERE site_id=:site AND segment_id=:segment
              AND state IN ('complete','partial','failed','pending','leased','blocked')
        """),
            {"site": site, "segment": item["segment_id"]},
        )
        segments += 1

    # Clean abandoned attempt files only after their retention age and while no
    # worker owns a lease in the site. Unreferenced recent files may be active
    # worker output that has not yet been published to archive_media.
    leased = db.scalar(
        text("""
        SELECT EXISTS(SELECT 1 FROM archive_feature_work
          WHERE site_id=:site AND state='leased')
    """),
        {"site": site},
    )
    if not leased and confirmation is None:
        referenced = set(
            db.execute(
                text("""
            SELECT locator FROM archive_media WHERE site_id=:site
        """),
                {"site": site},
            )
            .scalars()
            .all()
        )
        cutoff = time.time() - policy["crop_retention"].total_seconds()
        for locator, _size, modified in _site_files(site):
            parts = Path(locator).parts
            if len(parts) != 5 or not locator.endswith(".jpg"):
                continue
            try:
                UUID(parts[2])
                work, attempt = parts[3].rsplit("-a", 1)
                UUID(work)
                if not attempt.isdecimal():
                    continue
            except ValueError:
                continue
            if locator in referenced or modified >= cutoff:
                continue
            db.execute(
                text("""
                INSERT INTO archive_cache_file_deletions(site_id,locator)
                VALUES(:site,:locator) ON CONFLICT(site_id,locator) DO NOTHING
            """),
                {"site": site, "locator": locator},
            )
            files_queued += 1
    db.commit()
    removed_files, file_errors = _drain_deletions(db, site)
    after = status(db, site, sample=False)["usage"]["total_bytes"]
    result = {
        "evicted_segments": segments,
        "queued_crop_deletions": files_queued,
        "removed_crop_files": removed_files,
        "crop_delete_errors": file_errors,
        "bytes_before": before,
        "bytes_after": after,
        "bytes_released": max(0, before - after),
        "within_budget": after <= int(policy["max_bytes"]),
        "policy_age_days": policy["max_age"].total_seconds() / 86400,
        "evidence_retention_days": policy["crop_retention"].total_seconds() / 86400,
    }

    db.execute(
        text("""
        INSERT INTO archive_cache_outcomes(site_id,summary)
        VALUES(:site,CAST(:summary AS jsonb))
        ON CONFLICT (site_id) DO UPDATE
        SET summary=excluded.summary,ran_at=clock_timestamp()
    """),
        {"site": site, "summary": json.dumps(result)},
    )
    db.commit()
    return result


@router.post("/retry-removals")
def retry_removals(site: UUID, db: SessionDep):
    require_site(db, site, lock=True)
    db.execute(
        text("""
        UPDATE archive_cache_file_deletions SET retry_after=clock_timestamp()
        WHERE site_id=:site AND attempts>0
    """),
        {"site": site},
    )
    removed, errors = _drain_deletions(db, site)
    return {"removed_crop_files": removed, "crop_delete_errors": errors}


def maintenance_loop(stop):
    """Apply configured budgets and drain file deletions every five minutes."""
    from time import monotonic

    from app.storage.database import get_engine

    next_cleanup = monotonic() + 300
    while not stop.wait(5):
        try:
            with get_engine().connect() as db:
                _measure_existing_media(db)
                if monotonic() >= next_cleanup:
                    next_cleanup = monotonic() + 300
                    sites = db.scalars(
                        text("SELECT site_id FROM archive_cache_policies")
                    ).all()
                    for site in sites:
                        with get_engine().connect() as connection:
                            _cleanup(site, connection)
                sites = db.scalars(
                    text("""
                    SELECT DISTINCT site_id FROM archive_cache_file_deletions
                    WHERE retry_after<=clock_timestamp()
                """)
                ).all()
            for site in sites:
                with get_engine().connect() as db:
                    require_site(db, site, lock=True)
                    _drain_deletions(db, site)
        except Exception:
            logging.exception("Archive cache maintenance failed")
