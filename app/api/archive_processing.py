"""Publish validated on-demand tracking and semantic worker outputs."""

import json
import math
from pathlib import PurePosixPath
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints
from sqlalchemy import text

from app.api.on_demand import _owned_lease, require_archive_identity
from app.api.runs import SessionDep
from app.reid.semantic import MODEL as SEMANTIC_MODEL
from app.storage import archive

router = APIRouter(prefix="/v2/processing", tags=["Archive feature workers"])
Worker = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
LocalKey = Annotated[str, StringConstraints(min_length=1, max_length=300)]
Locator = Annotated[str, StringConstraints(min_length=1, max_length=500)]


class Attempt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    worker_id: Worker
    attempt: int = Field(ge=1)


class TrackOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    local_key: LocalKey
    start_us: int = Field(ge=0)
    end_us: int = Field(ge=0)


class ObservationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    local_key: LocalKey
    frame: int = Field(ge=0)
    offset_us: int = Field(ge=0)
    evidence: dict
    crop_locator: Locator | None = None
    crop_bytes: int | None = Field(default=None, gt=0)


class TrackingOutput(Attempt):
    tracks: list[TrackOutput] = Field(max_length=50_000)
    observations: list[ObservationOutput] = Field(max_length=250_000)


class SemanticOutput(Attempt):
    items: list[tuple[UUID, list[FiniteFloat]]] = Field(max_length=100_000)


class AppearanceOutput(Attempt):
    model_id: str | None = None
    preprocessing: str | None = None
    items: list[tuple[UUID, list[FiniteFloat]]] = Field(max_length=100_000)


