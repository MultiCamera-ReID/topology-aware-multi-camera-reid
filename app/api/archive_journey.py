"""Find further sightings from a locked observation in an indexed search."""

import json
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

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
from app.api.search_plans import LocalWindow, absolute_window, search_features
from app.association.archive import rank_reference
from app.association.policy import classify_confidence, resolve_archive_policy
from app.core.archive_media import media_path
from app.storage.map_search import pinned_map

router = APIRouter(prefix="/v2/sites/{site}", tags=["Person investigation"])
SHORTLIST = 120


class Reference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    media_id: UUID


class JourneyScope(Reference):
    camera_ids: list[UUID] = Field(min_length=1, max_length=256)
    window: LocalWindow


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0)
    decisions: dict[UUID, Literal["accepted", "rejected"]] = Field(max_length=SHORTLIST)


SEARCH = text("""
    WITH pinned AS (
        SELECT w.id,w.segment_id,w.stage,
               (CAST(:anchor AS jsonb)->>w.id::text)::int=w.attempt AS in_anchor,
               (CAST(:candidate AS jsonb)->>w.id::text)::int=w.attempt AS in_candidate
        FROM archive_feature_work w
        WHERE w.site_id=:site AND w.id=ANY(:ids) AND w.state='complete'
    ), eligible AS (
        SELECT t.id AS track_id,cam.id AS camera_id,cam.name AS camera,
               place.name AS location,
               s.starts_at AS segment_start,r.id AS revision_id,
               r.starts_at AS recording_start,r.ends_at AS recording_end,
               r.clock_revision,
               s.starts_at+t.start_us*interval '1 microsecond' AS track_start,
               s.starts_at+t.end_us*interval '1 microsecond' AS track_end,
               tracking.in_anchor AND appearance.in_anchor
                   AND (:image_only OR semantic.in_anchor)
                   AS in_anchor,
               tracking.in_candidate AND appearance.in_candidate
                   AND (:image_only OR semantic.in_candidate)
                   AS in_candidate,
               v.embedding
        FROM pinned tracking
        JOIN pinned appearance ON appearance.segment_id=tracking.segment_id
            AND appearance.stage='appearance'
        LEFT JOIN pinned semantic ON semantic.segment_id=tracking.segment_id
            AND semantic.stage='semantic'
        JOIN archive_segments s ON s.site_id=:site AND s.id=tracking.segment_id
        JOIN archive_recording_revisions r ON r.site_id=s.site_id AND r.id=s.revision_id
        JOIN archive_revision_status rs ON rs.site_id=r.site_id AND rs.revision_id=r.id
            AND rs.available AND rs.current_revision
        JOIN archive_channel_bindings b ON b.site_id=r.site_id AND b.id=r.binding_id
        JOIN archive_cameras cam ON cam.site_id=b.site_id AND cam.id=b.camera_id
        LEFT JOIN archive_locations place ON place.site_id=cam.site_id
            AND place.id=cam.location_id
        JOIN archive_tracks t ON t.site_id=s.site_id AND t.work_id=tracking.id
        JOIN archive_appearance_vectors v ON v.site_id=t.site_id AND v.owner_id=t.id
        JOIN archive_model_versions model
            ON model.site_id=v.site_id AND model.id=v.model_id
            AND model.fingerprint=:model AND model.preprocessing=:preprocessing
            AND model.dimensions=1280 AND model.metric='cosine'
        WHERE tracking.stage='tracking'
    ), reference AS (
        SELECT e.track_id,e.camera_id,e.camera,e.location,e.clock_revision,
               e.track_start,e.track_end,e.embedding,e.revision_id,e.recording_start,
               e.recording_end,
               e.segment_start+o.offset_us*interval '1 microsecond' AS observed_at
        FROM archive_media m
        JOIN archive_observations o ON o.site_id=m.site_id AND o.id=m.observation_id
        JOIN eligible e ON e.track_id=o.track_id
        WHERE m.site_id=:site AND m.id=:media AND e.in_anchor
          AND e.segment_start+o.offset_us*interval '1 microsecond'>=:anchor_start
          AND e.segment_start+o.offset_us*interval '1 microsecond'<:anchor_end
    )
    SELECT ref.track_id AS reference_id,ref.camera_id AS reference_camera_id,
           ref.camera AS reference_camera,ref.location AS reference_location,
           ref.clock_revision AS reference_clock,
           ref.track_start AS reference_start,ref.track_end AS reference_end,
           ref.observed_at AS reference_observed_at,
           ref.revision_id AS reference_revision_id,
           ref.recording_start AS reference_recording_start,
           ref.recording_end AS reference_recording_end,candidate.*
    FROM reference ref
    LEFT JOIN LATERAL (
        SELECT e.track_id,e.camera_id,e.camera,e.location,e.revision_id,
               e.clock_revision,
               greatest(e.track_start,:start) AS track_start,
               least(e.track_end,:end) AS track_end,e.recording_start,e.recording_end,
               evidence.media_id,evidence.observed_at,
               1-(e.embedding <=> ref.embedding) AS similarity,
               count(*) OVER () AS compatible_track_count
        FROM eligible e
        JOIN LATERAL (
            SELECT m.id AS media_id,
                   e.segment_start+o.offset_us*interval '1 microsecond' AS observed_at
            FROM archive_observations o
            JOIN archive_media m ON m.site_id=o.site_id AND m.observation_id=o.id
            WHERE o.site_id=:site AND o.track_id=e.track_id
              AND e.segment_start+o.offset_us*interval '1 microsecond'>=:start
              AND e.segment_start+o.offset_us*interval '1 microsecond'<:end
            ORDER BY coalesce((o.evidence->>'quality')::real,0) DESC,o.offset_us,m.id
            LIMIT 1
        ) evidence ON true
        WHERE e.track_id<>ref.track_id AND e.in_candidate
        ORDER BY similarity DESC,evidence.observed_at,e.track_id
        LIMIT :shortlist
    ) candidate ON true
""")


