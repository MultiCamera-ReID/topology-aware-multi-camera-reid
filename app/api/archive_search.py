"""Execute confirmed archive searches and retrieve ranked person evidence."""

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from time import perf_counter
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from app.api.images import infer
from app.api.on_demand import (
    _existing_request,
    get_request,
    inspect_index_snapshot,
    require_archive_identity,
)
from app.api.registry import require_site
from app.api.runs import SessionDep
from app.api.search_photos import encode_crop, photo_revision, selected_photo
from app.api.search_plans import require_reviewed, search_features
from app.api.search_replay import restore_rows, save_references
from app.association.archive import associate_results
from app.association.policy import resolve_archive_policy
from app.core.archive_media import media_path
from app.reid.semantic import MODEL
from app.search.archive_ranking import DEPTH, checked_vector, fusion, ranking_info
from app.search.clothing_color import has_valid_hint, legacy_check, may_match, torso_matches
from app.search.garments import FAMILIES, GARMENTS, comparison_prompts
from app.storage.map_search import pinned_map, require_available, search_preference

_log = logging.getLogger("uvicorn.error")

router = APIRouter(prefix="/v2/sites/{site}", tags=["Archive search"])


@router.post("/search-plans/{plan}/submit", status_code=202)
def submit_search(
    site: UUID,
    plan: UUID,
    db: SessionDep,
    http: Request,
    idempotency_key: Annotated[
        str, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    ],
):
    params = {"site": site, "plan": plan, "key": idempotency_key}
    row = (
        db.execute(
            text("""SELECT scope,expires_at,topology_revision,interpretation
        FROM archive_processing_plans
        WHERE site_id=:site AND id=:plan AND (original_prompt IS NOT NULL
          OR interpretation->>'photo_revision' IS NOT NULL)
        FOR UPDATE"""),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Unknown prompt search plan")
    require_reviewed(row["interpretation"] or {})
    photo_revision(site, http, row["interpretation"] or {})
    existing = _existing_request(db, site, idempotency_key)
    if existing:
        if existing["plan_id"] != plan:
            raise HTTPException(409, "Idempotency key belongs to a different plan")
        return get_request(site, existing["id"], db)
    if row["expires_at"] <= datetime.now(UTC):
        raise HTTPException(410, "Search review expired. Update the proposal.")
    snapshot = row["scope"].get("indexed_work")
    if snapshot is None or row["scope"]["features"] != search_features(
        row["interpretation"] or {}, row["scope"]["features"]["appearance"]
    ):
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
        raise HTTPException(
            409,
            "The search map setting changed. Plan again and review the scope.",
        )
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
    if interpretation.get("appearance_phrase"):
        return "a person wearing " + interpretation["appearance_phrase"]
    attributes = interpretation.get("attributes") or {}
    details = [*attributes.get("colors", []), *attributes.get("clothing", [])]
    if details:
        return "a person wearing " + " ".join(details)
    return "a person"


async def query_vectors(
    site, http, parsed, photo, appearance_model, *, garment_vectors=None
):
    """Encode only the reviewed inputs and fail the whole query on a missing input."""
    image_vector = vector = None
    try:
        # Keep photo requests inside the local reverse proxy timeout.
        async with asyncio.timeout(50 if photo else None):
            if photo:
                crop = await run_in_threadpool(encode_crop, photo)
                encoded = await infer(
                    crop, appearance_model[0], "archive-appearance", request=http
                )
                if encoded.get("preprocessing") != appearance_model[1]:
                    raise HTTPException(
                        409, "Appearance preprocessing changed. Check the worker."
                    )
                image_vector = checked_vector(encoded, 1280)
                photo_revision(site, http, parsed)
            if parsed.get("input_mode") != "image":
                prompts = (
                    comparison_prompts(
                        parsed.get("upper_color"), parsed.get("garment_check")
                    )
                    if garment_vectors is not None and not photo
                    else []
                )
                query = await infer(
                    query_description(parsed).encode(),
                    MODEL,
                    "text",
                    archive_query=True,
                    request=http,
                    **({"comparisons": prompts} if prompts else {}),
                )
                vector = checked_vector(query, 512)
                if prompts:
                    batch = query.get("comparisons")
                    if not isinstance(batch, dict) or set(batch) != set(prompts):
                        raise HTTPException(
                            503, "Update the search worker to compare clothing."
                        )
                    garment_vectors.update(
                        {
                            item: checked_vector({"vector": batch[prompt]}, 512)
                            for item, prompt in zip(GARMENTS, prompts, strict=True)
                        }
                    )
    except TimeoutError as error:
        raise HTTPException(
            503,
            "Search encoding took too long. "
            "Wait for the worker to finish loading models and retry.",
        ) from error
    return vector, image_vector


@router.get("/search-requests/{request}/results")
async def search_results(site: UUID, request: UUID, db: SessionDep, http: Request):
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
            text("""SELECT q.result_refs,q.review_expires_at,p.original_prompt,
          p.interpretation,p.scope,
          p.topology_revision
        FROM archive_processing_requests q
        JOIN archive_processing_plans p ON p.site_id=q.site_id AND p.id=q.plan_id
        WHERE q.site_id=:site AND q.id=:request"""),
            {"site": site, "request": request},
        )
        .mappings()
        .one_or_none()
    )
    if plan is None or not (
        plan["original_prompt"] or (plan["interpretation"] or {}).get("photo_revision")
    ):
        raise HTTPException(404, "Unknown archive search request")
    parsed = plan["interpretation"] or {}
    mode = parsed.get("input_mode", "text")
    replay = plan["review_expires_at"] is not None
    photo = None
    if replay:
        if (
            plan["review_expires_at"] <= datetime.now(UTC)
            or plan["result_refs"] is None
        ):
            raise HTTPException(410, "Saved review expired. Start a new search.")
    else:
        photo = selected_photo(site, http, parsed)
        if mode not in {"text", "image", "combined"} or (mode != "text") != bool(photo):
            raise HTTPException(409, "Review the search inputs again.")
        if status["indexed_only"] and plan["scope"]["features"] != search_features(
            parsed, plan["scope"]["features"]["appearance"]
        ):
            raise HTTPException(
                409, "Search configuration changed. Review a new search."
            )
    appearance_model = require_archive_identity(
        plan["scope"]["features"].get("appearance", "")
    )
    try:
        policy = resolve_archive_policy(appearance_model[0])
    except (OSError, ValueError) as exc:
        raise HTTPException(
            503, "Appearance threshold policy unavailable or invalid."
        ) from exc
    sort = plan["interpretation"].get("sort", "relevance")
    if sort not in {"relevance", "earliest", "latest"}:
        sort = "relevance"
    limit = plan["interpretation"].get("limit", 20)
    if type(limit) is not int or not 1 <= limit <= 100:
        limit = 20
    if replay:
        restored = await run_in_threadpool(
            restore_rows, db, site, request, plan["result_refs"]
        )
        rows = await run_in_threadpool(
            hydrate,
            db,
            site,
            restored,
            appearance_model,
            mode != "text",
            mode == "combined",
        )
    else:
        await run_in_threadpool(db.close)
        encoding_start = perf_counter()
        garment_vectors = {}
        vector, image_vector = await query_vectors(
            site, http, parsed, photo, appearance_model, garment_vectors=garment_vectors
        )
        _log.info(
            "Search query encoding including pickup ms=%.1f",
            (perf_counter() - encoding_start) * 1000,
        )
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
            appearance_model,
            image_vector=image_vector,
            upper_color=parsed.get("upper_color"),
            garment=parsed.get("garment_check"),
            garment_vectors=garment_vectors,
        )
        if photo:
            photo_revision(site, http, parsed)
        if status["indexed_only"]:
            latest = await run_in_threadpool(get_request, site, request, db)
            if latest["index_changed"]:
                raise HTTPException(
                    409, "Indexed evidence changed. Review the search again."
                )

    if replay:
        latest = await run_in_threadpool(get_request, site, request, db)
        if latest["index_changed"]:
            raise HTTPException(
                409, "Indexed evidence changed. Review the search again."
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
    allowed = db.info.get("operator_cameras")
    if allowed is not None:
        from app.api.access import visible_edges

        camera_ids = list(map(str, allowed))
        topology_edges = visible_edges(topology_edges, allowed)
        if any(str(row["camera_id"]) not in camera_ids for row in rows):
            raise HTTPException(403, "Review the assigned cameras again")
    rows, association = associate_results(
        rows,
        camera_ids,
        topology_edges,
        plan["topology_revision"] or 0,
        request,
        encoder=f"{appearance_model[0]}:{appearance_model[1]}",
        policy=policy,
    )
    if not replay and status["indexed_only"]:
        await run_in_threadpool(save_references, db, site, request, rows)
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
        "appearance_policy": policy.identity,
        "auto_link_enabled": policy.auto_link_enabled,
        "review_only": not policy.auto_link_enabled,
        "input_mode": mode,
        "saved_review": replay,
        "upper_color": parsed.get("upper_color"),
        "garment_check": parsed.get("garment_check"),
        **(parsed.get("retrieval") or ranking_info(mode)),
    }