def _stage(db, work, expected):
    row = (
        db.execute(
            text(
                "SELECT stage,segment_id,fingerprint FROM archive_feature_work "
                "WHERE id=:work"
            ),
            {"work": work},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Unknown processing work")
    if row["stage"] != expected:
        raise HTTPException(409, f"This work is not a {expected} stage")
    return row


@router.post("/{work}/tracking")
def save_tracking(work: UUID, body: TrackingOutput, db: SessionDep):
    lease = _owned_lease(db, work, body)
    _stage(db, work, "tracking")
    track_keys = [item.local_key for item in body.tracks]
    if len(track_keys) != len(set(track_keys)):
        raise HTTPException(422, "Track keys must be unique in one segment")
    allowed = set(track_keys)
    if any(item.local_key not in allowed for item in body.observations):
        raise HTTPException(422, "Every observation must refer to a submitted track")
    for track in body.tracks:
        if track.end_us < track.start_us:
            raise HTTPException(422, "Track end must not precede its start")
    for observation in body.observations:
        if observation.crop_locator:
            path = PurePosixPath(observation.crop_locator)
            if (
                path.is_absolute()
                or ".." in path.parts
                or len(path.parts) < 3
                or path.parts[0] != "v2_media"
                or path.parts[1] != str(lease["site_id"])
            ):
                raise HTTPException(422, "Crop locator must remain in V2 media storage")

    def publish(conn):
        identifiers = {}
        for item in body.tracks:
            track_id = conn.scalar(
                text(
                    """INSERT INTO archive_tracks(
                    site_id,work_id,local_key,start_us,end_us)
                    VALUES (:site,:work,:key,:start,:end) RETURNING id"""
                ),
                {
                    "site": lease["site_id"],
                    "work": work,
                    "key": item.local_key,
                    "start": item.start_us,
                    "end": item.end_us,
                },
            )
            identifiers[item.local_key] = track_id
        for item in body.observations:
            observation_id = conn.scalar(
                text("""INSERT INTO archive_observations(
                    site_id,track_id,frame,offset_us,evidence)
                VALUES (:site,:track,:frame,:offset,CAST(:evidence AS jsonb))
                RETURNING id"""),
                {
                    "site": lease["site_id"],
                    "track": identifiers[item.local_key],
                    "frame": item.frame,
                    "offset": item.offset_us,
                    "evidence": json.dumps(item.evidence, allow_nan=False),
                },
            )
            if item.crop_locator:
                conn.execute(
                    text("""INSERT INTO archive_media(
                        site_id,observation_id,locator,file_bytes)
                    VALUES (:site,:observation,:locator,:bytes)"""),
                    {
                        "site": lease["site_id"],
                        "observation": observation_id,
                        "locator": item.crop_locator,
                        "bytes": item.crop_bytes,
                    },
                )
        return len(body.tracks)

    try:
        archive.complete(db.connection(), lease["site_id"], work, body.attempt, publish)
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
    return {
        "work_id": work,
        "state": "complete",
        "track_count": len(body.tracks),
        "observation_count": len(body.observations),
    }


@router.get("/{work}/semantic-inputs")
def semantic_inputs(work: UUID, db: SessionDep, worker_id: Worker, attempt: int = 1):
    lease = _owned_lease(db, work, Attempt(worker_id=worker_id, attempt=attempt))
    stage = _stage(db, work, "semantic")
    rows = (
        db.execute(
            text(
                """SELECT m.id AS media_id,m.locator
                FROM archive_media m
                JOIN archive_observations o
                  ON o.site_id=m.site_id AND o.id=m.observation_id
                JOIN archive_tracks t ON t.site_id=o.site_id AND t.id=o.track_id
                JOIN archive_feature_work tracking
                  ON tracking.site_id=t.site_id AND tracking.id=t.work_id
                JOIN archive_work_dependencies dependency
                  ON dependency.site_id=tracking.site_id
                 AND dependency.prerequisite_work_id=tracking.id
                WHERE tracking.site_id=:site AND tracking.segment_id=:segment
                  AND tracking.stage='tracking' AND tracking.state='complete'
                  AND dependency.work_id=:work
                ORDER BY m.id"""
            ),
            {"site": lease["site_id"], "segment": stage["segment_id"], "work": work},
        )
        .mappings()
        .all()
    )
    return {"model": SEMANTIC_MODEL, "items": [dict(row) for row in rows]}


@router.get("/{work}/appearance-inputs")
def appearance_inputs(work: UUID, db: SessionDep, worker_id: Worker, attempt: int = 1):
    lease = _owned_lease(db, work, Attempt(worker_id=worker_id, attempt=attempt))
    stage = _stage(db, work, "appearance")
    rows = (
        db.execute(
            text(
                """SELECT t.id AS track_id,m.locator
                FROM archive_work_dependencies dependency
                JOIN archive_feature_work tracking
                  ON tracking.site_id=dependency.site_id
                 AND tracking.id=dependency.prerequisite_work_id
                JOIN archive_tracks t ON t.site_id=tracking.site_id
                  AND t.work_id=tracking.id
                JOIN archive_observations o ON o.site_id=t.site_id
                  AND o.track_id=t.id
                JOIN archive_media m ON m.site_id=o.site_id
                  AND m.observation_id=o.id
                WHERE dependency.site_id=:site AND dependency.work_id=:work
                  AND tracking.segment_id=:segment AND tracking.stage='tracking'
                  AND tracking.state='complete'
                ORDER BY t.id,m.id"""
            ),
            {"site": lease["site_id"], "work": work, "segment": stage["segment_id"]},
        )
        .mappings()
        .all()
    )
    model, preprocessing = require_archive_identity(stage["fingerprint"])
    return {
        "model": model,
        "preprocessing": preprocessing,
        "items": [dict(row) for row in rows],
    }


@router.post("/{work}/appearance")
def save_appearance(work: UUID, body: AppearanceOutput, db: SessionDep):
    lease = _owned_lease(db, work, body)
    stage = _stage(db, work, "appearance")
    model_id, preprocessing = require_archive_identity(stage["fingerprint"])
    # Older frozen workers omitted both fields. Tuned work always requires both.
    reported = body.model_id, body.preprocessing
    if (
        stage["fingerprint"].startswith("stage2:") or reported != (None, None)
    ) and reported != (model_id, preprocessing):
        raise HTTPException(409, "Appearance encoder does not match leased work")
    track_ids = [item[0] for item in body.items]
    if len(track_ids) != len(set(track_ids)):
        raise HTTPException(422, "Appearance track IDs must be unique")
    for _, vector in body.items:
        if len(vector) != 1280 or not math.isclose(
            math.sqrt(sum(v * v for v in vector)), 1, abs_tol=1e-4
        ):
            raise HTTPException(422, "Appearance embedding must be a unit 1280-vector")

    def publish(conn):
        model = conn.scalar(
            text("""INSERT INTO archive_model_versions(
                site_id,fingerprint,dimensions,preprocessing,metric)
            VALUES (:site,:fingerprint,1280,:preprocessing,'cosine')
            ON CONFLICT(site_id,fingerprint,dimensions,preprocessing,metric)
            DO UPDATE SET metric=excluded.metric RETURNING id"""),
            {
                "site": lease["site_id"],
                "fingerprint": model_id,
                "preprocessing": preprocessing,
            },
        )
        for track_id, vector in body.items:
            owns_track = conn.scalar(
                text("""SELECT EXISTS(
                    SELECT 1 FROM archive_work_dependencies dependency
                    JOIN archive_tracks track
                      ON track.site_id=dependency.site_id
                     AND track.work_id=dependency.prerequisite_work_id
                    JOIN archive_feature_work tracking
                      ON tracking.site_id=track.site_id AND tracking.id=track.work_id
                    WHERE dependency.site_id=:site AND dependency.work_id=:work
                      AND dependency.prerequisite_work_id=tracking.id
                      AND tracking.segment_id=:segment AND tracking.stage='tracking'
                      AND tracking.state='complete' AND track.id=:track)"""),
                {
                    "site": lease["site_id"],
                    "work": work,
                    "track": track_id,
                    "segment": stage["segment_id"],
                },
            )
            if not owns_track:
                raise ValueError(
                    "Appearance vector references a track outside this dependency"
                )
            conn.execute(
                text("""INSERT INTO archive_appearance_vectors(
                    site_id,owner_id,model_id,embedding)
                VALUES (:site,:track,:model,CAST(:vector AS vector))"""),
                {
                    "site": lease["site_id"],
                    "track": track_id,
                    "model": model,
                    "vector": str(vector),
                },
            )
        return len(body.items)

    try:
        archive.complete(db.connection(), lease["site_id"], work, body.attempt, publish)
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
    return {"work_id": work, "state": "complete", "vector_count": len(body.items)}


@router.post("/{work}/semantic")
def save_semantic(work: UUID, body: SemanticOutput, db: SessionDep):
    lease = _owned_lease(db, work, body)
    stage = _stage(db, work, "semantic")
    if len({item[0] for item in body.items}) != len(body.items):
        raise HTTPException(422, "Semantic media IDs must be unique")
    for _, vector in body.items:
        if len(vector) != 512 or not math.isclose(
            math.sqrt(sum(v * v for v in vector)), 1, abs_tol=1e-4
        ):
            raise HTTPException(422, "Semantic embedding must be a unit 512-vector")

    def publish(conn):
        model = conn.scalar(
            text("""INSERT INTO archive_model_versions(
                site_id,fingerprint,dimensions,preprocessing,metric)
            VALUES (:site,:fingerprint,512,'clip-vit-b16-rgb-pad224-v1','cosine')
            ON CONFLICT(site_id,fingerprint,dimensions,preprocessing,metric)
            DO UPDATE SET metric=excluded.metric RETURNING id"""),
            {"site": lease["site_id"], "fingerprint": SEMANTIC_MODEL},
        )
        for media_id, vector in body.items:
            owns_media = conn.scalar(
                text("""SELECT EXISTS(
                    SELECT 1 FROM archive_media m
                    JOIN archive_observations o ON o.id=m.observation_id
                    JOIN archive_tracks t ON t.id=o.track_id
                    JOIN archive_feature_work w ON w.id=t.work_id
                    WHERE m.site_id=:site AND m.id=:media
                      AND w.segment_id=:segment)"""),
                {
                    "site": lease["site_id"],
                    "media": media_id,
                    "segment": stage["segment_id"],
                },
            )
            if not owns_media:
                raise ValueError(
                    "Semantic vector references media outside this segment"
                )
            conn.execute(
                text("""INSERT INTO archive_semantic_vectors(
                    site_id,owner_id,model_id,embedding)
                VALUES (:site,:media,:model,CAST(:vector AS vector))"""),
                {
                    "site": lease["site_id"],
                    "media": media_id,
                    "model": model,
                    "vector": str(vector),
                },
            )
        return len(body.items)

    try:
        archive.complete(db.connection(), lease["site_id"], work, body.attempt, publish)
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
    return {"work_id": work, "state": "complete", "vector_count": len(body.items)}
