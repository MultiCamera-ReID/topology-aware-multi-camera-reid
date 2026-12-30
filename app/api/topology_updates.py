"""Opt-in rolling camera-map suggestions from the current searchable index."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text

from app.api.on_demand import PlanRequest, _inspect, _scope
from app.api.registry import require_site
from app.api.runs import SessionDep
from app.api.search_plans import _features
from app.api.topology_config import current
from app.api.topology_generation import _public, insert_generation, prepare_generation
from app.storage.database import get_session_factory
from app.topology.archive_suggestions import connection_key

LOG = logging.getLogger(__name__)
router = APIRouter(prefix="/v2/sites/{site}/topology/updates", tags=["Map updates"])


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    camera_ids: list[UUID] = Field(default_factory=list, max_length=24)
    lookback_hours: int = Field(default=6, ge=1, le=12)
    clocks_verified: bool = False

    @model_validator(mode="after")
    def validate_cameras(self):
        if len(set(self.camera_ids)) != len(self.camera_ids):
            raise ValueError("Camera IDs must be unique.")
        if self.enabled and (len(self.camera_ids) < 2 or not self.clocks_verified):
            raise ValueError(
                "Select at least two cameras and confirm clock synchronization."
            )
        return self


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_camera_id: UUID
    target_camera_id: UUID
    relationship: Literal["transition", "overlap"]
    rejected: bool | None = None
    protected: bool | None = None

    @model_validator(mode="after")
    def validate_action(self):
        if (self.rejected is None) == (self.protected is None):
            raise ValueError("Choose one review action.")
        return self


LATEST_INDEXED = text("""
    SELECT s.ends_at
    FROM archive_segments s
    JOIN archive_recording_revisions r ON r.site_id=s.site_id AND r.id=s.revision_id
    JOIN archive_revision_status rs ON rs.site_id=r.site_id AND rs.revision_id=r.id
        AND rs.available AND rs.current_revision
    JOIN archive_channel_bindings b ON b.site_id=r.site_id AND b.id=r.binding_id
    JOIN archive_feature_work t ON t.site_id=s.site_id AND t.segment_id=s.id
        AND t.stage='tracking' AND t.fingerprint=:tracking AND t.state='complete'
    JOIN archive_feature_work a ON a.site_id=s.site_id AND a.segment_id=s.id
        AND a.stage='appearance' AND a.fingerprint=:appearance AND a.state='complete'
        AND ARRAY(SELECT prerequisite_work_id FROM archive_work_dependencies
                  WHERE site_id=a.site_id AND work_id=a.id)=ARRAY[t.id]
    JOIN archive_feature_work q ON q.site_id=s.site_id AND q.segment_id=s.id
        AND q.stage='semantic' AND q.fingerprint=:semantic AND q.state='complete'
        AND ARRAY(SELECT prerequisite_work_id FROM archive_work_dependencies
                  WHERE site_id=q.site_id AND work_id=q.id)=ARRAY[t.id]
    WHERE s.site_id=:site AND b.camera_id=ANY(:cameras) AND s.version='utc5-v1'
    ORDER BY s.ends_at DESC LIMIT 1
