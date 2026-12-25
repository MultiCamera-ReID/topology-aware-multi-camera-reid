"""Index saved crops independently of immutable recording results."""

from uuid import UUID

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from app.api.images import infer
from app.api.runs import SessionDep, fetch, topology
from app.reid.semantic import MODEL, rank_candidates
from app.storage.ingest import paths
from app.topology.versions import CALIBRATED, ESTIMATED, MANUAL, SCOUT

router = APIRouter(prefix="/v1")


def enqueue(session, rid):
    params = dict(rid=str(rid), model=MODEL)
    created = session.scalar(
        text("""
        INSERT INTO semantic_jobs(run_id,model) VALUES (:rid,:model)
        ON CONFLICT DO NOTHING RETURNING run_id"""),
        params,
    )
    if created:
        session.execute(
            text("""
            INSERT INTO semantic_crops(run_id,model,track,frame,quality)
            SELECT i.run_id,:model,c->>'key',(c->>'frame')::integer,
                   COALESCE((c->>'quality')::real,0)
            FROM identities i, jsonb_array_elements(i.payload->'crops') c
            WHERE i.run_id=:rid ON CONFLICT DO NOTHING"""),
            params,
        )
    session.commit()


@router.get("/runs/{rid}/semantic")
def status(rid: UUID, session: SessionDep):
    fetch(session, rid, completed=True)
    row = (
        session.execute(
            text("""
        SELECT j.error,count(c.track) AS total,count(c.embedding) AS done
        FROM semantic_jobs j LEFT JOIN semantic_crops c USING(run_id,model)
        WHERE j.run_id=:rid AND j.model=:model GROUP BY j.error"""),
            dict(rid=str(rid), model=MODEL),
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


@router.post("/runs/{rid}/semantic/start")
def start(rid: UUID, session: SessionDep):
    fetch(session, rid, completed=True)
    enqueue(session, rid)
    session.execute(
        text("UPDATE semantic_jobs SET error=NULL WHERE run_id=:rid AND model=:model"),
        dict(rid=str(rid), model=MODEL),
    )
    session.commit()
    return status(rid, session)


@router.post("/semantic-worker/batch")
def batch(session: SessionDep):
    # Saved validation and completed uploads. Explicit start for other recordings.
    new = session.scalar(
        text("""
        SELECT id FROM runs r WHERE status='completed'
          AND payload->>'mode' IN ('saved','video')
          AND NOT EXISTS (SELECT 1 FROM semantic_jobs
                          WHERE run_id=r.id AND model=:model)
        ORDER BY created LIMIT 1"""),
        dict(model=MODEL),
    )
    if new:
        enqueue(session, new)
    rid = session.scalar(
        text("""
        SELECT j.run_id FROM semantic_jobs j JOIN runs r ON r.id=j.run_id
        WHERE j.model=:model AND j.error IS NULL AND EXISTS (
          SELECT 1 FROM semantic_crops c WHERE c.run_id=j.run_id AND c.model=j.model
          AND c.embedding IS NULL)
        ORDER BY (r.payload->>'mode'='saved') DESC,r.created LIMIT 1"""),
        dict(model=MODEL),
    )
    if not rid:
        return None
    root = paths(fetch(session, rid, completed=True))[0] / "crops"
    items = session.execute(
        text("""
        SELECT track,frame FROM semantic_crops WHERE run_id=:rid AND model=:model
        AND embedding IS NULL ORDER BY track,frame LIMIT 16"""),
        dict(rid=rid, model=MODEL),
    )
    return dict(
        rid=rid, model=MODEL, root=root.as_posix(), items=[list(r) for r in items]
    )


class Result(BaseModel):
    rid: UUID
    model: str
    failed: bool = False
    items: list[tuple[str, int, list[float]]] = Field(
        default_factory=list, max_length=16
    )


@router.post("/semantic-worker/save")
def save(body: Result, session: SessionDep):
    if body.model != MODEL:
        raise HTTPException(409, "Wrong semantic model")
    params = dict(rid=str(body.rid), model=MODEL)
    if body.failed:
        session.execute(
            text("""UPDATE semantic_jobs SET error='Check CLIP weights and saved crops.'
            WHERE run_id=:rid AND model=:model"""),
            params,
        )
    for track, frame, vec in body.items:
        if len(vec) != 512 or not np.isclose(np.linalg.norm(vec), 1, atol=1e-4):
            raise HTTPException(422, "Invalid semantic embedding")
        session.execute(
            text("""
            UPDATE semantic_crops SET embedding=CAST(:vector AS vector)
            WHERE run_id=:rid AND model=:model AND track=:track AND frame=:frame
            AND embedding IS NULL"""),
            dict(**params, track=track, frame=frame, vector=str(vec)),
        )
    session.commit()


class Anchor(BaseModel):
    camera: int = Field(ge=0, le=7)
    seconds: FiniteFloat


class Description(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    description: str = Field(min_length=1, max_length=300)
    anchor: Anchor | None = None
    image: dict[str, FiniteFloat] | None = Field(
        default=None, min_length=1, max_length=100000
    )
    image_run: UUID | None = None


def route_support(anchor, row, graph):
    """Only positive evidence from pinned SCOUT geometry, in travel direction."""
    meta = graph.get("graph", {})
    kind = meta.get("version", meta.get("config", {}).get("version"))
    if not anchor or kind not in (SCOUT, CALIBRATED, MANUAL, ESTIMATED):
        return False
    if row.start_us is None or row.end_us is None or row.camera == anchor.camera:
        return False
    start, end = row.start_us / 1e6, row.end_us / 1e6
    source, target = anchor.camera, row.camera
    if end < anchor.seconds:
        source, target = target, source
        gap = anchor.seconds - end
    else:
        gap = max(0, start - anchor.seconds)
    for edge in graph.get("edges", []):
        if (edge["source"], edge["target"]) != (source, target):
            continue
        if kind == ESTIMATED and edge.get("uncertainty") == "high":
            return False
        if not gap:
            return bool(edge.get("overlap"))
        bounds = edge.get("seconds")
        return bool(
            (edge.get("adjacent") or edge.get("overlap"))
            and bounds
            and bounds[0] <= gap <= bounds[-1]
        )
    return False


def rank_results(rows, body, graph):
    # Cosines from the two spaces have different distributions.
    semantic = {r.track: float(r.similarity) for r in rows}
    if not semantic:
        raise HTTPException(409, "No indexed crops for this recording.")
    image = body.image
    if image and (
        not image.keys() <= semantic.keys()
        or any(abs(v) > 1.0001 for v in image.values())
    ):
        raise HTTPException(422, "Image results do not match this recording.")
    threshold, ranking = rank_candidates(semantic, image)
    matches = {}
    for row in rows:
        key = row.track
        if key not in ranking:
            continue
        score, accepted = ranking[key]
        supported = route_support(body.anchor, row, graph)
        # Soft tie break only. No travel evidence can promote a rejected hit.
        matches[key] = dict(
            score=score,
            text=semantic[key],
            frame=row.frame,
            accepted=accepted,
            route=supported,
        )
    return dict(matches=matches, threshold=threshold)


def retrieve(session, rid, body, vector):
    if len(vector) != 512 or not np.isclose(np.linalg.norm(vector), 1, atol=1e-4):
        raise HTTPException(502, "Invalid CLIP response")
    rows = session.execute(
        text("""
        SELECT DISTINCT ON (c.track) c.track,c.frame,t.camera,t.start_us,t.end_us,
          1-(c.embedding <=> CAST(:query AS vector)) AS similarity
        FROM semantic_crops c JOIN tracklets t ON t.run_id=c.run_id AND t.key=c.track
        WHERE c.run_id=:rid AND c.model=:model AND c.embedding IS NOT NULL
        ORDER BY c.track,similarity DESC,c.quality DESC,c.frame
    """),
        dict(rid=str(rid), model=MODEL, query=str(vector)),
    ).all()
    graph = topology(rid, session) if body.anchor else {}
    return rank_results(rows, body, graph or {})


@router.post("/runs/{rid}/semantic/search")
async def search_description(rid: UUID, body: Description, session: SessionDep):
    row = await run_in_threadpool(fetch, session, rid, completed=True)
    if body.image and body.image_run != rid:
        raise HTTPException(409, "Image belongs to another recording.")
    if body.anchor and body.anchor.camera not in {
        s["camera"] for s in row.payload["sources"]
    }:
        raise HTTPException(422, "Unknown anchor camera")
    state = await run_in_threadpool(status, rid, session)
    if (
        not state
        or state["error"]
        or not state["total"]
        or state["done"] != state["total"]
    ):
        raise HTTPException(409, "Text index is not ready.")
    await run_in_threadpool(session.close)
    result = await infer(body.description.encode(), MODEL, "text")
    return await run_in_threadpool(retrieve, session, rid, body, result["vector"])
