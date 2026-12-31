"""One-time map suggestions from already indexed archive footage."""

import json
import logging
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from itertools import combinations
from typing import Literal
from uuid import UUID

import numpy as np
from fastapi import APIRouter, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text

from app.api.on_demand import (
    PlanRequest,
    _inspect,
    _scope,
    inspect_index_snapshot,
    require_archive_identity,
)
from app.api.registry import require_site
from app.api.runs import SessionDep
from app.api.search_plans import LocalWindow, _features, absolute_window
from app.core.archive_media import media_path
from app.storage.database import get_session_factory
from app.storage.indexing_health import media_volume
from app.topology.archive_suggestions import (
    Sample,
    camera_pair,
    changes_since,
    summarize,
)
from app.topology.evidence import RULES

router = APIRouter(
    prefix="/v2/sites/{site}/topology/generation", tags=["Map suggestions"]
)
LOG = logging.getLogger(__name__)
TRACK_LIMIT = 192


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    camera_ids: list[UUID] = Field(min_length=2, max_length=24)
    window: LocalWindow
    clocks_verified: bool = False


SAMPLE_IDS = text("""
    WITH available AS (
      SELECT t.id,b.camera_id,w.id AS tracking,w.attempt AS track_attempt,
        a.id AS appearance,a.attempt AS appearance_attempt,
        r.id AS revision_id,r.starts_at AS recording_start,r.ends_at AS recording_end,
        s.starts_at+t.start_us*interval '1 microsecond' AS observed_at,
        count(*) OVER(PARTITION BY b.camera_id) AS total,
        ntile(:limit) OVER (
          PARTITION BY b.camera_id ORDER BY s.starts_at,t.start_us,t.id
        ) AS bucket
      FROM archive_tracks t
      JOIN archive_feature_work w ON w.site_id=t.site_id AND w.id=t.work_id
      JOIN archive_feature_work a ON a.site_id=w.site_id AND a.segment_id=w.segment_id
        AND a.stage='appearance' AND a.id=ANY(:jobs)
      JOIN archive_segments s ON s.site_id=w.site_id AND s.id=w.segment_id
      JOIN archive_recording_revisions r ON r.site_id=s.site_id AND r.id=s.revision_id
      JOIN archive_channel_bindings b ON b.site_id=r.site_id AND b.id=r.binding_id
      JOIN archive_appearance_vectors v ON v.site_id=t.site_id AND v.owner_id=t.id
      JOIN archive_model_versions m ON m.site_id=v.site_id AND m.id=v.model_id
      WHERE t.site_id=:site AND w.id=ANY(:jobs) AND w.stage='tracking'
        AND m.fingerprint=:model AND m.preprocessing=:preprocessing
        AND m.dimensions=1280 AND m.metric='cosine'
        AND s.starts_at+t.start_us*interval '1 microsecond'>=:start
        AND s.starts_at+t.end_us*interval '1 microsecond'<:end
    )
    SELECT DISTINCT ON (camera_id,bucket)
        id,camera_id,total,tracking,track_attempt,appearance,appearance_attempt,
        revision_id,recording_start,recording_end,observed_at
    FROM available ORDER BY camera_id,bucket,id
""")

LOAD_SAMPLE = text("""
    SELECT t.id,b.camera_id,r.clock_revision,r.id AS revision_id,
           r.starts_at AS recording_start,r.ends_at AS recording_end,
           v.embedding::text AS vector,obs.times,example.media_id,example.observed_at
    FROM archive_tracks t
    JOIN archive_feature_work w ON w.site_id=t.site_id AND w.id=t.work_id
    JOIN archive_segments s ON s.site_id=w.site_id AND s.id=w.segment_id
    JOIN archive_recording_revisions r ON r.site_id=s.site_id AND r.id=s.revision_id
    JOIN archive_revision_status rs ON rs.site_id=r.site_id AND rs.revision_id=r.id
        AND rs.available AND rs.current_revision
    JOIN archive_channel_bindings b ON b.site_id=r.site_id AND b.id=r.binding_id
    JOIN archive_appearance_vectors v ON v.site_id=t.site_id AND v.owner_id=t.id
    JOIN archive_model_versions m ON m.site_id=v.site_id AND m.id=v.model_id
    JOIN archive_map_runs run ON run.site_id=t.site_id AND run.id=:run
    CROSS JOIN LATERAL (
        SELECT array_agg(extract(epoch FROM s.starts_at)+o.offset_us/1000000.0
                         ORDER BY o.offset_us) AS times
        FROM archive_observations o
        WHERE o.site_id=t.site_id AND o.track_id=t.id
          AND (o.evidence->>'confidence')::real>=:confidence
    ) obs
    LEFT JOIN LATERAL (
        SELECT image.id AS media_id,
               s.starts_at+o.offset_us*interval '1 microsecond' AS observed_at
        FROM archive_observations o
        JOIN archive_media image ON image.site_id=o.site_id
            AND image.observation_id=o.id
        WHERE o.site_id=t.site_id AND o.track_id=t.id
        ORDER BY coalesce((o.evidence->>'quality')::real,0) DESC,o.offset_us,image.id
        LIMIT 1
    ) example ON true
    WHERE t.site_id=:site AND t.id=ANY(:tracks)
      AND w.state='complete'
      AND (run.scope->'indexed_work'->>w.id::text)::integer=w.attempt
      AND m.fingerprint=:model AND m.preprocessing=:preprocessing
      AND m.dimensions=1280 AND m.metric='cosine'
""")


