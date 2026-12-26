"""Optional indexing of finalized M3 catalogue segments."""

import logging
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict
from sqlalchemy import text

from app.api.on_demand import PlanRequest, attach_work
from app.api.registry import require_site
from app.api.runs import SessionDep
from app.api.search_plans import _features
from app.storage.database import get_engine
from app.storage.scheduler import inspect_scope

router = APIRouter(
    prefix="/v2/sites/{site}/indexing-schedules", tags=["Background indexing"]
)
OPEN_END = datetime(9999, 1, 1, tzinfo=UTC)


class ScheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    camera_id: UUID
    start_after: AwareDatetime
    end_before: AwareDatetime | None = None
    mode: Literal["continuous", "hybrid"] = "continuous"


# Use segment identity, not a high-water timestamp, so late arrivals and
# replacement revisions are picked up even behind the displayed cursor.
READY = """
FROM archive_segments seg
JOIN archive_recording_revisions r ON r.id=seg.revision_id
JOIN archive_revision_status rs ON rs.revision_id=r.id
JOIN archive_channel_bindings b ON b.id=r.binding_id
WHERE seg.site_id=s.site_id AND b.camera_id=s.camera_id
  AND r.source_id=s.source_id AND rs.current_revision AND rs.available
  AND seg.version='utc5-v1' AND seg.ends_at>s.start_after
  AND seg.starts_at<s.end_before AND r.ends_at<=clock_timestamp()
  AND NOT EXISTS (
    SELECT 1 FROM archive_processing_requests q
    JOIN archive_request_work rw ON rw.request_id=q.id
    JOIN archive_feature_work w ON w.id=rw.work_id
    WHERE q.schedule_id=s.id AND w.segment_id=seg.id
      AND q.state='completed')
"""


@router.get("")
def get_schedules(site: UUID, db: SessionDep):
    require_site(db, site)
    return (
        db.execute(
            text(
                """
        SELECT s.*,c.name AS camera, backlog.*, progress.*
        FROM archive_index_schedules s
        JOIN archive_cameras c ON c.id=s.camera_id
        CROSS JOIN LATERAL (
          SELECT count(*) AS backlog,min(seg.starts_at) AS oldest_pending
        """
                + READY
                + """
        ) backlog
        CROSS JOIN LATERAL (
          SELECT count(*) AS jobs,
            count(*) FILTER (WHERE w.state='complete') AS done
          FROM archive_processing_requests q
          JOIN archive_request_work rw ON rw.request_id=q.id
          JOIN archive_feature_work w ON w.id=rw.work_id
          WHERE q.schedule_id=s.id
        ) progress
        WHERE s.site_id=:site ORDER BY c.name
    """
            ),
            {"site": site},
        )
        .mappings()
        .all()
    )