def _rank_slice(
    db, site, request, model, vector, sort, limit, segment_ids, *, appearance=None
):
    """Only fixed internal SQL fragments vary between the two vector spaces."""
    source = "archive_appearance_vectors" if appearance else "archive_semantic_vectors"
    owner = "t.id" if appearance else "m.id"
    # An absent compatible appearance descriptor is different from an empty frame.
    join = "LEFT JOIN" if appearance else "JOIN"
    rows = (
        db.execute(
            text(f"""WITH ranked AS (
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
            JOIN archive_feature_work feature ON feature.site_id=rw.site_id
                AND feature.id=rw.work_id AND feature.stage=:stage
                AND feature.state='complete'
            JOIN archive_work_dependencies dependency
                ON dependency.site_id=feature.site_id
                AND dependency.work_id=feature.id
            JOIN archive_segments seg ON seg.site_id=feature.site_id
                AND seg.id=feature.segment_id
            JOIN archive_feature_work tracking ON tracking.site_id=seg.site_id
                AND tracking.id=dependency.prerequisite_work_id
                AND tracking.segment_id=seg.id AND tracking.stage='tracking'
                AND tracking.state='complete'
            JOIN archive_tracks t ON t.site_id=tracking.site_id
                AND t.work_id=tracking.id
            JOIN archive_observations o ON o.site_id=t.site_id AND o.track_id=t.id
            JOIN archive_media m ON m.site_id=o.site_id AND m.observation_id=o.id
            {join} (
                SELECT v.site_id, v.owner_id, v.embedding
                FROM {source} v
                JOIN archive_model_versions mv ON mv.site_id=v.site_id
                    AND mv.id=v.model_id AND mv.fingerprint=:model
                    AND mv.metric='cosine' AND mv.dimensions=:dimensions
                    AND mv.preprocessing=:preprocessing
            ) sv ON sv.site_id=m.site_id AND sv.owner_id={owner}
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
                  (p.scope->'indexed_work'->>feature.id::text)::int=feature.attempt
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
        SELECT track_id,local_key,observation_id,media_id,locator,camera,camera_id,
               clock_revision,track_start,track_end,
               observed_at,similarity,evidence,revision_id,recording_start,recording_end
        FROM ranked
        ORDER BY (similarity IS NULL) DESC,
                 similarity DESC,observed_at,track_id
        LIMIT :limit"""),
            {
                "site": site,
                "request": request,
                "model": appearance[0] if appearance else model,
                "stage": "appearance" if appearance else "semantic",
                "dimensions": 1280 if appearance else 512,
                "preprocessing": appearance[1]
                if appearance
                else "clip-vit-b16-rgb-pad224-v1",
                "vector": str(vector),
                "limit": limit,
                "segment_ids": segment_ids,
            },
        )
        .mappings()
        .all()
    )
    if rows and rows[0]["similarity"] is None:
        raise HTTPException(409, "Missing compatible vectors. Check the search index.")
    return rows