def _public(row):
    return {
        key: row[key]
        for key in (
            "id",
            "state",
            "review",
            "result",
            "pairs_done",
            "pairs_total",
            "error",
            "expires_at",
            "automatic_revision",
        )
    }


@router.post("/preview")
def preview_generation(site: UUID, body: Selection, db: SessionDep):
    timezone = db.scalar(
        text("SELECT timezone FROM archive_sites WHERE id=:site"), {"site": site}
    )
    if not timezone:
        raise HTTPException(404, "Unknown site")
    start, end = absolute_window(body.window, timezone)
    try:
        plan = PlanRequest(
            camera_ids=body.camera_ids,
            starts_at=start,
            ends_at=end,
            features=_features(),
        )
    except ValidationError as error:
        raise HTTPException(422, error.errors()[0]["msg"]) from error
    scope, sample, keys, review, pairs = prepare_generation(
        db, site, plan, timezone, body.clocks_verified
    )
    if review["reason"]:
        return {"id": None, "state": "review", "review": review}
    row = insert_generation(db, site, scope, sample, keys, review, pairs)
    db.commit()
    return _public(row)


def prepare_generation(db, site, plan, timezone, clocks_verified, data=None):
    if data is None:
        data = _inspect(db, site, _scope(plan), indexed=True)
    start, end = plan.starts_at, plan.ends_at
    model, preprocessing = require_archive_identity(plan.features["appearance"])
    sample: dict[str, list[str]] = {str(camera): [] for camera in plan.camera_ids}
    counts = dict.fromkeys(sample, 0)
    previews = {}
    versions = {camera: [] for camera in sample}
    indexed = data["indexed_work"]
    if indexed and not data["source_conflicts"]:
        for row in db.execute(
            SAMPLE_IDS,
            {
                "site": site,
                "jobs": [UUID(key) for key in indexed],
                "start": start,
                "end": end,
                "model": model,
                "preprocessing": preprocessing,
                "limit": TRACK_LIMIT,
            },
        ).mappings():
            camera = str(row["camera_id"])
            sample[camera].append(str(row["id"]))
            counts[camera] = row["total"]
            previews.setdefault(
                camera,
                {
                    key: row[key]
                    for key in (
                        "revision_id",
                        "recording_start",
                        "recording_end",
                        "observed_at",
                    )
                },
            )
            versions[camera].append(
                (
                    str(row["id"]),
                    str(row["tracking"]),
                    row["track_attempt"],
                    str(row["appearance"]),
                    row["appearance_attempt"],
                )
            )
    pairs = list(
        combinations(sorted(key for key, values in sample.items() if values), 2)
    )
    comparisons = sum(len(sample[left]) * len(sample[right]) for left, right in pairs)
    temporary = 2 * 1024**2 + 2048 * sum(
        min(len(sample[left]), len(sample[right])) for left, right in pairs
    )
    retained = 16 * 1024 + len(pairs) * 24 * 1024
    volume = media_volume()
    free = volume["free_bytes"]
    reason = (
        "Resolve overlapping source recordings before generating a map."
        if data["source_conflicts"]
        else "At least two cameras need eligible indexed tracks in this range."
        if not pairs
        else "The evidence volume is below the free-space reserve for this run."
        if free is not None and free < volume["reserve_bytes"] + temporary + retained
        else None
    )
    review = jsonable_encoder(
        {
            "coverage": data["coverage"],
            "camera_ids": plan.camera_ids,
            "timezone": timezone,
            "starts_at": start,
            "ends_at": end,
            "track_counts": counts,
            "sample_counts": {key: len(values) for key, values in sample.items()},
            "previews": previews,
            "comparisons": comparisons,
            "temporary_bytes": temporary,
            "retained_bytes": retained,
            "free_bytes": free,
            "reserve_bytes": volume["reserve_bytes"],
            "estimated_seconds": round(1 + 0.25 * len(pairs) + comparisons / 75000, 1),
            "clocks_verified": clocks_verified,
            "reason": reason,
        }
    )
    scope = {**plan.model_dump(mode="json"), "indexed_work": indexed}
    keys = {
        camera: sha256(
            json.dumps(
                ["archive-map-v1", model, preprocessing, clocks_verified, sorted(items)]
            ).encode()
        ).hexdigest()
        for camera, items in versions.items()
    }
    return scope, sample, keys, review, len(pairs)