@router.post("", status_code=201)
def create_schedule(site: UUID, body: ScheduleRequest, db: SessionDep):
    end = body.end_before or OPEN_END
    if end <= body.start_after:
        raise HTTPException(422, "End must follow start")
    params = dict(
        site=site,
        camera=body.camera_id,
        start=body.start_after,
        end=end,
        mode=body.mode,
    )
    sources = db.scalars(
        text("""
        SELECT DISTINCT b.source_id FROM archive_channel_bindings b
        JOIN archive_sources src ON src.id=b.source_id
        WHERE b.site_id=:site AND b.camera_id=:camera
          AND b.active && tstzrange(:start,:end,'[)')
          AND src.adapter='local-folder'
    """),
        params,
    ).all()
    if len(sources) != 1:
        raise HTTPException(422, "Choose a range with one mapped archive source")
    row = (
        db.execute(
            text("""
        INSERT INTO archive_index_schedules(
          site_id,camera_id,source_id,start_after,end_before,mode,cursor_at)
        VALUES(:site,:camera,:source,:start,:end,:mode,:start)
        ON CONFLICT DO NOTHING RETURNING *
    """),
            dict(params, source=sources[0]),
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise HTTPException(409, "Stop the existing schedule before replacing it")
    db.commit()
    return dict(row)


@router.post("/{schedule}/{action}")
def control(
    site: UUID,
    schedule: UUID,
    action: Literal["pause", "resume", "stop"],
    db: SessionDep,
):
    params = dict(site=site, id=schedule)
    state = db.scalar(
        text("""
        SELECT state FROM archive_index_schedules
        WHERE site_id=:site AND id=:id FOR UPDATE
    """),
        params,
    )
    if not state:
        raise HTTPException(404, "Unknown schedule")
    if (
        action == "pause"
        and state != "active"
        or action == "resume"
        and state not in {"paused", "failed"}
    ):
        raise HTTPException(409, "Schedule state changed. Refresh and try again.")
    resume = action == "resume"
    if resume and state == "failed":
        # Keep attempt numbers monotonic so a stale worker cannot publish.
        db.execute(
            text("""
            UPDATE archive_feature_work w SET state='pending'
            FROM archive_request_work rw
            JOIN archive_processing_requests q ON q.id=rw.request_id
            WHERE w.id=rw.work_id AND q.schedule_id=:id
              AND q.state IN ('queued','running','paused')
              AND w.state IN ('failed','blocked')
        """),
            params,
        )
    params.update(
        active=resume,
        next_state={"pause": "paused", "resume": "queued", "stop": "cancelled"}[action],
    )
    # Leave an existing lease intact. An interactive subscriber may need it.
    db.execute(
        text("""
        UPDATE archive_request_work rw SET active=:active
        FROM archive_processing_requests q WHERE rw.request_id=q.id
          AND q.schedule_id=:id AND q.state IN ('queued','running','paused')
    """),
        params,
    )
    db.execute(
        text("""
        UPDATE archive_processing_requests SET state=:next_state,
          finished_at=CASE WHEN :next_state='cancelled' THEN now() END
        WHERE schedule_id=:id AND state IN ('queued','running','paused')
    """),
        params,
    )
    if action == "stop":
        db.execute(text("DELETE FROM archive_index_schedules WHERE id=:id"), params)
        result = {"deleted": schedule}
    else:
        result = dict(
            db.execute(
                text("""
            UPDATE archive_index_schedules SET state=:status,last_error=NULL,
            updated_at=clock_timestamp() WHERE id=:id RETURNING *
        """),
                dict(params, status="active" if resume else "paused"),
            )
            .mappings()
            .one()
        )
    db.commit()
    return result


@router.delete("/{schedule}")
def stop_schedule(site: UUID, schedule: UUID, db: SessionDep):
    return control(site, schedule, "stop", db)


def settle(db, item):
    """Advance only after every subscribed stage has finished."""
    pending = (
        db.execute(
            text("""
        SELECT q.id,p.scope, bool_and(w.state='complete') AS done,
          bool_or(w.state='blocked' OR
            (w.state='failed' AND w.attempt>=3)) AS broken
        FROM archive_processing_requests q
        JOIN archive_processing_plans p ON p.id=q.plan_id
        JOIN archive_request_work rw ON rw.request_id=q.id
        JOIN archive_feature_work w ON w.id=rw.work_id
        WHERE q.schedule_id=:id AND q.state IN ('queued','running')
        GROUP BY q.id,p.scope
    """),
            {"id": item["id"]},
        )
        .mappings()
        .all()
    )
    for row in pending:
        if row["broken"]:
            raise ValueError("Worker retries exhausted. Review the failed segment.")
        if not row["done"]:
            return False
        db.execute(
            text("""
            UPDATE archive_processing_requests SET state='completed',
              finished_at=clock_timestamp() WHERE id=:id
        """),
            {"id": row["id"]},
        )
        db.execute(
            text("""
            UPDATE archive_request_work SET active=false WHERE request_id=:id
        """),
            {"id": row["id"]},
        )
        db.execute(
            text("""
            UPDATE archive_index_schedules SET cursor_at=greatest(cursor_at,:end)
            WHERE id=:id
        """),
            {"end": datetime.fromisoformat(row["scope"]["ends_at"]), "id": item["id"]},
        )
    return True


def advance(db, item):
    if not settle(db, item):
        return 0
    if item["mode"] == "hybrid" and db.scalar(
        text("""
        SELECT EXISTS(SELECT 1 FROM archive_processing_requests q
        JOIN archive_request_work rw ON q.id=rw.request_id
        JOIN archive_feature_work w ON w.id=rw.work_id
        WHERE q.schedule_id IS NULL AND rw.active
          AND (w.state IN ('pending','leased','partial','evicted')
               OR (w.state='failed' AND w.attempt<3)))
    """)
    ):
        return 0
    segment = (
        db.execute(
            text(
                """
        SELECT x.* FROM archive_index_schedules s CROSS JOIN LATERAL (
          SELECT seg.id,seg.starts_at,seg.ends_at
        """
                + READY
                + """
          ORDER BY seg.starts_at,seg.id LIMIT 1
        ) x WHERE s.id=:id
    """
            ),
            {"id": item["id"]},
        )
        .mappings()
        .one_or_none()
    )
    if not segment:
        if item["end_before"] <= datetime.now(UTC) and not db.scalar(
            text("""
                SELECT EXISTS(
                  SELECT 1 FROM archive_recording_revisions r
                  JOIN archive_revision_status rs ON rs.revision_id=r.id
                  JOIN archive_channel_bindings b ON b.id=r.binding_id
                  WHERE b.camera_id=:camera AND r.source_id=:source
                    AND rs.available AND rs.current_revision
                    AND r.starts_at<:end AND r.ends_at>clock_timestamp())
            """),
            dict(
                camera=item["camera_id"],
                source=item["source_id"],
                end=item["end_before"],
            ),
        ):
            db.execute(
                text("""
                UPDATE archive_index_schedules SET state='completed',
                  last_error=CASE WHEN cursor_at=start_after
                    THEN 'No finalized recordings in this range' END
                WHERE id=:id
            """),
                {"id": item["id"]},
            )
        return 0
    features = _features()
    scope = PlanRequest(
        camera_ids=[item["camera_id"]],
        starts_at=max(segment["starts_at"], item["start_after"]),
        ends_at=min(segment["ends_at"], item["end_before"]),
        features=features,
    )
    site = item["site_id"]
    inspection = inspect_scope(db, site, scope.model_dump())
    selected = [s for s in inspection["segments"] if s["segment_id"] == segment["id"]]
    if inspection["source_conflicts"] or not selected:
        raise ValueError("Check the source file, availability and channel mapping.")
    plan = db.scalar(
        text("""
        INSERT INTO archive_processing_plans(site_id,scope,expires_at)
        VALUES (:site,CAST(:scope AS jsonb),now()) RETURNING id
    """),
        {"site": site, "scope": scope.model_dump_json()},
    )
    request = db.scalar(
        text("""
        INSERT INTO archive_processing_requests(
          site_id,plan_id,idempotency_key,state,schedule_id)
        VALUES (:site,:plan,:key,'queued',:schedule) RETURNING id
    """),
        dict(site=site, plan=plan, key=f"m12-{plan}", schedule=item["id"]),
    )
    attach_work(db, site, request, selected, features, 1)
    settle(db, item)
    return 1


def tick(db, site=None):
    rows = (
        db.execute(
            text("""
        SELECT * FROM archive_index_schedules WHERE state='active'
          AND (CAST(:site AS uuid) IS NULL OR site_id=:site)
        ORDER BY updated_at,id LIMIT 16 FOR UPDATE SKIP LOCKED
    """),
            {"site": site},
        )
        .mappings()
        .all()
    )
    queued = 0
    for item in rows:
        try:
            with db.begin_nested():
                queued += advance(db, item)
            db.execute(
                text("""
                UPDATE archive_index_schedules SET updated_at=clock_timestamp()
                WHERE id=:id
            """),
                {"id": item["id"]},
            )
        except Exception as exc:
            logging.exception("Schedule %s failed", item["id"])
            error = str(exc) if isinstance(exc, ValueError) else "Check scheduler logs"
            db.execute(
                text("""
                UPDATE archive_index_schedules SET state='failed',last_error=:error
                WHERE id=:id
            """),
                {"id": item["id"], "error": error[:500]},
            )
    return queued


@router.post("/tick")
def post_tick(site: UUID, db: SessionDep):
    require_site(db, site)
    count = tick(db, site)
    db.commit()
    return {"windows_queued": count}


def scheduler_loop(stop):
    while not stop.is_set():
        try:
            with get_engine().begin() as db:
                tick(db)
        except Exception:
            logging.exception("Background indexing scheduler failed")
        stop.wait(10)
