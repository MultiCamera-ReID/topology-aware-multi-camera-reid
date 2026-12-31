"""Explicit-scope planning and persistent on-demand worker scheduling."""

import os
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)
from sqlalchemy import text

from app.api.registry import require_site
from app.api.runs import SessionDep
from app.reid.registry import archive_identity
from app.storage import archive
from app.storage.discovery import DiscoveryError, check_channel_path, safe_candidate
from app.storage.indexing_health import media_volume, note_contact
from app.storage.scheduler import MAX_SEGMENTS, inspect_scope, lease_one

router = APIRouter(prefix="/v2", tags=["On-demand processing"])
Fingerprint = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9._:-]{1,160}$")]
WorkerName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
FEATURES = {"tracking", "appearance", "semantic"}


def require_archive_identity(feature):
    """Resolve saved work before accepting or serving appearance vectors."""
    try:
        return archive_identity(feature)
    except ValueError as exc:
        raise HTTPException(
            503, "Archive appearance encoder unavailable or invalid."
        ) from exc


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    camera_ids: list[UUID] = Field(min_length=1, max_length=256)
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    features: dict[str, Fingerprint] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def validate_scope(self):
        if self.starts_at >= self.ends_at:
            raise ValueError("Search end must follow its start")
        if self.ends_at - self.starts_at > timedelta(days=31):
            raise ValueError("One processing request can cover at most 31 days")
        if not set(self.features) <= FEATURES:
            raise ValueError("Choose tracking, appearance or semantic features")
        appearance = self.features.get("appearance", "")
        if appearance.startswith("stage2:") or appearance == "stage2":
            archive_identity(appearance)
            if appearance.split(":")[-1] != self.features.get("tracking"):
                raise ValueError("Appearance model requires matching tracking work")
        if (
            {"appearance", "semantic"} & set(self.features)
        ) and "tracking" not in self.features:
            raise ValueError("Appearance and semantic features require tracking")
        if len(set(self.camera_ids)) != len(self.camera_ids):
            raise ValueError("Camera IDs must be unique")
        return self


class ClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    worker_id: WorkerName
    lease_seconds: int = Field(default=300, ge=30, le=1800)


class AttemptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    worker_id: WorkerName
    attempt: int = Field(ge=1)


class CompleteRequest(AttemptRequest):
    output_count: int = Field(ge=0)


class FailRequest(AttemptRequest):
    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]


def _scope(model):
    return {
        "camera_ids": model.camera_ids,
        "starts_at": model.starts_at,
        "ends_at": model.ends_at,
        "features": model.features,
    }


def _estimate(db, site, inspection):
    """Estimate incremental one-worker time from matching local attempts."""
    # Seconds per minute on SCOUT camera 1, including model startup.
    baseline = {"tracking": 19.131, "appearance": 23.921, "semantic": 29.174}
    seconds = 0.0
    fallback = []
    for stage, duration in inspection["fresh_seconds"].items():
        if not duration:
            continue
        rate = db.scalar(
            text("""SELECT sum(elapsed)/nullif(sum(duration),0) FROM (
                SELECT extract(epoch FROM a.finished_at-a.started) AS elapsed,
                       extract(epoch FROM s.ends_at-s.starts_at) AS duration
                FROM archive_attempts a
                JOIN archive_feature_work w ON a.work_id=w.id
                JOIN archive_segments s ON w.segment_id=s.id
                WHERE w.site_id=:site AND w.stage=:stage AND w.fingerprint=:key
                    AND a.outcome='completed' AND a.finished_at>a.started
                ORDER BY a.finished_at DESC LIMIT 50
            ) recent"""),
            {
                "site": site,
                "stage": stage,
                "key": inspection["scope"]["features"][stage],
            },
        )
        if rate is None:
            fallback.append(stage)
            rate = baseline[stage] / 60
        seconds += duration * float(rate)
    return {"new_work_seconds": round(seconds, 2), "baseline_stages": fallback}