def insert_generation(db, site, scope, sample, keys, review, pairs, revision=None):
    state = "review" if revision is None else "queued"
    expires = "10 minutes" if revision is None else "7 days"
    return (
        db.execute(
            text("""
        INSERT INTO archive_map_runs(
            site_id,state,scope,sample,sample_keys,review,pairs_total,
            expires_at,automatic_revision
        )
        VALUES(:site,:state,CAST(:scope AS jsonb),CAST(:sample AS jsonb),
               CAST(:keys AS jsonb),CAST(:review AS jsonb),:pairs,
               clock_timestamp()+CAST(:expires AS interval),:revision)
        RETURNING *
    """),
            {
                "site": site,
                "state": state,
                "scope": json.dumps(scope),
                "sample": json.dumps(sample),
                "keys": json.dumps(keys),
                "review": json.dumps(review),
                "pairs": pairs,
                "expires": expires,
                "revision": revision,
            },
        )
        .mappings()
        .one()
    )


def _run(db, site, run, *, lock=False):
    query = "SELECT * FROM archive_map_runs WHERE site_id=:site AND id=:run"
    if lock:
        query += " FOR UPDATE"
    row = db.execute(text(query), {"site": site, "run": run}).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Map generation run not found.")
    if row["expires_at"] <= datetime.now(UTC):
        raise HTTPException(410, "Map generation review or result expired.")
    return row


def _verify_scope(db, row):
    if row["scope"]["features"] != _features(row["scope"]["features"]["appearance"]):
        raise ValueError("Model settings changed. Review indexed footage again.")
    current = inspect_index_snapshot(db, row["site_id"], row["scope"])
    if (
        current["source_conflicts"]
        or current["indexed_work"] != row["scope"]["indexed_work"]
    ):
        raise ValueError("Indexed coverage changed. Review the range again.")


@router.get("")
def recent_runs(site: UUID, db: SessionDep):
    require_site(db, site)
    return [
        _public(row)
        for row in db.execute(
            text("""
        SELECT * FROM archive_map_runs
        WHERE site_id=:site AND state<>'review' AND automatic_revision IS NULL
          AND expires_at>clock_timestamp()
        ORDER BY created_at DESC LIMIT 10
    """),
            {"site": site},
        ).mappings()
    ]


@router.get("/{run}")
def get_run(site: UUID, run: UUID, db: SessionDep):
    return _public(_run(db, site, run))


@router.post("/{run}/{action}")
def control_run(
    site: UUID,
    run: UUID,
    action: Literal["start", "pause", "resume", "cancel"],
    db: SessionDep,
):
    require_site(db, site, lock=True)
    row = _run(db, site, run, lock=True)
    transitions = {
        "start": ({"review"}, "queued"),
        "pause": ({"queued", "running"}, "paused"),
        "resume": ({"paused"}, "queued"),
        "cancel": ({"review", "queued", "running", "paused"}, "cancelled"),
    }
    allowed, state = transitions[action]
    if row["state"] not in allowed:
        raise HTTPException(409, "Run state changed. Refresh before trying again.")
    if action in {"start", "resume"}:
        if db.scalar(
            text("""
            SELECT 1 FROM archive_map_runs WHERE site_id=:site AND id<>:run
              AND state IN ('queued','running','paused')
        """),
            {"site": site, "run": run},
        ):
            raise HTTPException(409, "Finish or cancel the site's current run first.")
        disk = media_volume()
        required = (
            disk["reserve_bytes"]
            + row["review"]["temporary_bytes"]
            + row["review"]["retained_bytes"]
        )
        if disk["free_bytes"] is not None and disk["free_bytes"] < required:
            raise HTTPException(409, "Free up space before starting map generation.")
        try:
            _verify_scope(db, row)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
    updated = (
        db.execute(
            text("""
        UPDATE archive_map_runs SET state=:state,updated_at=clock_timestamp(),
            expires_at=CASE WHEN :start THEN clock_timestamp()+interval '7 days'
                            ELSE expires_at END
        WHERE site_id=:site AND id=:run RETURNING *
    """),
            {"site": site, "run": run, "state": state, "start": action == "start"},
        )
        .mappings()
        .one()
    )
    if action == "cancel":
        db.execute(
            text("DELETE FROM archive_map_pair_results WHERE run_id=:run"), {"run": run}
        )
    db.commit()
    return _public(updated)