def _rank_key(row, sort):
    when = row["observed_at"].timestamp()
    primary = when if sort == "earliest" else -when if sort == "latest" else 0
    return primary, -float(row["similarity"]), when, row["track_id"]


def _near_best(rows):
    return [
        row
        for row in rows
        if float(row["similarity"]) >= float(rows[0]["similarity"]) - 0.05
    ]


# Share a bounded number of reads across requests on mounted media.
_crop_reads = ThreadPoolExecutor(max_workers=16, thread_name_prefix="shirt-color")


def _visible_color(site, row, color):
    hint = has_valid_hint(row)
    if hint is not None:
        return color in hint and torso_matches(site, row["locator"], color)
    if not row.get("media_id"):
        return may_match(site, row, color) and torso_matches(
            site, row["locator"], color
        )
    matched, live = legacy_check(site, row["media_id"], row["locator"], color)
    if not matched:
        return False
    return True if live else torso_matches(site, row["locator"], color)


def _garment_candidates(db, site, model, rows, garment, vectors):
    """Compare the same media as the ranked list, keeping original order and scores."""
    if not rows:
        return []
    family = next(group for group in FAMILIES if garment in group)
    # The names and parameter indexes come only from the fixed vocabulary.
    params = {"ids": [row["media_id"] for row in rows], "site": site, "model": model}
    wanted, other = [], []
    for i, item in enumerate(GARMENTS):
        params[f"v{i}"] = str(vectors[item])
        target = wanted if item in family else other
        target.append(f"(v.embedding <=> CAST(:v{i} AS vector))")
    statement = text(f"""
        SELECT v.owner_id FROM archive_semantic_vectors v
        JOIN archive_model_versions m ON m.site_id=v.site_id AND m.id=v.model_id
        WHERE v.site_id=:site AND v.owner_id=ANY(:ids)
          AND m.fingerprint=:model AND m.metric='cosine' AND m.dimensions=512
          AND m.preprocessing='clip-vit-b16-rgb-pad224-v1'
          AND LEAST({",".join(wanted)}) <= LEAST({",".join(other)})
    """)
    accepted = set(db.scalars(statement, params))
    return [row for row in rows if row["media_id"] in accepted]