def _original(db, site, request, media=None):
    plan = (
        db.execute(
            text("""
            SELECT p.scope,p.topology_revision,q.state,p.interpretation,
                   q.review_expires_at<=now() AS expired,q.result_refs
            FROM archive_processing_requests q
            JOIN archive_processing_plans p ON p.site_id=q.site_id AND p.id=q.plan_id
            WHERE q.site_id=:site AND q.id=:request AND (p.original_prompt IS NOT NULL
                OR p.interpretation->>'photo_revision' IS NOT NULL)
        """),
            {"site": site, "request": request},
        )
        .mappings()
        .one_or_none()
    )
    if plan is None:
        raise HTTPException(404, "Unknown archive search")
    if plan["expired"]:
        raise HTTPException(410, "The search review expired.")
    if (plan["interpretation"] or {}).get("photo_revision") and plan[
        "result_refs"
    ] is None:
        raise HTTPException(409, "Finish the image search before locking a sighting.")
    if (
        media
        and plan["result_refs"] is not None
        and not any(item["media"] == str(media) for item in plan["result_refs"])
    ):
        raise HTTPException(422, "Choose a sighting from the reviewed results.")
    scope = plan["scope"]
    snapshot = scope.get("indexed_work")
    if not snapshot or plan["state"] not in {"completed", "partial"}:
        raise HTTPException(409, "Complete a new search of indexed footage first.")
    if scope["features"] != search_features(
        plan["interpretation"] or {}, scope["features"]["appearance"]
    ):
        raise HTTPException(409, "The appearance model changed. Run a new search.")
    return plan


def _checked_snapshot(db, site, scope, *, strict=True):
    inspection = inspect_index_snapshot(db, site, scope)
    if inspection["source_conflicts"] or (
        strict and inspection["indexed_work"] != scope["indexed_work"]
    ):
        raise HTTPException(
            409, "The indexed coverage changed. Review the scope again."
        )
    return inspection


def _display_map(db, site, revision):
    # A published map can be shown even when search weighting is disabled.
    snapshot = (
        db.execute(
            text("""SELECT revision,layout,edges FROM archive_topology_revisions
                WHERE site_id=:site AND (:revision=0 OR revision=:revision)
                ORDER BY revision DESC LIMIT 1"""),
            {"site": site, "revision": revision or 0},
        )
        .mappings()
        .first()
    )
    if not snapshot:
        return None
    cameras = db.execute(
        text("""SELECT cam.id,cam.name,place.name AS location FROM archive_cameras cam
                LEFT JOIN archive_locations place ON place.site_id=cam.site_id
                AND place.id=cam.location_id
                WHERE cam.site_id=:site ORDER BY cam.id"""),
        {"site": site},
    ).mappings()
    return {
        "revision": snapshot["revision"],
        "layout": snapshot["layout"] or {},
        "edges": [
            {
                key: edge[key]
                for key in ("source_camera_id", "target_camera_id", "relationship")
            }
            for edge in snapshot["edges"]
        ],
        "cameras": {
            str(row["id"]): {"name": row["name"], "location": row["location"]}
            for row in cameras
        },
    }