""")


def _latest_run(db, site, revision):
    return (
        db.execute(
            text("""
        SELECT * FROM archive_map_runs
        WHERE site_id=:site AND automatic_revision=:revision
          AND expires_at>clock_timestamp()
        ORDER BY created_at DESC LIMIT 1
    """),
            {"site": site, "revision": revision},
        )
        .mappings()
        .one_or_none()
    )


def _verify_cameras(db, site, ids):
    count = db.scalar(
        text(
            "SELECT count(*) FROM archive_cameras WHERE site_id=:site AND id=ANY(:ids)"
        ),
        {"site": site, "ids": ids},
    )
    if count != len(ids):
        raise HTTPException(422, "Choose distinct cameras registered to this site.")


@router.get("")
def get_updates(site: UUID, db: SessionDep):
    require_site(db, site)
    row = (
        db.execute(
            text("SELECT * FROM archive_map_updates WHERE site_id=:site"),
            {"site": site},
        )
        .mappings()
        .one_or_none()
    )
    published = current(db, site)
    base = {
        "published_revision": published["revision"] if published else 0,
        "published_keys": [connection_key(edge) for edge in published["edges"]]
        if published
        else [],
    }
    if row is None:
        return {
            **base, **Settings(enabled=False).model_dump(), "rejected": [],
            "protected": [], "last_checked_at": None, "run": None,
        }
    run = _latest_run(db, site, row["revision"]) if row["enabled"] else None
    if not row["enabled"]:
        run = db.execute(
            text("""SELECT * FROM archive_map_runs
                    WHERE site_id=:site AND automatic_revision IS NOT NULL
                      AND state='completed' AND expires_at>clock_timestamp()
                      AND ARRAY(SELECT jsonb_array_elements_text(review->'camera_ids')::uuid
                                ORDER BY 1)=CAST(:camera_ids AS uuid[])
                    ORDER BY created_at DESC LIMIT 1"""),
            {"site": site, "camera_ids": sorted(row["camera_ids"])},
        ).mappings().one_or_none()
    return {
        **base,
        **{
            key: row[key]
            for key in (
                "enabled",
                "camera_ids",
                "lookback_hours",
                "clocks_verified",
                "rejected",
                "protected",
                "status",
                "last_checked_at",
            )
        },
        "run": _public(run) if run else None,
    }


@router.put("")
def save_updates(site: UUID, body: Settings, db: SessionDep):
    require_site(db, site, lock=True)
    _verify_cameras(db, site, body.camera_ids)
    changed = db.scalar(
        text("""
        INSERT INTO archive_map_updates(
            site_id,enabled,camera_ids,lookback_hours,clocks_verified
        )
        VALUES (:site,:enabled,:camera_ids,:lookback_hours,:clocks_verified)
        ON CONFLICT (site_id) DO UPDATE
          SET enabled=EXCLUDED.enabled,camera_ids=EXCLUDED.camera_ids,
              lookback_hours=EXCLUDED.lookback_hours,clocks_verified=EXCLUDED.clocks_verified,
              revision=archive_map_updates.revision+1,status=NULL,
              next_check_at=clock_timestamp()
        WHERE (archive_map_updates.enabled,archive_map_updates.camera_ids,
               archive_map_updates.lookback_hours,archive_map_updates.clocks_verified)
           IS DISTINCT FROM (EXCLUDED.enabled,EXCLUDED.camera_ids,
                             EXCLUDED.lookback_hours,EXCLUDED.clocks_verified)
        RETURNING revision
    """),
        {"site": site, **body.model_dump(), "camera_ids": sorted(body.camera_ids)},
    )
    if changed is not None:
        cancelled = db.scalars(
            text("""
            UPDATE archive_map_runs SET state='cancelled',updated_at=clock_timestamp()
            WHERE site_id=:site AND automatic_revision IS NOT NULL
              AND state IN ('queued','running','paused')
            RETURNING id
        """),
            {"site": site},
        ).all()
        if cancelled:
            db.execute(
                text("DELETE FROM archive_map_pair_results WHERE run_id=ANY(:ids)"),
                {"ids": cancelled},
            )
        db.execute(
            text("""
            DELETE FROM archive_map_update_pairs WHERE site_id=:site
              AND (NOT :enabled OR NOT left_camera=ANY(:cameras)
                   OR NOT right_camera=ANY(:cameras))
        """),
            {"site": site, "enabled": body.enabled, "cameras": body.camera_ids},
        )
    db.commit()
    return get_updates(site, db)


@router.put("/decision")
def save_decision(site: UUID, body: Decision, db: SessionDep):
    require_site(db, site, lock=True)
    _verify_cameras(db, site, [body.source_camera_id, body.target_camera_id])
    key = connection_key(body.model_dump())
    field = "rejected" if body.rejected is not None else "protected"
    value = body.rejected if body.rejected is not None else body.protected
    db.execute(
        text(f"""
        INSERT INTO archive_map_updates(site_id,{field})
        VALUES (:site,CASE WHEN :value THEN ARRAY[CAST(:key AS text)]
                           ELSE ARRAY[]::text[] END)
        ON CONFLICT (site_id) DO UPDATE SET {field}=CASE
            WHEN :value AND NOT :key=ANY(archive_map_updates.{field})
                THEN array_append(archive_map_updates.{field},:key)
            WHEN NOT :value THEN array_remove(archive_map_updates.{field},:key)
            ELSE archive_map_updates.{field} END
    """),
        {"site": site, "key": key, "value": value},
    )
    db.commit()
    return get_updates(site, db)


def _status(db, site, message=None, *, delay=20):
    db.execute(
        text("""
        UPDATE archive_map_updates SET status=:status,
            last_checked_at=clock_timestamp(),
            next_check_at=clock_timestamp()+:delay*interval '1 second'
        WHERE site_id=:site
    """),
        {"site": site, "status": message, "delay": delay},
    )


def refresh_site(db, site):
    timezone = db.scalar(
        text("SELECT timezone FROM archive_sites WHERE id=:site FOR UPDATE"),
        {"site": site},
    )
    settings = (
        db.execute(
            text("""
        SELECT * FROM archive_map_updates WHERE site_id=:site AND enabled
          AND next_check_at<=clock_timestamp()
    """),
            {"site": site},
        )
        .mappings()
        .one_or_none()
    )
    if settings is None:
        return
    if db.scalar(
        text("""
        SELECT EXISTS(SELECT 1 FROM archive_map_runs
          WHERE site_id=:site AND state IN ('queued','running','paused')
            AND expires_at>clock_timestamp())
    """),
        {"site": site},
    ):
        _status(db, site, delay=5)
        return

    features = _features()
    cameras = settings["camera_ids"]
    previous = _latest_run(db, site, settings["revision"])
    end = db.scalar(LATEST_INDEXED, {"site": site, "cameras": cameras, **features})
    if end is None:
        if previous is None:
            _status(
                db, site, "Waiting for searchable footage from the selected cameras."
            )
            return
        end = datetime.fromisoformat(previous["scope"]["ends_at"])
    plan = PlanRequest(
        camera_ids=cameras,
        starts_at=end - timedelta(hours=settings["lookback_hours"]),
        ends_at=end,
        features=features,
    )
    try:
        data = _inspect(db, site, _scope(plan), indexed=True)
    except HTTPException as error:
        _status(db, site, str(error.detail), delay=60)
        return
    if data["source_conflicts"]:
        _status(
            db, site, "Resolve overlapping source recordings to refresh suggestions."
        )
        return

    scope = {**plan.model_dump(mode="json"), "indexed_work": data["indexed_work"]}
    if previous and previous["scope"] == scope:
        if previous["state"] in {"completed", "cancelled"}:
            _status(db, site)
            return
        if datetime.now(UTC) - previous["updated_at"] < timedelta(minutes=2):
            _status(db, site, previous["error"] or "Waiting to retry map updates.")
            return

    scope, sample, keys, review, pairs = prepare_generation(
        db,
        site,
        plan,
        timezone,
        settings["clocks_verified"],
        data,
    )
    free = review["free_bytes"]
    if free is not None and free < (
        review["reserve_bytes"] + review["temporary_bytes"] + review["retained_bytes"]
    ):
        _status(
            db, site, "Map updates are waiting for free space on the evidence volume."
        )
        return
    # An empty result withdraws earlier suggestions after index expiry or replacement.
    insert_generation(
        db, site, scope, sample, keys, review, pairs, settings["revision"]
    )
    _status(db, site)


def updates_loop(stop):
    while not stop.wait(3):
        try:
            factory = get_session_factory()
            with factory() as db:
                sites = db.scalars(
                    text("""
                    SELECT site_id FROM archive_map_updates
                    WHERE enabled AND next_check_at<=clock_timestamp()
                    ORDER BY next_check_at LIMIT 16
                """)
                ).all()
            for site in sites:
                if stop.is_set():
                    return
                with factory() as db, db.begin():
                    try:
                        with db.begin_nested():
                            refresh_site(db, site)
                    except Exception:
                        LOG.exception("Could not refresh camera map for site %s", site)
                        _status(
                            db,
                            site,
                            "Camera-map refresh failed. The system will retry.",
                            delay=60,
                        )
        except Exception:
            LOG.exception("Automatic camera-map update scheduler failed")