def retrieve(
    db,
    site,
    request,
    model,
    vector,
    sort,
    limit,
    appearance_model,
    *,
    slice_size=2048,
    image_vector=None,
    upper_color=None,
    garment=None,
    garment_vectors=None,
):
    segments = db.scalars(
        text("""
        SELECT DISTINCT w.segment_id
        FROM archive_request_work rw
        JOIN archive_feature_work w ON w.site_id=rw.site_id AND w.id=rw.work_id
        WHERE rw.site_id=:site AND rw.request_id=:request AND w.stage='tracking'
        ORDER BY w.segment_id
    """),
        {"site": site, "request": request},
    ).all()
    mixed = image_vector is not None and vector is not None
    chronological = sort in {"earliest", "latest"}
    depth = DEPTH if mixed or chronological or upper_color else limit

    def candidates(query, appearance=None):
        # Each track belongs to one segment. Merge the per-slice top K globally.
        if len(segments) <= slice_size:
            return _rank_slice(
                db,
                site,
                request,
                model,
                query,
                "relevance",
                depth,
                None,
                appearance=appearance,
            )
        best = []
        for offset in range(0, len(segments), slice_size):
            local = _rank_slice(
                db,
                site,
                request,
                model,
                query,
                "relevance",
                depth,
                segments[offset : offset + slice_size],
                appearance=appearance,
            )
            best = sorted([*best, *local], key=lambda row: _rank_key(row, "relevance"))[
                :depth
            ]
        return best

    ranking_start = perf_counter()
    rows = candidates(vector) if vector is not None else []
    ranked_at = perf_counter()
    if upper_color and image_vector is None:
        if garment and garment_vectors:
            rows = _garment_candidates(db, site, model, rows, garment, garment_vectors)
        # Inspect only the bounded global shortlist, before limiting or time sorting.
        visible = []
        target = len(rows) if chronological else min(len(rows), limit)
        window = max(32, min(len(rows), limit))
        futures = [_crop_reads.submit(_visible_color, site, row, upper_color) for row in rows[:target]]
        submitted = len(futures)
        saw_miss = False
        for index, future in enumerate(futures):
            if saw_miss or chronological:
                limit_in_flight = index + window
                while submitted < len(rows) and submitted < limit_in_flight:
                    futures.append(
                        _crop_reads.submit(
                            _visible_color, site, rows[submitted], upper_color
                        )
                    )
                    submitted += 1
            if future.result():
                visible.append(rows[index])
                if not chronological and len(visible) >= limit:
                    for remaining in futures[index + 1 :]:
                        remaining.cancel()
                    break
            else:
                saw_miss = True
                limit_in_flight = index + 1 + window
                while submitted < len(rows) and submitted < limit_in_flight:
                    futures.append(
                        _crop_reads.submit(
                            _visible_color, site, rows[submitted], upper_color
                        )
                    )
                    submitted += 1
        rows = visible
        _log.info(
            "Search text shortlist_ms=%.1f crop_filter_ms=%.1f visible=%d",
            (ranked_at - ranking_start) * 1000,
            (perf_counter() - ranked_at) * 1000,
            len(visible),
        )
    if image_vector is not None:
        visual = candidates(image_vector, appearance_model)
        if mixed and bool(rows) != bool(visual):
            raise HTTPException(
                409,
                "One index has no matches. Check indexing or choose one input.",
            )
        if mixed and chronological:
            visual = _near_best(visual)
            rows = _near_best(rows)
        rows = fusion(visual, rows, "relevance", depth) if mixed else visual
    if chronological and rows:
        # Relative shortlist, not an absolute identity or detection threshold.
        best = float(rows[0]["similarity"])
        floor = best * 0.8 if mixed else best - 0.05
        matches = [row for row in rows if float(row["similarity"]) >= floor]
        rows = sorted(matches, key=lambda row: _rank_key(row, sort))[:limit]
    else:
        rows = rows[:limit]
    return hydrate(db, site, rows, appearance_model, image_vector is not None, mixed)