def _load_samples(db, run, ids):
    model, preprocessing = require_archive_identity(
        run["scope"]["features"]["appearance"]
    )
    rows = (
        db.execute(
            LOAD_SAMPLE,
            {
                "site": run["site_id"],
                "run": run["id"],
                "tracks": [UUID(value) for value in ids],
                "model": model,
                "preprocessing": preprocessing,
                "confidence": RULES["confidence"],
            },
        )
        .mappings()
        .all()
    )
    if len(rows) != len(ids):
        raise ValueError("Indexed tracks expired or changed. Review the range again.")
    samples = []
    for row in rows:
        times = [float(value) for value in row["times"] or []]
        if len(times) < RULES["min_observations"] or any(
            second <= first for first, second in zip(times, times[1:], strict=False)
        ):
            continue
        vector = np.asarray(json.loads(row["vector"]), dtype=np.float32)
        if not np.isclose(np.linalg.norm(vector), 1, atol=1e-4):
            continue
        samples.append(
            Sample(
                str(row["id"]),
                str(row["camera_id"]),
                times,
                row["clock_revision"],
                vector,
                jsonable_encoder(
                    {
                        key: row[key]
                        for key in (
                            "camera_id",
                            "revision_id",
                            "recording_start",
                            "recording_end",
                            "media_id",
                            "observed_at",
                        )
                    }
                ),
            )
        )
    return samples