def _visible_map(snapshot, allowed):
    if not snapshot:
        return None
    from app.api.access import visible_edges

    ids = set(snapshot["cameras"])
    if allowed is not None:
        ids.intersection_update(map(str, allowed))
    return {
        **snapshot,
        **{
            key: {k: v for k, v in snapshot[key].items() if k in ids}
            for key in ("layout", "cameras")
        },
        "edges": visible_edges(snapshot["edges"], ids),
    }


def _evaluate(db, site, media, anchor_scope, scope, revision):
    anchor = _checked_snapshot(db, site, anchor_scope, strict=False)
    inspection = _checked_snapshot(db, site, scope)
    if not inspection["indexed_work"]:
        raise HTTPException(409, "No indexed footage in the reviewed scope.")
    work_ids = [
        UUID(key) for key in anchor["indexed_work"] | inspection["indexed_work"]
    ]
    db.execute(
        text("""
            UPDATE archive_feature_work SET last_accessed=clock_timestamp()
            WHERE site_id=:site AND id=ANY(:ids) AND state='complete'
              AND last_accessed<clock_timestamp()-interval '5 minutes'
        """),
        {"site": site, "ids": work_ids},
    )
    model, preprocessing = require_archive_identity(scope["features"]["appearance"])
    try:
        policy = resolve_archive_policy(model)
    except (OSError, ValueError) as exc:
        raise HTTPException(
            503, "Appearance threshold policy unavailable or invalid."
        ) from exc
    rows = (
        db.execute(
            SEARCH,
            {
                "site": site,
                "anchor": json.dumps(anchor["indexed_work"]),
                "image_only": "semantic" not in scope["features"],
                "candidate": json.dumps(inspection["indexed_work"]),
                "anchor_start": anchor["scope"]["starts_at"],
                "anchor_end": anchor["scope"]["ends_at"],
                "ids": work_ids,
                "media": media,
                "start": inspection["scope"]["starts_at"],
                "end": inspection["scope"]["ends_at"],
                "model": model,
                "preprocessing": preprocessing,
                "shortlist": SHORTLIST,
            },
        )
        .mappings()
        .all()
    )
    if not rows:
        raise HTTPException(
            422,
            "This sighting is outside the indexed scope or lacks an appearance vector.",
        )
    topology = pinned_map(db, site, revision)
    edges = topology["edges"] if topology else None
    first = rows[0]
    reference = {
        "track_id": first["reference_id"],
        "media_id": media,
        "revision_id": first["reference_revision_id"],
        "recording_start": first["reference_recording_start"],
        "recording_end": first["reference_recording_end"],
        "camera_id": first["reference_camera_id"],
        "camera": first["reference_camera"],
        "location": first["reference_location"],
        "track_start": first["reference_start"],
        "track_end": first["reference_end"],
        "clock_revision": first["reference_clock"],
        "observed_at": first["reference_observed_at"],
    }
    candidates = [
        {key: value for key, value in row.items() if not key.startswith("reference_")}
        for row in rows
        if row["track_id"] is not None
    ]
    # Retain the bounded visual pool. Truncating after topology scoring here
    # would discard qualifying tracks before the operator sets a cutoff.
    ranked = rank_reference(reference, candidates, edges)
    conflict_reasons = {
        "too_fast",
        "blocked_path",
        "non_overlapping",
        "travel_bounds",
        "overlap_conflict",
    }
    annotated = []
    for idx, item in enumerate(ranked):
        runner_up = ranked[idx + 1]["topology_score"] if idx + 1 < len(ranked) else None
        if idx == 0 and len(ranked) > 1:
            runner_up = ranked[1]["topology_score"]
        elif idx > 0:
            runner_up = ranked[0]["topology_score"]
        annotated.append(
            {
                **item,
                "confidence": classify_confidence(
                    policy,
                    float(item["topology_score"]),
                    runner_up_score=(
                        float(runner_up) if runner_up is not None else None
                    ),
                    topology_conflict=item.get("topology_reason") in conflict_reasons,
                ),
            }
        )
    display = _visible_map(
        _display_map(db, site, revision), db.info.get("operator_cameras")
    )
    return {
        "reference": reference,
        "display_map": display,
        "scope": {key: scope[key] for key in ("camera_ids", "starts_at", "ends_at")},
        "coverage": inspection["coverage"],
        "topology_revision": revision,
        "layout": display["layout"] if display else {},
        "appearance_model": model,
        "policy_identity": policy.identity,
        "auto_link_enabled": policy.auto_link_enabled,
        "review_only": not policy.auto_link_enabled,
        "compatible_track_count": first["compatible_track_count"] or 0,
        "reranked_count": len(candidates),
        "candidates": annotated,
    }