def hydrate(db, site, rows, appearance_model, needs_image, mixed):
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
    if needs_image and len(appearance) != len(ids):
        raise HTTPException(409, "Appearance evidence changed. Review the index.")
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
            **({"ranks": row["ranks"]} if mixed else {}),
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
        JOIN archive_feature_work feature ON feature.site_id=seg.site_id
            AND feature.segment_id=seg.id
        JOIN archive_work_dependencies dependency ON dependency.site_id=feature.site_id
            AND dependency.work_id=feature.id
        JOIN archive_feature_work requested_tracking
            ON requested_tracking.site_id=dependency.site_id
            AND requested_tracking.id=dependency.prerequisite_work_id
            AND requested_tracking.id=tracking.id
        JOIN archive_request_work rw ON rw.site_id=feature.site_id
            AND rw.work_id=feature.id
        JOIN archive_processing_requests q
            ON q.site_id=rw.site_id AND q.id=rw.request_id
        JOIN archive_processing_plans p ON p.site_id=q.site_id AND p.id=q.plan_id
        WHERE m.site_id=:site AND m.id=:media AND rw.request_id=:request
          AND ((q.review_expires_at IS NULL
                AND p.interpretation->>'photo_revision' IS NULL)
            OR (q.review_expires_at > now()
            AND EXISTS (SELECT 1 FROM jsonb_array_elements(q.result_refs) ref
                        WHERE ref->>'media'=m.id::text)))
          AND feature.stage=CASE WHEN p.interpretation->>'input_mode'='image'
              THEN 'appearance' ELSE 'semantic' END
          AND (NOT (p.scope ? 'indexed_work') OR (
            feature.state='complete' AND tracking.state='complete'
            AND (p.scope->'indexed_work'->>feature.id::text)::int=feature.attempt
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