def _preview_data(inspection):
    return {
        "coverage": inspection["coverage"],
        "source_conflicts": inspection["source_conflicts"],
        "unavailable_recordings": inspection["unavailable_recordings"],
        "segment_count": len(inspection["segments"]),
        "work_counts": inspection["work_counts"],
        "can_submit": not inspection["source_conflicts"],
        "max_segments": MAX_SEGMENTS,
    }


def _inspect(db, site, scope, **options):
    try:
        return inspect_scope(db, site, scope, **options)
    except OverflowError as error:
        raise HTTPException(413, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


def inspect_index_snapshot(db, site, scope_data):
    snapshot = scope_data.get("indexed_work")
    scope = PlanRequest.model_validate(
        {key: value for key, value in scope_data.items() if key != "indexed_work"}
    )
    return _inspect(
        db, site, _scope(scope), indexed=snapshot is not None, snapshot=snapshot
    )


def make_indexed_plan(site, body, db):
    import json

    inspection = _inspect(db, site, _scope(body), indexed=True)
    expires = datetime.now(UTC) + timedelta(minutes=10)
    plan_id = db.scalar(
        text("""INSERT INTO archive_processing_plans(site_id,scope,expires_at)
                VALUES (:site,CAST(:scope AS jsonb),:expires) RETURNING id"""),
        {
            "site": site,
            "scope": json.dumps(
                {
                    **body.model_dump(mode="json"),
                    "indexed_work": inspection["indexed_work"],
                }
            ),
            "expires": expires,
        },
    )
    return {
        "id": plan_id,
        "expires_at": expires,
        **_preview_data(inspection),
        "can_submit": bool(inspection["segments"])
        and not inspection["source_conflicts"],
        "indexed_only": True,
    }


def attach_work(db, site, request_id, segments, features, queue_class):
    ordered_features = [
        stage for stage in ("tracking", "appearance", "semantic") if stage in features
    ]
    for segment in segments:
        work_by_stage = {}
        for stage in ordered_features:
            fingerprint = features[stage]
            work_id = db.scalar(
                text(
                    """INSERT INTO archive_feature_work(
                        site_id,segment_id,stage,fingerprint,state,queue_class)
                    VALUES (:site,:segment,:stage,:fingerprint,'pending',:queue)
                    ON CONFLICT (segment_id,stage,fingerprint) DO NOTHING
                    RETURNING id"""
                ),
                {
                    "site": site,
                    "segment": segment["segment_id"],
                    "queue": queue_class,
                    "stage": stage,
                    "fingerprint": fingerprint,
                },
            )
            if work_id is None:
                work_id = db.scalar(
                    text(
                        """UPDATE archive_feature_work
                        SET last_accessed=clock_timestamp()
                        WHERE segment_id=:segment AND stage=:stage
                          AND fingerprint=:fingerprint RETURNING id"""
                    ),
                    {
                        "segment": segment["segment_id"],
                        "stage": stage,
                        "fingerprint": fingerprint,
                    },
                )
            work_by_stage[stage] = work_id
            if stage != "tracking" and "tracking" in work_by_stage:
                db.execute(
                    text(
                        """INSERT INTO archive_work_dependencies(
                            site_id,work_id,prerequisite_work_id)
                        VALUES (:site,:work,:prerequisite)
                        ON CONFLICT DO NOTHING"""
                    ),
                    {
                        "site": site,
                        "work": work_id,
                        "prerequisite": work_by_stage["tracking"],
                    },
                )
            db.execute(
                text(
                    """INSERT INTO archive_request_work(site_id,request_id,work_id)
                    VALUES (:site,:request,:work)
                    ON CONFLICT (request_id,work_id) DO UPDATE
                    SET active=true,attached_at=clock_timestamp()"""
                ),
                {"site": site, "request": request_id, "work": work_id},
            )


def _existing_request(db, site, key):
    return (
        db.execute(
            text(
                """SELECT id,plan_id FROM archive_processing_requests
            WHERE site_id=:site AND idempotency_key=:key"""
            ),
            {"site": site, "key": key},
        )
        .mappings()
        .one_or_none()
    )


def _request_status(db, site, request_id):
    request = (
        db.execute(
            text(
                """SELECT q.id,q.plan_id,q.state,q.created_at,q.finished_at,p.scope,
                   p.original_prompt, p.interpretation
            FROM archive_processing_requests q
            JOIN archive_processing_plans p ON p.site_id=q.site_id AND p.id=q.plan_id
            WHERE q.site_id=:site AND q.id=:request"""
            ),
            {"site": site, "request": request_id},
        )
        .mappings()
        .one_or_none()
    )
    if request is None:
        raise HTTPException(404, "Unknown processing request")
    rows = (
        db.execute(
            text(
                """SELECT w.state,count(*) AS count
                FROM archive_request_work rw
                JOIN archive_feature_work w ON w.site_id=rw.site_id AND w.id=rw.work_id
                WHERE rw.site_id=:site AND rw.request_id=:request
                GROUP BY w.state"""
            ),
            {"site": site, "request": request_id},
        )
        .mappings()
        .all()
    )
    issue_rows = (
        db.execute(
            text(
                """SELECT w.id AS work_id,w.stage,w.state,w.attempt,
                          s.starts_at,s.ends_at,b.camera_id,last.error_text
                FROM archive_request_work rw
                JOIN archive_feature_work w
                  ON w.site_id=rw.site_id AND w.id=rw.work_id
                JOIN archive_segments s ON s.site_id=w.site_id AND s.id=w.segment_id
                JOIN archive_recording_revisions r
                  ON r.site_id=s.site_id AND r.id=s.revision_id
                JOIN archive_channel_bindings b
                  ON b.site_id=r.site_id AND b.id=r.binding_id
                LEFT JOIN LATERAL (
                    SELECT error_text FROM archive_attempts
                    WHERE work_id=w.id ORDER BY number DESC LIMIT 1
                ) last ON true
                WHERE rw.site_id=:site AND rw.request_id=:request
                  AND w.state IN ('failed','blocked')
                ORDER BY s.starts_at,w.stage LIMIT 100"""
            ),
            {"site": site, "request": request_id},
        )
        .mappings()
        .all()
    )
    counts = {row["state"]: row["count"] for row in rows}
    total = sum(counts.values())
    completed = counts.get("complete", 0)
    pending = (
        counts.get("pending", 0) + counts.get("partial", 0) + counts.get("evicted", 0)
    )
    leased = counts.get("leased", 0)
    failed = counts.get("failed", 0)
    blocked = counts.get("blocked", 0)
    status = request["state"]
    inspection = inspect_index_snapshot(db, site, request["scope"])
    coverage = inspection["coverage"]
    indexed = request["scope"].get("indexed_work")
    changed = indexed is not None and (
        indexed != inspection["indexed_work"] or bool(inspection["source_conflicts"])
    )
    if status not in {"paused", "cancelled"}:
        has_gap = any(item["missing_seconds"] > 0 for item in coverage)
        if indexed is not None:
            status = "partial" if has_gap or changed else "completed"
            pending = leased = 0
        elif failed or blocked:
            status = "partial" if completed or pending or leased else "failed"
        elif pending or leased:
            status = "running" if leased else "queued"
        else:
            status = "partial" if has_gap else "completed"
    return {
        "id": request["id"],
        "plan_id": request["plan_id"],
        "prompt": request["original_prompt"],
        "input_mode": (request["interpretation"] or {}).get("input_mode", "text"),
        "interpretation": request["interpretation"],
        "status": status,
        "evicted": counts.get("evicted", 0),
        "indexed_only": indexed is not None,
        "index_changed": changed,
        "created_at": request["created_at"],
        "finished_at": request["finished_at"],
        "work": {
            "total": total,
            "complete": completed,
            "queued": pending,
            "leased": leased,
            "failed": failed,
            "blocked": blocked,
        },
        "coverage": coverage,
        "unavailable_recordings": inspection["unavailable_recordings"],
        "work_issues": [dict(row) for row in issue_rows],
    }


@router.post("/sites/{site}/work-plans")
def make_plan(site: UUID, body: PlanRequest, db: SessionDep):
    if (
        db.scalar(text("SELECT id FROM archive_sites WHERE id=:site"), {"site": site})
        is None
    ):
        raise HTTPException(404, "Unknown site")
    scope = _scope(body)
    inspection = _inspect(db, site, scope)
    estimate = _estimate(db, site, inspection)
    plan_id = db.scalar(
        text(
            """INSERT INTO archive_processing_plans(site_id,scope,expires_at)
            VALUES (:site,CAST(:scope AS jsonb),:expires) RETURNING id"""
        ),
        {
            "site": site,
            "scope": body.model_dump_json(),
            "expires": datetime.now(UTC) + timedelta(minutes=10),
        },
    )
    db.commit()
    return {
        "id": plan_id,
        "estimate": estimate,
        "expires_at": datetime.now(UTC) + timedelta(minutes=10),
        **_preview_data(inspection),
    }


@router.post("/sites/{site}/work-plans/{plan}/submit", status_code=202)
def submit_plan(
    site: UUID,
    plan: UUID,
    db: SessionDep,
    idempotency_key: Annotated[
        str, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    ],
):
    require_site(db, site, lock=True)
    existing = _existing_request(db, site, idempotency_key)
    if existing:
        if existing["plan_id"] != plan:
            raise HTTPException(409, "Idempotency key belongs to a different plan")
        return _request_status(db, site, existing["id"])
    plan_row = (
        db.execute(
            text(
                """SELECT scope,expires_at,original_prompt FROM archive_processing_plans
            WHERE site_id=:site AND id=:plan FOR UPDATE"""
            ),
            {"site": site, "plan": plan},
        )
        .mappings()
        .one_or_none()
    )
    if plan_row is None:
        raise HTTPException(404, "Unknown work plan")
    if plan_row["original_prompt"] is not None or "indexed_work" in plan_row["scope"]:
        raise HTTPException(409, "Submit prompt plans through Search")
    if plan_row["expires_at"] <= datetime.now(UTC):
        raise HTTPException(410, "Work plan expired; create a fresh plan")
    try:
        scope = PlanRequest.model_validate(plan_row["scope"])
    except ValidationError as exc:
        raise HTTPException(409, "Work plan or encoder is no longer valid.") from exc
    if db.scalar(
        text("""
        SELECT EXISTS (
            SELECT 1 FROM archive_index_resets WHERE site_id=:site AND held
              AND camera_id=ANY(CAST(:cameras AS uuid[]))
        )
    """),
        {"site": site, "cameras": scope.camera_ids},
    ):
        raise HTTPException(
            409, "A selected camera has a cleared index. Review a rebuild in Storage."
        )
    inspection = _inspect(db, site, _scope(scope))
    if inspection["source_conflicts"]:
        raise HTTPException(
            409,
            "Selected camera has overlapping current recordings; resolve the source "
            "mapping before scheduling",
        )
    request_id = db.scalar(
        text(
            """INSERT INTO archive_processing_requests(
                site_id,plan_id,idempotency_key,state)
            VALUES (:site,:plan,:key,'queued')
            ON CONFLICT (site_id,idempotency_key) DO NOTHING RETURNING id"""
        ),
        {"site": site, "plan": plan, "key": idempotency_key},
    )
    if request_id is None:
        existing = _existing_request(db, site, idempotency_key)
        if existing is None or existing["plan_id"] != plan:
            db.rollback()
            raise HTTPException(409, "Idempotency key was used by another plan")
        return _request_status(db, site, existing["id"])

    attach_work(db, site, request_id, inspection["segments"], scope.features, 0)
    if not inspection["segments"]:
        has_gap = any(item["missing_seconds"] for item in inspection["coverage"])
        db.execute(
            text(
                """UPDATE archive_processing_requests SET state=:state,finished_at=now()
                WHERE site_id=:site AND id=:request"""
            ),
            {
                "site": site,
                "request": request_id,
                "state": "partial" if has_gap else "completed",
            },
        )
    db.commit()
    return _request_status(db, site, request_id)


@router.get("/sites/{site}/work-requests/{request}")
def get_request(site: UUID, request: UUID, db: SessionDep):
    return _request_status(db, site, request)


def _set_subscriber_state(site, request, db, state):
    require_site(db, site, lock=True)
    current = _request_status(db, site, request)
    if state == "queued" and current["prompt"] is not None:
        raise HTTPException(409, "Review a fresh search of indexed footage")
    if state != "cancelled" and current["status"] in {
        "completed",
        "partial",
        "failed",
        "cancelled",
    }:
        raise HTTPException(409, f"Cannot {state} a {current['status']} request")
    row = db.execute(
        text(
            "SELECT state,schedule_id FROM archive_processing_requests "
            "WHERE site_id=:site AND id=:request FOR UPDATE"
        ),
        {"site": site, "request": request},
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Unknown processing request")
    if row.schedule_id is not None:
        raise HTTPException(409, "Use the indexing schedule controls")
    if row.state == "cancelled" or (
        state != "cancelled" and row.state in {"completed", "partial", "failed"}
    ):
        raise HTTPException(409, f"Cannot {state} a {row.state} request")
    active = state in {"queued", "running"}
    db.execute(
        text(
            "UPDATE archive_request_work SET active=:active "
            "WHERE site_id=:site AND request_id=:request"
        ),
        {"site": site, "request": request, "active": active},
    )
    db.execute(
        text(
            """UPDATE archive_processing_requests SET state=:state,
                finished_at=CASE WHEN :state='cancelled' THEN clock_timestamp()
                                 ELSE NULL END
            WHERE site_id=:site AND id=:request"""
        ),
        {"site": site, "request": request, "state": state},
    )
    db.commit()
    return _request_status(db, site, request)


@router.post("/sites/{site}/work-requests/{request}/pause")
def pause_request(site: UUID, request: UUID, db: SessionDep):
    return _set_subscriber_state(site, request, db, "paused")


@router.post("/sites/{site}/work-requests/{request}/resume")
def resume_request(site: UUID, request: UUID, db: SessionDep):
    return _set_subscriber_state(site, request, db, "queued")


@router.post("/sites/{site}/work-requests/{request}/cancel")
def cancel_request(site: UUID, request: UUID, db: SessionDep):
    return _set_subscriber_state(site, request, db, "cancelled")


@router.get("/processing/health")
def processing_health():
    from app.storage.indexing_health import worker_health

    return worker_health()


@router.post("/processing/claim")
def claim_work(body: ClaimRequest, db: SessionDep):
    note_contact(body.worker_id)
    if media_volume()["paused"]:
        return {
            "work": None,
            "paused_reason": "Evidence volume is below its free-space reserve",
        }
    row = lease_one(db, worker_id=body.worker_id, lease_seconds=body.lease_seconds)
    if row is None:
        return {"work": None}
    settings = row["settings"]
    try:
        root, path = safe_candidate(
            settings.get("root", ""),
            row["external_key"],
            os.getenv("ARCHIVE_ROOT", "/archive"),
        )
        check_channel_path(root, path, row["channel"], settings)
        signature = path.stat()
        if (
            signature.st_size != row["file_bytes"]
            or signature.st_mtime_ns != row["modified_ns"]
            or row["source_fingerprint"] != row["content_fingerprint"]
        ):
            raise DiscoveryError("File signature changed after the work plan")
    except (DiscoveryError, KeyError, OSError, ValueError):
        db.execute(
            text(
                """UPDATE archive_feature_work
                SET state='blocked',expires=NULL,lease_owner=NULL
                WHERE id=:work AND attempt=:attempt"""
            ),
            {"work": row["work_id"], "attempt": row["attempt"]},
        )
        db.execute(
            text(
                """UPDATE archive_attempts SET finished_at=clock_timestamp(),
                    outcome='failed',error_text='Source changed after work planning'
                WHERE work_id=:work AND number=:attempt"""
            ),
            {"work": row["work_id"], "attempt": row["attempt"]},
        )
        db.execute(
            text(
                """UPDATE archive_feature_work dependent
                SET state='blocked'
                FROM archive_work_dependencies dependency
                WHERE dependency.site_id=dependent.site_id
                  AND dependency.work_id=dependent.id
                  AND dependency.prerequisite_work_id=:work
                  AND dependent.state='pending'"""
            ),
            {"work": row["work_id"]},
        )
        db.commit()
        return {
            "work": None,
            "blocked_work": {
                "work_id": row["work_id"],
                "reason": (
                    "Source changed after work planning; rediscover and re-register it"
                ),
            },
        }
    db.commit()
    result = dict(row)
    result.pop("settings")
    result["source_settings"] = {
        key: settings[key] for key in ("root", "channel_paths") if key in settings
    }
    return {"work": result}


def _owned_lease(db, work, body):
    row = (
        db.execute(
            text(
                """SELECT site_id,attempt,expires,lease_owner FROM archive_feature_work
            WHERE id=:work AND state='leased' FOR UPDATE"""
            ),
            {"work": work},
        )
        .mappings()
        .one_or_none()
    )
    if (
        row is None
        or row["attempt"] != body.attempt
        or row["lease_owner"] != body.worker_id
        or row["expires"] <= datetime.now(UTC)
    ):
        raise HTTPException(409, "Lease expired or belongs to another attempt")
    return row


@router.post("/processing/{work}/renew")
def renew_work(work: UUID, body: AttemptRequest, db: SessionDep):
    row = _owned_lease(db, work, body)
    note_contact(body.worker_id)
    if not db.scalar(
        text(
            """SELECT EXISTS(SELECT 1 FROM archive_request_work
            WHERE site_id=:site AND work_id=:work AND active)"""
        ),
        {"site": row["site_id"], "work": work},
    ):
        raise HTTPException(409, "No active request still needs this work")
    updated = db.execute(
        text(
            """UPDATE archive_feature_work
            SET expires=clock_timestamp()+interval '5 minutes'
            WHERE site_id=:site AND id=:work AND state='leased'
              AND attempt=:attempt RETURNING expires"""
        ),
        {"site": row["site_id"], "work": work, "attempt": body.attempt},
    ).scalar_one()
    db.commit()
    return {"work_id": work, "attempt": body.attempt, "expires_at": updated}


@router.post("/processing/{work}/complete")
def complete_work(work: UUID, body: CompleteRequest, db: SessionDep):
    row = _owned_lease(db, work, body)
    try:
        archive.complete(
            db.connection(),
            row["site_id"],
            work,
            body.attempt,
            lambda _: body.output_count,
        )
    except ValueError as error:
        db.rollback()
        raise HTTPException(409, str(error)) from error
    db.execute(
        text(
            """UPDATE archive_attempts
            SET finished_at=clock_timestamp(),outcome='completed'
            WHERE work_id=:work AND number=:attempt"""
        ),
        {"work": work, "attempt": body.attempt},
    )
    db.execute(
        text("UPDATE archive_feature_work SET lease_owner=NULL WHERE id=:work"),
        {"work": work},
    )
    db.commit()
    return {"work_id": work, "attempt": body.attempt, "state": "complete"}


@router.post("/processing/{work}/fail")
def fail_work(work: UUID, body: FailRequest, db: SessionDep):
    row = _owned_lease(db, work, body)
    db.execute(
        text(
            """UPDATE archive_feature_work
            SET state='failed',expires=NULL,lease_owner=NULL
            WHERE site_id=:site AND id=:work AND attempt=:attempt"""
        ),
        {"site": row["site_id"], "work": work, "attempt": body.attempt},
    )
    db.execute(
        text(
            """UPDATE archive_attempts SET finished_at=clock_timestamp(),
                outcome='failed',error_text=:reason
            WHERE work_id=:work AND number=:attempt"""
        ),
        {"work": work, "attempt": body.attempt, "reason": body.reason},
    )
    if body.attempt >= 3:
        db.execute(
            text(
                """UPDATE archive_feature_work dependent
                SET state='blocked'
                FROM archive_work_dependencies dependency
                WHERE dependency.site_id=dependent.site_id
                  AND dependency.work_id=dependent.id
                  AND dependency.prerequisite_work_id=:work
                  AND dependent.state='pending'"""
            ),
            {"work": work},
        )
    db.commit()
    return {"work_id": work, "attempt": body.attempt, "state": "failed"}
