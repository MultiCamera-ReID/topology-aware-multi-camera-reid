"""Execute confirmed archive searches and retrieve ranked person evidence."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from app.api.images import infer
from app.api.on_demand import _existing_request, get_request, inspect_index_snapshot
from app.api.registry import require_site
from app.api.runs import SessionDep
from app.api.search_plans import _features
from app.association.archive import associate_results
from app.core.archive_media import media_path
from app.reid.registry import archive_identity
from app.reid.semantic import MODEL
from app.storage.map_search import pinned_map, require_available, search_preference

router = APIRouter(prefix="/v2/sites/{site}", tags=["Archive search"])


@router.post("/search-plans/{plan}/submit", status_code=202)
def submit_search(
    site: UUID,
    plan: UUID,
    db: SessionDep,
    idempotency_key: Annotated[
        str, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    ],
):
    params = {"site": site, "plan": plan, "key": idempotency_key}
    row = (
        db.execute(
            text("""SELECT scope,expires_at,topology_revision,interpretation FROM archive_processing_plans
        WHERE site_id=:site AND id=:plan AND original_prompt IS NOT NULL
        FOR UPDATE"""),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Unknown prompt search plan")
    existing = _existing_request(db, site, idempotency_key)
    if existing:
        if existing["plan_id"] != plan:
            raise HTTPException(409, "Idempotency key belongs to a different plan")
        return get_request(site, existing["id"], db)
    if row["expires_at"] <= datetime.now(UTC):
        raise HTTPException(410, "Search review expired. Update the proposal.")
    snapshot = row["scope"].get("indexed_work")
    if snapshot is None or row["scope"]["features"] != _features():
        raise HTTPException(409, "Search configuration changed. Update the proposal.")
    if not snapshot:
        raise HTTPException(409, "No indexed footage in the reviewed scope.")

    # Serialize the short snapshot attachment with this site's cleanup.
    require_site(db, site, lock=True)
    preference = search_preference(db, site)
    require_available(preference)
    revision = (preference["revision"] or 0) if preference else 0
    version = preference["version"] if preference else 0
    if (
        row["topology_revision"] != revision
        or (row["interpretation"] or {}).get("map_search_version") != version
    ):
        raise HTTPException(409, "The search map setting changed. Plan the search again and review the new scope.")
    ids = [UUID(key) for key in snapshot]
    db.execute(
        text("""SELECT id FROM archive_feature_work
                WHERE site_id=:site AND id=ANY(:ids) ORDER BY id FOR UPDATE"""),
        {"site": site, "ids": ids},
    ).all()
    inspection = inspect_index_snapshot(db, site, row["scope"])
    if snapshot != inspection["indexed_work"] or inspection["source_conflicts"]:
        raise HTTPException(409, "Indexed coverage changed. Update the proposal.")
    state = (
        "partial"
        if any(gap["missing_seconds"] for gap in inspection["coverage"])
        else "completed"
    )
    request_id = db.scalar(
        text("""INSERT INTO archive_processing_requests(
                    site_id,plan_id,idempotency_key,state,finished_at)
                VALUES (:site,:plan,:key,:state,clock_timestamp())
                ON CONFLICT (site_id,idempotency_key) DO NOTHING RETURNING id"""),
        {**params, "state": state},
    )
    if request_id is None:
        existing = _existing_request(db, site, idempotency_key)
        if existing and existing["plan_id"] == plan:
            return get_request(site, existing["id"], db)
        raise HTTPException(409, "Idempotency key belongs to a different plan")
    db.execute(
        text("""INSERT INTO archive_request_work(site_id,request_id,work_id,active)
                SELECT :site,:request,id,false FROM archive_feature_work
                WHERE site_id=:site AND id=ANY(:ids)"""),
        {"site": site, "request": request_id, "ids": ids},
    )
    db.execute(
        text("""UPDATE archive_feature_work SET last_accessed=clock_timestamp()
                WHERE site_id=:site AND id=ANY(:ids)"""),
        {"site": site, "ids": ids},
    )
    db.commit()
    return get_request(site, request_id, db)


def query_description(interpretation):
    attributes = interpretation.get("attributes") or {}
    details = [*attributes.get("colors", []), *attributes.get("clothing", [])]
    if details:
        return "a person wearing " + " ".join(details)
    return "a person"


@router.get("/search-requests/{request}/results")
async def search_results(site: UUID, request: UUID, db: SessionDep):
    status = await run_in_threadpool(get_request, site, request, db)
    if status["index_changed"]:
        raise HTTPException(409, "Indexed evidence changed. Review the search again.")
    db.execute(
        text("""
        UPDATE archive_feature_work w SET last_accessed=clock_timestamp()
        FROM archive_request_work rw
        WHERE rw.site_id=:site AND rw.request_id=:request AND rw.work_id=w.id
          AND w.site_id=:site
          AND w.last_accessed < clock_timestamp() - interval '5 minutes'
    """),
        {"site": site, "request": request},
    )
    db.commit()
    work = status["work"]
    outstanding = work["queued"] + work["leased"]
    if outstanding and not work["complete"]:
        return {
            "status": "processing",
            "progress": work,
            "coverage": status["coverage"],
            "results": [],
        }
    plan = (
        db.execute(
            text("""SELECT p.original_prompt,p.interpretation,p.scope,
          p.topology_revision
        FROM archive_processing_requests q
        JOIN archive_processing_plans p ON p.site_id=q.site_id AND p.id=q.plan_id
        WHERE q.site_id=:site AND q.id=:request"""),
            {"site": site, "request": request},
        )
        .mappings()
        .one_or_none()
    )
    if plan is None or not plan["original_prompt"]:
        raise HTTPException(404, "Unknown archive search request")
    if status["indexed_only"] and plan["scope"]["features"] != _features():
        raise HTTPException(409, "Search configuration changed. Review a new search.")
    description = query_description(plan["interpretation"])
    sort = plan["interpretation"].get("sort", "relevance")
    if sort not in {"relevance", "earliest", "latest"}:
        sort = "relevance"
    limit = plan["interpretation"].get("limit", 20)
    if type(limit) is not int or not 1 <= limit <= 100:
        limit = 20
    await run_in_threadpool(db.close)
    query = await infer(description.encode("utf-8"), MODEL, "text")
    vector = query.get("vector")
    if not isinstance(vector, list) or len(vector) != 512:
        raise HTTPException(502, "Semantic worker returned an invalid query vector")
    if status["indexed_only"]:
        latest = await run_in_threadpool(get_request, site, request, db)
        if latest["index_changed"]:
            raise HTTPException(
                409, "Indexed evidence changed. Review the search again."
            )
    rows = await run_in_threadpool(
        retrieve,
        db,
        site,
        request,
        MODEL,
        vector,
        sort,
        limit,
        archive_identity(plan["scope"]["features"].get("appearance", "")),
    )
    topology_row = pinned_map(db, site, plan["topology_revision"])
    topology_edges = topology_row["edges"] if topology_row else []
    camera_ids = (
        db.execute(
            text("SELECT id::text FROM archive_cameras WHERE site_id=:site"),
            {"site": site},
        )
        .scalars()
        .all()
    )
    rows, association = associate_results(
        rows,
        camera_ids,
        topology_edges,
        plan["topology_revision"] or 0,
        request,
    )
    has_coverage_gap = any(
        item.get("missing_seconds", 0) > 0 for item in status["coverage"]
    )
    return {
        "status": "processing"
        if outstanding
        else "partial_results"
        if work["failed"] or work["blocked"] or has_coverage_gap
        else "completed",
        "progress": work,
        "coverage": status["coverage"],
        "results": rows,
        "association": association,
        "ranking": "cosine similarity; not a calibrated identity probability",
    }


def _rank_slice(db, site, request, model, vector, sort, limit, segment_ids):
    """Each track belongs to exactly one segment, so local top K is lossless."""
    rows = (
        db.execute(
            text("""WITH ranked AS (
            SELECT DISTINCT ON (t.id)
                t.id AS track_id,t.local_key,o.id AS observation_id,
                m.id AS media_id,m.locator,cam.name AS camera,
                recording.id AS revision_id,recording.starts_at AS recording_start,
                recording.ends_at AS recording_end,
                cam.id::text AS camera_id,recording.clock_revision,
                seg.starts_at + t.start_us * interval '1 microsecond' AS track_start,
                seg.starts_at + t.end_us * interval '1 microsecond' AS track_end,
                seg.starts_at + o.offset_us * interval '1 microsecond' AS observed_at,
                o.evidence,
                1 - (sv.embedding <=> CAST(:vector AS vector)) AS similarity
            FROM archive_processing_requests q
            JOIN archive_processing_plans p ON p.site_id=q.site_id AND p.id=q.plan_id
            JOIN archive_request_work rw ON rw.site_id=q.site_id AND rw.request_id=q.id
            JOIN archive_feature_work semantic ON semantic.site_id=rw.site_id
                AND semantic.id=rw.work_id AND semantic.stage='semantic'
                AND semantic.state='complete'
            JOIN archive_work_dependencies dependency
                ON dependency.site_id=semantic.site_id
                AND dependency.work_id=semantic.id
            JOIN archive_segments seg ON seg.site_id=semantic.site_id
                AND seg.id=semantic.segment_id
            JOIN archive_feature_work tracking ON tracking.site_id=seg.site_id
                AND tracking.id=dependency.prerequisite_work_id
                AND tracking.segment_id=seg.id AND tracking.stage='tracking'
                AND tracking.state='complete'
            JOIN archive_tracks t ON t.site_id=tracking.site_id
                AND t.work_id=tracking.id
            JOIN archive_observations o ON o.site_id=t.site_id AND o.track_id=t.id
            JOIN archive_media m ON m.site_id=o.site_id AND m.observation_id=o.id
            JOIN archive_semantic_vectors sv ON sv.site_id=m.site_id
                AND sv.owner_id=m.id
            JOIN archive_model_versions mv ON mv.site_id=sv.site_id
                AND mv.id=sv.model_id
                AND mv.fingerprint=:model
            JOIN archive_recording_revisions recording ON recording.site_id=seg.site_id
                AND recording.id=seg.revision_id
            JOIN archive_revision_status current ON current.site_id=recording.site_id
                AND current.revision_id=recording.id
                AND current.current_revision AND current.available
            JOIN archive_channel_bindings binding ON binding.site_id=recording.site_id
                AND binding.id=recording.binding_id
            JOIN archive_cameras cam ON cam.site_id=binding.site_id
                AND cam.id=binding.camera_id
            WHERE q.site_id=:site AND q.id=:request
              AND (CAST(:segment_ids AS uuid[]) IS NULL
                   OR seg.id=ANY(CAST(:segment_ids AS uuid[])))
              AND (NOT (p.scope ? 'indexed_work') OR (
                  (p.scope->'indexed_work'->>semantic.id::text)::int=semantic.attempt
                  AND (p.scope->'indexed_work'->>tracking.id::text)::int
                      =tracking.attempt))
              AND cam.id=ANY(ARRAY(
                  SELECT jsonb_array_elements_text(p.scope->'camera_ids')::uuid))
              AND seg.starts_at + o.offset_us * interval '1 microsecond'
                  >= (p.scope->>'starts_at')::timestamptz
              AND seg.starts_at + o.offset_us * interval '1 microsecond'
                  < (p.scope->>'ends_at')::timestamptz
            ORDER BY t.id,similarity DESC,
                coalesce((o.evidence->>'quality')::real,0) DESC,m.id
        )
        SELECT track_id,local_key,observation_id,media_id,camera,camera_id,
               clock_revision,track_start,track_end,
               observed_at,similarity,evidence,revision_id,recording_start,recording_end
        FROM ranked
        ORDER BY CASE WHEN :sort='earliest' THEN observed_at END ASC,
                 CASE WHEN :sort='latest' THEN observed_at END DESC,
                 CASE WHEN :sort='relevance' THEN similarity END DESC,
                 similarity DESC,observed_at,track_id
        LIMIT :limit"""),
            {
                "site": site,
                "request": request,
                "model": model,
                "vector": str(vector),
                "sort": sort,
                "limit": limit,
                "segment_ids": segment_ids,
            },
        )
        .mappings()
        .all()
    )
    return rows


def _rank_key(row, sort):
    when = row["observed_at"].timestamp()
    primary = when if sort == "earliest" else -when if sort == "latest" else 0
    return primary, -float(row["similarity"]), when, row["track_id"]


def retrieve(
    db, site, request, model, vector, sort, limit, appearance_model, *, slice_size=2048
):
    segments = db.scalars(
        text("""
        SELECT DISTINCT w.segment_id
        FROM archive_request_work rw
        JOIN archive_feature_work w ON w.site_id=rw.site_id AND w.id=rw.work_id
        WHERE rw.site_id=:site AND rw.request_id=:request AND w.stage='semantic'
        ORDER BY w.segment_id
    """),
        {"site": site, "request": request},
    ).all()
    if len(segments) <= slice_size:
        rows = _rank_slice(db, site, request, model, vector, sort, limit, None)
    else:
        rows = []
        for offset in range(0, len(segments), slice_size):
            local = _rank_slice(
                db,
                site,
                request,
                model,
                vector,
                sort,
                limit,
                segments[offset : offset + slice_size],
            )
            rows = sorted([*rows, *local], key=lambda row: _rank_key(row, sort))[:limit]
    ids = [row["track_id"] for row in rows]
    appearance = {}
    if ids:
        appearance = dict(
            db.execute(
                text("""
            SELECT v.owner_id,v.embedding::text
            FROM archive_appearance_vectors v
            JOIN archive_model_versions m ON m.site_id=v.site_id AND m.id=v.model_id
            WHERE v.site_id=:site AND v.owner_id=ANY(:ids)
              AND m.fingerprint=:model AND m.preprocessing=:preprocessing
              AND m.dimensions=1280 AND m.metric='cosine'
        """),
                {
                    "site": site,
                    "ids": ids,
                    "model": appearance_model[0],
                    "preprocessing": appearance_model[1],
                },
            ).all()
        )
    return [
        {
            "track_id": row["track_id"],
            "track_key": row["local_key"],
            "observation_id": row["observation_id"],
            "media_id": row["media_id"],
            "camera": row["camera"],
            "observed_at": row["observed_at"],
            "revision_id": row["revision_id"],
            "recording_start": row["recording_start"],
            "recording_end": row["recording_end"],
            "similarity": float(row["similarity"]),
            "evidence": row["evidence"],
            "camera_id": row["camera_id"],
            "clock_revision": row["clock_revision"],
            "track_start": row["track_start"],
            "track_end": row["track_end"],
            "appearance_vector": (
                [
                    float(item)
                    for item in appearance[row["track_id"]].strip("[]").split(",")
                ]
                if row["track_id"] in appearance
                else None
            ),
        }
        for row in rows
    ]


@router.get("/search-requests/{request}/results/{media}/image")
def result_image(site: UUID, request: UUID, media: UUID, db: SessionDep):
    db.execute(
        text("""
        UPDATE archive_feature_work w SET last_accessed=clock_timestamp()
        FROM archive_request_work rw
        WHERE rw.site_id=:site AND rw.request_id=:request AND rw.work_id=w.id
          AND w.site_id=:site
          AND w.last_accessed < clock_timestamp() - interval '5 minutes'
    """),
        {"site": site, "request": request},
    )
    db.commit()
    locator = db.execute(
        text("""SELECT m.locator FROM archive_media m
        JOIN archive_observations o ON o.site_id=m.site_id AND o.id=m.observation_id
        JOIN archive_tracks t ON t.site_id=o.site_id AND t.id=o.track_id
        JOIN archive_feature_work tracking ON tracking.site_id=t.site_id
            AND tracking.id=t.work_id
        JOIN archive_segments seg ON seg.site_id=tracking.site_id
            AND seg.id=tracking.segment_id
        JOIN archive_revision_status current ON current.site_id=seg.site_id
            AND current.revision_id=seg.revision_id
            AND current.current_revision AND current.available
        JOIN archive_feature_work semantic ON semantic.site_id=seg.site_id
            AND semantic.segment_id=seg.id AND semantic.stage='semantic'
        JOIN archive_work_dependencies dependency ON dependency.site_id=semantic.site_id
            AND dependency.work_id=semantic.id
        JOIN archive_feature_work requested_tracking
            ON requested_tracking.site_id=dependency.site_id
            AND requested_tracking.id=dependency.prerequisite_work_id
            AND requested_tracking.id=tracking.id
        JOIN archive_request_work rw ON rw.site_id=semantic.site_id
            AND rw.work_id=semantic.id
        JOIN archive_processing_requests q
            ON q.site_id=rw.site_id AND q.id=rw.request_id
        JOIN archive_processing_plans p ON p.site_id=q.site_id AND p.id=q.plan_id
        WHERE m.site_id=:site AND m.id=:media AND rw.request_id=:request
          AND (NOT (p.scope ? 'indexed_work') OR (
            semantic.state='complete' AND tracking.state='complete'
            AND (p.scope->'indexed_work'->>semantic.id::text)::int=semantic.attempt
            AND (p.scope->'indexed_work'->>tracking.id::text)::int=tracking.attempt
            AND seg.starts_at + o.offset_us * interval '1 microsecond'
                >= (p.scope->>'starts_at')::timestamptz
            AND seg.starts_at + o.offset_us * interval '1 microsecond'
                < (p.scope->>'ends_at')::timestamptz
            AND EXISTS (
                SELECT 1 FROM archive_feature_work appearance
                JOIN archive_request_work arw ON arw.site_id=appearance.site_id
                    AND arw.work_id=appearance.id AND arw.request_id=q.id
                WHERE appearance.site_id=seg.site_id AND appearance.segment_id=seg.id
                  AND appearance.stage='appearance' AND appearance.state='complete'
                  AND (p.scope->'indexed_work'->>appearance.id::text)::int
                      =appearance.attempt
            )
          ))"""),
        {"site": site, "request": request, "media": media},
    ).scalar_one_or_none()
    if locator is None:
        raise HTTPException(404, "Unknown search evidence")
    try:
        path = media_path(locator, site)
    except ValueError as error:
        raise HTTPException(404, "Search evidence is unavailable") from error
    if not path.is_file():
        raise HTTPException(410, "Search evidence media has expired")
    return FileResponse(
        path, media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff"}
    )