@router.post("/search-requests/{request}/journey")
def find_sightings(site: UUID, request: UUID, body: Reference, db: SessionDep):
    require_site(db, site, lock=True)
    plan = _original(db, site, request, body.media_id)
    result = _evaluate(
        db,
        site,
        body.media_id,
        plan["scope"],
        plan["scope"],
        plan["topology_revision"] or 0,
    )
    db.commit()
    return result


@router.post("/search-requests/{request}/journey-plans", status_code=201)
def plan_journey(site: UUID, request: UUID, body: JourneyScope, db: SessionDep):
    original = _original(db, site, request, body.media_id)
    timezone = db.scalar(
        text("SELECT timezone FROM archive_sites WHERE id=:site"), {"site": site}
    )
    start, end = absolute_window(body.window, timezone)
    try:
        approved = PlanRequest(
            camera_ids=body.camera_ids,
            starts_at=start,
            ends_at=end,
            features=original["scope"]["features"],
        )
    except ValidationError as error:
        raise HTTPException(422, error.errors()[0]["msg"]) from error
    inspection = _inspect(db, site, _scope(approved), indexed=True)
    snapshot = {
        **approved.model_dump(mode="json"),
        "indexed_work": inspection["indexed_work"],
    }
    can_execute = (
        bool(inspection["indexed_work"]) and not inspection["source_conflicts"]
    )
    proposal = None
    if can_execute:
        proposal = (
            db.execute(
                text("""
                INSERT INTO archive_journeys(
                    site_id,request_id,reference_media_id,anchor_scope,scope,timezone,expires_at
                )
                VALUES (:site,:request,:media,CAST(:anchor AS jsonb),
                        CAST(:scope AS jsonb),:timezone,
                        clock_timestamp()+interval '10 minutes')
                RETURNING id,expires_at
            """),
                {
                    "site": site,
                    "request": request,
                    "media": body.media_id,
                    "anchor": json.dumps(original["scope"]),
                    "scope": json.dumps(snapshot),
                    "timezone": timezone,
                },
            )
            .mappings()
            .one()
        )
        db.commit()
    return {
        "id": proposal["id"] if proposal else None,
        "expires_at": proposal["expires_at"] if proposal else None,
        "scope": approved.model_dump(mode="json", exclude={"features"}),
        "coverage": inspection["coverage"],
        "source_conflicts": inspection["source_conflicts"],
        "can_execute": can_execute,
    }


