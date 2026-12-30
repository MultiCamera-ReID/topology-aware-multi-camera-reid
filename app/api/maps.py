"""Immutable map revisions, raster-only previews and opt-in association reviews."""

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import BoundedSemaphore
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import and_, select, text
from starlette.concurrency import run_in_threadpool

from app.api.runs import SessionDep, fetch
from app.storage import legacy_run_schema as db
from app.topology.revisions import Hash, Revision, overlay, review
from app.topology.versions import decode

router = APIRouter(prefix="/v1/runs/{rid}/maps")
slots = BoundedSemaphore(2)


def raster(raw):
    if not slots.acquire(False):
        raise HTTPException(429, "Renderer busy")
    try:
        with tempfile.TemporaryDirectory() as cwd:
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(Path(__file__).resolve().parents[1] / "topology/raster.py"),
                ],
                cwd=cwd,
                env={"HOME": cwd},
                input=raw,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=9,
            )
        if (
            result.returncode
            or not result.stdout.startswith(b"\x89PNG")
            or len(result.stdout) > 8 << 20
        ):
            raise HTTPException(
                422, "Invalid or oversized plan. Use PNG, JPEG, PDF or simple SVG."
            )
        return result.stdout
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(422, "Floor plan rendering timed out") from exc
    finally:
        slots.release()


@router.post("/plan")
async def upload(rid: UUID, request: Request, session: SessionDep):
    fetch(session, rid, completed=True)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 6 << 20:
            raise HTTPException(413, "Maximum floor plan size is 6 MiB")
        raw.extend(chunk)
    png = await run_in_threadpool(raster, bytes(raw))
    key = hashlib.sha256(png).hexdigest()
    session.execute(
        text("INSERT INTO map_plans VALUES (:rid,:key,:png) ON CONFLICT DO NOTHING"),
        dict(rid=str(rid), key=key, png=png),
    )
    session.commit()
    return {"id": key}


@router.get("/plan/{key}")
def plan(rid: UUID, key: Hash, session: SessionDep):
    png = session.scalar(
        text("SELECT png FROM map_plans WHERE run_id=:rid AND id=:key"),
        dict(rid=str(rid), key=key),
    )
    if not png:
        raise HTTPException(404, "Unknown floor plan")
    return Response(
        bytes(png),
        media_type="image/png",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("")
def history(rid: UUID, session: SessionDep):
    fetch(session, rid, completed=True)
    return list(
        session.scalars(
            text(
                "SELECT payload FROM map_revisions WHERE run_id=:rid "
                "ORDER BY created DESC,id"
            ),
            dict(rid=str(rid)),
        )
    )


def revision(session, rid, key):
    data = session.scalar(
        text("SELECT payload FROM map_revisions WHERE run_id=:rid AND id=:key"),
        dict(rid=str(rid), key=key),
    )
    if not data:
        raise HTTPException(404, "Unknown map revision")
    return data


@router.post("")
def save(rid: UUID, body: Revision, session: SessionDep):
    row = fetch(session, rid, completed=True)
    if body.parent:
        revision(session, rid, body.parent)
    if body.plan:
        plan(rid, body.plan, session)
    try:
        data = body.snapshot(
            row.id, row.graph_id, [s["camera"] for s in row.payload["sources"]]
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    session.execute(
        text(
            "INSERT INTO map_revisions(run_id,id,payload) "
            "VALUES (:rid,:key,CAST(:data AS jsonb)) ON CONFLICT DO NOTHING"
        ),
        dict(rid=row.id, key=data["id"], data=json.dumps(data)),
    )
    session.commit()
    return data


@router.get("/{key}/result")
def result(rid: UUID, key: Hash, session: SessionDep):
    data = revision(session, rid, key)
    return session.scalar(
        text("SELECT payload FROM map_results WHERE run_id=:rid AND id=:key"),
        dict(rid=str(rid), key=data["scoring"]),
    )


@router.post("/{key}/associate")
def associate_revision(rid: UUID, key: Hash, session: SessionDep):
    row = fetch(session, rid, completed=True, lock=True)
    data = revision(session, rid, key)
    if not data["routes"]:
        raise HTTPException(409, "Layout only. Original association is unchanged.")
    cached = result(rid, key, session)
    if cached:
        return cached
    graph = decode(
        session.scalar(
            select(db.graphs.c.payload).where(db.graphs.c.id == row.graph_id)
        )
    )
    t, v = db.tracks.c, db.vectors.c
    rows = session.execute(
        select(t.key, t.camera, t.identity, t.start_us, t.end_us, v.embedding)
        .select_from(
            db.tracks.outerjoin(
                db.vectors, and_(t.run_id == v.run_id, t.key == v.track)
            )
        )
        .where(t.run_id == row.id)
        .limit(4001)
    ).all()
    if len(rows) > 4000:
        raise HTTPException(422, "Interactive review supports up to 4,000 tracks.")
    output = review(overlay(graph, data), rows, row.id, row.model_id)
    session.execute(
        text(
            "INSERT INTO map_results(run_id,id,payload) "
            "VALUES (:rid,:key,CAST(:data AS jsonb))"
        ),
        dict(rid=row.id, key=data["scoring"], data=json.dumps(output)),
    )
    session.commit()
    return output