def advance_generation():
    with get_session_factory()() as db:
        row = (
            db.execute(
                text("""
            SELECT * FROM archive_map_runs
            WHERE state IN ('queued','running') AND expires_at>clock_timestamp()
            ORDER BY updated_at,id LIMIT 1 FOR UPDATE SKIP LOCKED
        """)
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            db.execute(
                text("DELETE FROM archive_map_runs WHERE expires_at<=clock_timestamp()")
            )
            db.commit()
            return False
        run = row["id"]
        try:
            with db.begin_nested():
                _advance_pair(db, row)
        except Exception as error:
            if isinstance(error, HTTPException):
                message = str(error.detail)
            elif isinstance(error, ValueError):
                message = str(error)
            else:
                LOG.exception("Map generation run %s failed", run)
                message = (
                    "Map generation could not finish. Review the range and try again."
                )
            db.execute(
                text("""
                UPDATE archive_map_runs SET state='failed',error=:error,
                    updated_at=clock_timestamp() WHERE id=:run
            """),
                {"run": run, "error": message[:500]},
            )
            db.execute(
                text("DELETE FROM archive_map_pair_results WHERE run_id=:run"),
                {"run": run},
            )
        db.commit()
        return True


def _advance_pair(db, row):
    run = row["id"]
    index = row["pairs_done"]
    if index == row["pairs_total"]:
        _verify_scope(db, row)
        metrics = Counter()
        events = []
        for payload in db.scalars(
            text("""
            SELECT payload FROM archive_map_pair_results
            WHERE run_id=:run ORDER BY pair_index
        """),
            {"run": run},
        ):
            metrics.update(payload["metrics"])
            events.extend(payload["events"])
        suggestions, weak = summarize(events)
        result = {
            "suggestions": suggestions,
            "metrics": dict(metrics),
            "weak_routes": weak,
        }
        if row["automatic_revision"] is not None:
            previous = db.scalar(
                text("""
                    SELECT result->'suggestions' FROM archive_map_runs
                    WHERE site_id=:site AND automatic_revision=:revision
                      AND state='completed' AND created_at<:created
                    ORDER BY created_at DESC LIMIT 1
                """),
                {
                    "site": row["site_id"],
                    "revision": row["automatic_revision"],
                    "created": row["created_at"],
                },
            )
            result["changes"] = changes_since(previous or [], suggestions)
        db.execute(
            text("""
            UPDATE archive_map_runs SET state='completed',result=CAST(:result AS jsonb),
                updated_at=clock_timestamp() WHERE id=:run
        """),
            {"run": run, "result": json.dumps(result)},
        )
        db.execute(
            text("DELETE FROM archive_map_pair_results WHERE run_id=:run"), {"run": run}
        )
        if row["automatic_revision"] is not None:
            _trim_automatic_history(db, row)
        return

    left, right = list(
        combinations(sorted(key for key, ids in row["sample"].items() if ids), 2)
    )[index]
    payload = _pair_payload(db, row, left, right)
    db.execute(
        text("""
        INSERT INTO archive_map_pair_results(run_id,pair_index,payload)
        VALUES (:run,:index,CAST(:payload AS jsonb))
    """),
        {
            "run": run,
            "index": index,
            "payload": json.dumps(payload),
        },
    )
    db.execute(
        text("""
        UPDATE archive_map_runs SET state='running',pairs_done=pairs_done+1,
            updated_at=clock_timestamp() WHERE id=:run
    """),
        {"run": run},
    )


def _pair_payload(db, row, left, right):
    automatic = row["automatic_revision"] is not None
    params = {"site": row["site_id"], "left": left, "right": right}
    if automatic:
        keys = row["sample_keys"]
        params["key"] = keys[left] + keys[right]
        cached = db.scalar(
            text("""
            SELECT payload FROM archive_map_update_pairs
            WHERE site_id=:site AND left_camera=:left AND right_camera=:right
              AND sample_key=:key
        """),
            params,
        )
        if cached is not None:
            return {**cached, "metrics": {**cached["metrics"], "reused_pairs": 1}}

    events, metrics = camera_pair(
        _load_samples(db, row, row["sample"][left]),
        _load_samples(db, row, row["sample"][right]),
        row["review"]["clocks_verified"],
    )
    payload = {"events": events, "metrics": metrics}
    if not automatic:
        return payload
    db.execute(
        text("""
        INSERT INTO archive_map_update_pairs(
            site_id,left_camera,right_camera,sample_key,payload
        )
        VALUES (:site,:left,:right,:key,CAST(:payload AS jsonb))
        ON CONFLICT (site_id,left_camera,right_camera) DO UPDATE
            SET sample_key=EXCLUDED.sample_key,payload=EXCLUDED.payload,
                updated_at=clock_timestamp()
    """),
        {**params, "payload": json.dumps(payload)},
    )
    return {**payload, "metrics": {**metrics, "recomputed_pairs": 1}}


def _trim_automatic_history(db, row):
    site = row["site_id"]
    cameras = [UUID(camera) for camera, ids in row["sample"].items() if ids]
    db.execute(
        text("""
        DELETE FROM archive_map_update_pairs WHERE site_id=:site
          AND (NOT left_camera=ANY(:cameras) OR NOT right_camera=ANY(:cameras))
    """),
        {"site": site, "cameras": cameras},
    )
    db.execute(
        text("""
        DELETE FROM archive_map_runs WHERE id IN (
          SELECT id FROM archive_map_runs
          WHERE site_id=:site AND automatic_revision IS NOT NULL
            AND state IN ('completed','cancelled','failed')
          ORDER BY created_at DESC,id DESC OFFSET 8
        )
    """),
        {"site": site},
    )


def generation_loop(stop):
    interval = 1.0
    while not stop.wait(interval):
        try:
            interval = 0.15 if advance_generation() else 2.0
        except Exception:
            LOG.exception("Map generation could not advance")
            interval = 5.0


@router.get("/{run}/evidence/{media}")
def generation_image(site: UUID, run: UUID, media: UUID, db: SessionDep):
    row = _run(db, site, run)
    if row["state"] != "completed" or not any(
        sighting["media_id"] == str(media)
        for suggestion in row["result"]["suggestions"]
        for example in suggestion["examples"]
        for sighting in example["sightings"]
    ):
        raise HTTPException(404, "Map example not found.")
    locator = db.scalar(
        text("""
        SELECT m.locator FROM archive_media m
        JOIN archive_observations o ON o.site_id=m.site_id AND o.id=m.observation_id
        JOIN archive_tracks t ON t.site_id=o.site_id AND t.id=o.track_id
        JOIN archive_feature_work w ON w.site_id=t.site_id AND w.id=t.work_id
        JOIN archive_segments s ON s.site_id=w.site_id AND s.id=w.segment_id
        JOIN archive_revision_status rs ON rs.site_id=s.site_id
            AND rs.revision_id=s.revision_id AND rs.current_revision AND rs.available
        WHERE m.site_id=:site AND m.id=:media AND w.state='complete'
          AND (CAST(:snapshot AS jsonb)->>w.id::text)::int=w.attempt
    """),
        {
            "site": site,
            "media": media,
            "snapshot": json.dumps(row["scope"]["indexed_work"]),
        },
    )
    try:
        path = media_path(locator, site) if locator else None
    except ValueError:
        path = None
    if not path or not path.is_file():
        raise HTTPException(410, "The saved example is no longer available.")
    return FileResponse(path, media_type="image/jpeg")