def _journey(db, site, request, journey, *, lock=False):
    query = """
        SELECT * FROM archive_journeys
        WHERE site_id=:site AND request_id=:request AND id=:journey
    """
    if lock:
        query += " FOR UPDATE"
    row = (
        db.execute(text(query), {"site": site, "request": request, "journey": journey})
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Journey not found.")
    if row["expires_at"] <= datetime.now(UTC):
        raise HTTPException(410, "Journey or scope review expired.")
    return row


def _public(row, db):
    if row["result"]:
        result = dict(row["result"])
        allowed = db.info.get("operator_cameras")
        result["display_map"] = _visible_map(result.get("display_map"), allowed)
        if allowed is not None:
            ids = set(map(str, allowed))
            result["layout"] = {k: v for k, v in result["layout"].items() if k in ids}
        row = dict(row, result=result)
    return {
        key: row[key]
        for key in (
            "id",
            "result",
            "decisions",
            "version",
            "expires_at",
            "reviewed_at",
            "timezone",
        )
    }


@router.post("/search-requests/{request}/journeys/{journey}/evaluate")
def evaluate_journey(site: UUID, request: UUID, journey: UUID, db: SessionDep):
    require_site(db, site, lock=True)
    row = _journey(db, site, request, journey, lock=True)
    if row["result"] is not None:
        return _public(row, db)
    original = _original(db, site, request)
    result = jsonable_encoder(
        _evaluate(
            db,
            site,
            row["reference_media_id"],
            row["anchor_scope"],
            row["scope"],
            original["topology_revision"] or 0,
        )
    )
    saved = (
        db.execute(
            text("""
            UPDATE archive_journeys SET result=CAST(:result AS jsonb),
                expires_at=clock_timestamp()+interval '1 hour'
            WHERE site_id=:site AND request_id=:request AND id=:journey
            RETURNING *
        """),
            {
                "site": site,
                "request": request,
                "journey": journey,
                "result": json.dumps(result),
            },
        )
        .mappings()
        .one()
    )
    db.commit()
    return _public(saved, db)


@router.get("/search-requests/{request}/journeys")
def list_journeys(site: UUID, request: UUID, db: SessionDep):
    return (
        db.execute(
            text("""
            SELECT id,reviewed_at,expires_at,result->'reference' AS reference
            FROM archive_journeys
            WHERE site_id=:site AND request_id=:request AND reviewed_at IS NOT NULL
              AND expires_at>clock_timestamp()
            ORDER BY reviewed_at DESC,id LIMIT 100
        """),
            {"site": site, "request": request},
        )
        .mappings()
        .all()
    )


@router.get("/search-requests/{request}/journeys/{journey}")
def get_journey(site: UUID, request: UUID, journey: UUID, db: SessionDep):
    return _public(_journey(db, site, request, journey), db)


@router.put("/search-requests/{request}/journeys/{journey}/review")
def save_review(site: UUID, request: UUID, journey: UUID, body: Review, db: SessionDep):
    require_site(db, site, lock=True)
    row = _journey(db, site, request, journey, lock=True)
    if row["result"] is None or row["version"] != body.version:
        raise HTTPException(
            409, "Journey changed. Reopen it to review the current version."
        )
    allowed = {item["track_id"] for item in row["result"]["candidates"]}
    if {str(key) for key in body.decisions} - allowed:
        raise HTTPException(422, "Review only candidates returned for this journey.")
    saved = (
        db.execute(
            text("""
            UPDATE archive_journeys SET decisions=CAST(:decisions AS jsonb),
                version=version+1,
                expires_at=CASE WHEN reviewed_at IS NULL
                    THEN clock_timestamp()+interval '30 days' ELSE expires_at END,
                reviewed_at=clock_timestamp()
            WHERE site_id=:site AND request_id=:request AND id=:journey
            RETURNING *
        """),
            {
                "site": site,
                "request": request,
                "journey": journey,
                "decisions": json.dumps(jsonable_encoder(body.decisions)),
            },
        )
        .mappings()
        .one()
    )
    db.commit()
    return _public(saved, db)


@router.get("/search-requests/{request}/journeys/{journey}/evidence/{media}")
def journey_evidence(
    site: UUID, request: UUID, journey: UUID, media: UUID, db: SessionDep
):
    row = _journey(db, site, request, journey)
    result = row["result"]
    if not result:
        raise HTTPException(404, "Journey evidence not found.")
    reference = str(media) == result["reference"]["media_id"]
    if not reference and not any(
        str(media) == item["media_id"] for item in result["candidates"]
    ):
        raise HTTPException(404, "Journey evidence not found.")
    scope = row["anchor_scope"] if reference else row["scope"]
    locator = db.scalar(
        text("""
            SELECT m.locator FROM archive_media m
            JOIN archive_observations o ON o.site_id=m.site_id AND o.id=m.observation_id
            JOIN archive_tracks t ON t.site_id=o.site_id AND t.id=o.track_id
            JOIN archive_feature_work w ON w.site_id=t.site_id AND w.id=t.work_id
            JOIN archive_segments s ON s.site_id=w.site_id AND s.id=w.segment_id
            JOIN archive_revision_status r
                ON r.site_id=s.site_id AND r.revision_id=s.revision_id
            WHERE m.site_id=:site AND m.id=:media AND r.current_revision AND r.available
              AND (CAST(:snapshot AS jsonb)->>w.id::text)::int=w.attempt
        """),
        {"site": site, "media": media, "snapshot": json.dumps(scope["indexed_work"])},
    )
    if not locator:
        raise HTTPException(410, "Journey evidence expired or is unavailable.")
    try:
        path = media_path(locator, site)
    except ValueError as error:
        raise HTTPException(410, "Journey evidence is unavailable.") from error
    if not path.is_file():
        raise HTTPException(410, "Journey evidence expired or is unavailable.")
    return FileResponse(path, media_type="image/jpeg")
