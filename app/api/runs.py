"""Local v1 run and retrieval API."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

import numpy as np
import psycopg
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import insert, select, update
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.contracts import (
    Claim,
    History,
    Hit,
    Job,
    Lease,
    Progress,
    Registration,
    Search,
)
from app.reid import registry
from app.storage import legacy_run_schema as db
from app.storage.database import get_db_session
from app.storage.ingest import ensure, fingerprint, ingest, paths
from app.storage.recordings import bind_run

router = APIRouter(prefix="/v1")
REPLAY = Path("artifacts/replay")
SessionDep = Annotated[Session, Depends(get_db_session)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
TTL = timedelta(minutes=5)
STAGES = ("tracking", "association", "evaluation")


def fetch(session, rid, lock=False, completed=False):
    query = select(db.runs).where(db.runs.c.id == str(rid))
    row = session.execute(query.with_for_update() if lock else query).first()
    if not row:
        raise HTTPException(404, "Run not found")
    if completed and row.status != "completed":
        raise HTTPException(409, "Run is not complete")
    return row


def public(row):
    return Job(**{k: getattr(row, k) for k in Job.model_fields})


def change(session, row, **values):
    updated = session.execute(
        update(db.runs)
        .where(db.runs.c.id == row.id)
        .values(**values)
        .returning(db.runs)
    ).one()
    session.commit()
    return public(updated)


@router.get("/ready")
def ready(session: SessionDep):
    session.execute(select(db.vectors.c.model_id).limit(0))
    return {"status": "ready"}


@router.post("/runs")
def register(
    request: Registration,
    session: SessionDep,
    key: Annotated[
        str, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    ],
) -> Job:
    if key.startswith("upload-"):
        raise HTTPException(422, "Reserved session key")
    if request.sources[0].sha256 and not request.parent_id:
        raise HTTPException(422, "Start an uploaded recording from its saved session")
    return register_job(request, session, key)


def register_job(request, session, key, recording=None):
    payload = request.model_dump()
    for source in payload["sources"]:
        if source["frames"] is None:
            del source["frames"], source["sha256"]
    for field in ("encoder_id", "parent_id", "graph_id"):
        if payload[field] is None:
            del payload[field]
    if request.graph_id:
        from app.topology.versions import registered

        try:
            pinned = registered(request.graph_id)
            if set(pinned) != {s.camera for s in request.sources}:
                raise ValueError("Wrong cameras")
        except (ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
            raise HTTPException(422, "Unknown or incompatible video graph") from exc
    if request.encoder_id:
        try:
            registry.resolve(request.encoder_id)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise HTTPException(422, "Unknown or invalid encoder") from exc
    if request.parent_id:
        parent = fetch(session, request.parent_id, completed=True)
        if (
            parent.payload.get("parent_id")
            or request.graph_id != parent.payload.get("graph_id")
            or any(payload[k] != parent.payload[k] for k in ("sources", "start", "end"))
            or request.mode
            != ("video" if parent.payload["mode"] == "video" else "scout")
        ):
            raise HTTPException(422, "Use an original run with identical inputs")
    created = session.scalar(
        upsert(db.runs)
        .values(
            id=str(uuid4()),
            request_key=key,
            payload=payload,
            status="pending",
            checkpoint={},
        )
        .on_conflict_do_nothing(index_elements=["request_key"])
        .returning(db.runs.c.id)
    )
    row = session.execute(select(db.runs).where(db.runs.c.request_key == key)).one()
    if row.payload != payload:
        raise HTTPException(
            409, "Idempotency key already registered with different inputs"
        )
    if created:
        if recording:
            from app.storage.recordings import bindings

            session.execute(
                insert(bindings).values(
                    run_id=created, session_id=recording.id, revision=recording.revision
                )
            )
        else:
            bind_run(session, created, payload)
        for source, fields in zip(request.sources, payload["sources"], strict=True):
            info = dict(
                dataset="video" if request.mode == "video" else "scout",
                sequence=1,
                **fields,
            )
            sid = fingerprint(info)
            ensure(session, db.sources, sid, info)
            session.execute(
                insert(db.videos).values(
                    run_id=created, camera=source.camera, source_id=sid
                )
            )
    session.commit()
    return public(row)


@router.get("/runs")
def listing(session: SessionDep, limit: Limit = 20, offset: Offset = 0) -> list[Job]:
    return [
        public(r)
        for r in session.execute(
            select(db.runs)
            .order_by(db.runs.c.created.desc(), db.runs.c.id)
            .limit(limit)
            .offset(offset)
        )
    ]


@router.get("/runs/{rid}")
def status(rid: UUID, session: SessionDep) -> Job:
    return public(fetch(session, rid))


@router.post("/runs/{rid}/claim")
def claim(rid: UUID, body: Claim, session: SessionDep) -> Job:
    row = fetch(session, rid, lock=True)
    if body.queued and (
        row.status == "failed"
        or not row.request_key.startswith("upload-")
        or not row.payload["sources"][0].get("sha256")
    ):
        raise HTTPException(409, "Job is no longer queued")
    now = datetime.now(UTC)
    if row.status == "completed":
        return public(row)
    if row.status == "running" and row.expires > now:
        if row.lease == str(body.token):
            return public(row)
        raise HTTPException(409, "Worker lease is active")
    if row.lease == str(body.token):
        raise HTTPException(409, "Use a fresh token after interruption")
    return change(
        session,
        row,
        status="running",
        attempt=row.attempt + 1,
        error=None,
        lease=str(body.token),
        expires=now + TTL,
    )


def owner(row, body):
    if (
        row.status != "running"
        or row.lease != str(body.token)
        or row.expires <= datetime.now(UTC)
    ):
        raise HTTPException(409, "Worker lease invalid or expired")


@router.post("/runs/{rid}/progress")
def progress(rid: UUID, body: Progress, session: SessionDep) -> Job:
    row = fetch(session, rid, lock=True)
    if (
        row.status == "failed"
        and body.error == row.error
        and row.lease == str(body.token)
    ):
        return public(row)
    owner(row, body)
    if body.error:
        return change(session, row, status="failed", error=body.error, expires=None)
    checkpoints = row.checkpoint.copy()
    if body.stage and body.stage not in checkpoints:
        if body.stage != STAGES[len(checkpoints)]:
            raise HTTPException(409, "Out of order checkpoint")
        checkpoints[body.stage] = row.attempt
    return change(session, row, checkpoint=checkpoints, expires=datetime.now(UTC) + TTL)


@router.post("/runs/{rid}/ingest")
def finish(rid: UUID, body: Lease, session: SessionDep) -> Job:
    row = fetch(session, rid, lock=True)
    if row.status == "completed":
        return public(row)
    owner(row, body)
    if set(row.checkpoint) != set(STAGES):
        raise HTTPException(409, "Missing checkpoints")
    try:
        ingest(session, row)
        return change(session, row, status="completed", expires=None, lease=None)
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        OSError,
        SQLAlchemyError,
        psycopg.Error,
    ) as exc:
        session.rollback()
        current = fetch(session, rid, lock=True)
        if current.lease == str(body.token) and current.status == "running":
            change(
                session,
                current,
                status="failed",
                checkpoint={},
                expires=None,
                error="Ingestion failed. Check artifacts and database logs.",
            )
        raise HTTPException(422, "Ingestion failed and was rolled back") from exc


@router.get("/runs/{rid}/tracks")
def tracks(
    rid: UUID,
    session: SessionDep,
    limit: Limit = 50,
    offset: Offset = 0,
    camera: Annotated[int | None, Query(ge=0, le=7)] = None,
    indexed: bool = False,
) -> list[dict]:
    row = fetch(session, rid, completed=True)
    t = db.tracks.c
    query = select(db.tracks).where(t.run_id == row.id)
    if indexed:
        v = db.vectors.c
        query = query.join(db.vectors, (v.run_id == t.run_id) & (v.track == t.key))
    if camera is not None:
        query = query.where(t.camera == camera)
    return [
        dict(x)
        for x in session.execute(
            query.order_by(t.start_us, t.key).limit(limit).offset(offset)
        ).mappings()
    ]


@router.post("/runs/{rid}/search")
def search(rid: UUID, body: Search, session: SessionDep) -> list[Hit]:
    row = fetch(session, rid, completed=True)
    if row.model_id != body.model_id:
        raise HTTPException(409, "Incompatible model")
    cameras = {s["camera"] for s in row.payload["sources"]}
    exclude = set(body.exclude)
    if not exclude <= cameras:
        raise HTTPException(422, "Unknown camera")
    v, t = db.vectors.c, db.tracks.c
    joined = db.vectors.join(db.tracks)
    if body.track:
        found = session.execute(
            select(v.embedding, t.camera)
            .select_from(joined)
            .where(v.run_id == row.id, v.track == body.track)
        ).first()
        if not found:
            raise HTTPException(404, "No descriptor for this track")
        query = found.embedding
        exclude.add(found.camera)
    else:
        vector = np.asarray(body.vector)
        query = vector / np.linalg.norm(vector)
    distance = v.embedding.cosine_distance(query)
    stmt = (
        select(v.track, t.camera, t.identity, (1 - distance).label("cosine"))
        .select_from(joined)
        .where(
            v.run_id == row.id, v.model_id == body.model_id, t.camera.not_in(exclude)
        )
        .order_by(distance, v.track)
        .limit(body.limit)
    )
    return [Hit(**x) for x in session.execute(stmt).mappings()]


@router.get("/runs/{rid}/identities/{identity}")
def history(rid: UUID, identity: str, session: SessionDep) -> History:
    row = fetch(session, rid, completed=True)
    t = db.identities.c
    item = session.scalar(select(t.payload).where(t.run_id == row.id, t.id == identity))
    if item is None:
        raise HTTPException(404, "Identity not found")
    return History(**item)


def person_observations(run, identity):
    t, o = db.tracks.c, db.observations.c
    return (
        select(t.key, t.camera, t.exclusion, o.payload)
        .select_from(db.observations.join(db.tracks))
        .where(o.run_id == run, t.identity == identity)
    )


def observation_rows(rows, identity):
    return [
        dict(track=k, camera=c, identity=identity, exclusion=e, **obs)
        for k, c, e, obs in rows
    ]


@router.get("/runs/{rid}/identities/{identity}/detections")
def detections(
    rid: UUID, identity: str, session: SessionDep, offset: Offset = 0, limit: Limit = 24
):
    run = fetch(session, rid, completed=True)
    o = db.observations.c
    query = person_observations(run.id, identity).order_by(
        o.timestamp_us.nulls_last(), o.frame, o.track
    )
    rows = session.execute(query.offset(offset).limit(limit + 1)).all()
    return dict(items=observation_rows(rows[:limit], identity), more=len(rows) > limit)


@router.get("/runs/{rid}/identities/{identity}/window")
def sighting_window(
    rid: UUID, identity: str, track: str, session: SessionDep, frame: int | None = None
):
    run = fetch(session, rid, completed=True)
    o = db.observations.c
    query = person_observations(run.id, identity).where(o.track == track)
    target = query.order_by(o.frame)
    if frame is not None:
        target = target.where(o.frame == frame)
    selected = session.execute(target.limit(1)).first()
    if not selected:
        raise HTTPException(404, "Detection unavailable")
    frame = selected.payload["frame"]
    before = session.execute(
        query.where(o.frame < frame).order_by(o.frame.desc()).limit(60)
    ).all()
    after = session.execute(
        query.where(o.frame >= frame).order_by(o.frame).limit(121)
    ).all()
    return dict(frame=frame, items=observation_rows(before[::-1] + after, identity))


@router.get("/runs/{rid}/topology")
def topology(rid: UUID, session: SessionDep) -> dict:
    row = fetch(session, rid, completed=True)
    return session.scalar(
        select(db.graphs.c.payload).where(db.graphs.c.id == row.graph_id)
    )


@router.get("/runs/{rid}/evaluation")
def evaluation(rid: UUID, session: SessionDep) -> dict:
    row = fetch(session, rid, completed=True)
    t = db.evaluations.c
    return dict(
        session.execute(select(t.kind, t.payload).where(t.run_id == row.id)).all()
    )


@router.get("/runs/{rid}/observations")
def observations(
    rid: UUID, session: SessionDep, track: str, limit: Limit = 50, offset: Offset = 0
) -> list[dict]:
    row = fetch(session, rid, completed=True)
    t = db.observations.c
    return list(
        session.scalars(
            select(t.payload)
            .where(t.run_id == row.id, t.track == track)
            .order_by(t.frame)
            .offset(offset)
            .limit(limit)
        )
    )


@router.get("/runs/{rid}/decisions")
def decisions(
    rid: UUID, session: SessionDep, track: str, limit: Limit = 50, offset: Offset = 0
) -> list[dict]:
    row = fetch(session, rid, completed=True)
    t = db.decisions.c
    return list(
        session.scalars(
            select(t.payload)
            .where(t.run_id == row.id, (t.left_key == track) | (t.right_key == track))
            .order_by(t.left_key, t.right_key)
            .offset(offset)
            .limit(limit)
        )
    )


@router.get("/runs/{rid}/crops/{track}/{frame}")
def crop(rid: UUID, track: str, frame: int, session: SessionDep):
    row = fetch(session, rid, completed=True)
    t = db.tracks.c
    identity = session.scalar(
        select(t.identity).where(t.run_id == row.id, t.key == track)
    )
    if identity is not None:
        journey = history(rid, identity, session)
        root = (paths(row)[0] / "crops").resolve()
        for item in journey.crops:
            if item["key"] == track and item["frame"] == frame:
                path = (root / f"{track}-{frame}.png").resolve()
                if path.parent == root and path.is_file():
                    return FileResponse(
                        path,
                        media_type="image/png",
                        headers={"Cache-Control": "no-store"},
                    )
    raise HTTPException(404, "Crop not found")


@router.get("/models")
def models():
    base = registry.resolve()
    result = {registry.fingerprint(base): base}
    for path in registry.STORE.glob("*/model.json"):
        try:
            result[path.parent.name] = registry.resolve(path.parent.name)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return result


@router.get("/runs/{rid}/comparison")
def comparison(rid: UUID, session: SessionDep):
    row = fetch(session, rid, completed=True)
    if not row.payload.get("parent_id"):
        raise HTTPException(409, "Expected a re-encoded run")
    parent = fetch(session, row.payload["parent_id"], completed=True)

    def summary(run):
        data = evaluation(UUID(run.id), session)
        return dict(
            run_id=run.id,
            model_id=run.model_id,
            identity=data.get("identity"),
            association=data["association"],
            descriptors=data["verification"]["descriptors"],
        )

    original, candidate = summary(parent), summary(row)
    delta = {}
    if original["identity"] and candidate["identity"]:
        for metric in (
            "precision",
            "recall",
            "f1",
            "assignment_f1",
            "false_merges",
            "splits",
        ):
            a, b = (
                v["identity"]["combined"].get(metric) for v in (original, candidate)
            )
            if a is not None and b is not None:
                delta[metric] = b - a
    return dict(
        original=original,
        candidate=candidate,
        graph_id=row.graph_id,
        combined_delta=delta,
    )


def preview_clock(row):
    if row.payload["mode"] == "video":
        return {}
    try:
        clock = json.loads((REPLAY / "clock.json").read_bytes())
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "SCOUT preview clock unavailable") from exc
    return clock


@router.get("/runs/{rid}/previews")
def previews(rid: UUID, session: SessionDep) -> list[dict]:
    row = fetch(session, rid, completed=True)
    start, end = row.payload["start"], row.payload["end"]
    cameras = {str(s["camera"]) for s in row.payload["sources"]}
    return sorted(
        [
            dict(frame=int(key), times={c: times[c] for c in cameras & times.keys()})
            for key, times in preview_clock(row).items()
            if key.isdecimal() and 7800 <= int(key) < 9600 and start <= int(key) < end
        ],
        key=lambda point: point["frame"],
    )


@router.get("/runs/{rid}/previews/{frame}/{camera}")
def preview(rid: UUID, frame: int, camera: int, session: SessionDep):
    row = fetch(session, rid, completed=True)
    if (
        not 7800 <= frame < 9600
        or not row.payload["start"] <= frame < row.payload["end"]
        or camera not in {s["camera"] for s in row.payload["sources"]}
        or str(camera) not in preview_clock(row).get(str(frame), {})
    ):
        raise HTTPException(404, "Preview outside run")
    root = (REPLAY / "frames").resolve()
    path = (root / f"{frame}-{camera}.jpg").resolve()
    if path.parent != root or not path.is_file():
        raise HTTPException(404, "Missing recorded preview")
    return FileResponse(
        path, media_type="image/jpeg", headers={"Cache-Control": "no-store"}
    )


@router.get("/runs/{rid}/people")
def people(rid: UUID, session: SessionDep) -> dict:
    """Resolve aliases once across all tracks of an immutable completed run."""
    row = fetch(session, rid, completed=True)
    t = db.tracks.c
    tracks = session.execute(
        select(t.key, t.camera, t.identity)
        .where(t.run_id == row.id)
        .order_by(t.identity, t.key)
    ).all()
    identities = sorted({track.identity for track in tracks})
    aliases = {}
    used = set()
    for identity in identities:
        # The association engine persists the group number as -gNNNNNN.
        suffix = identity.rpartition("-g")[2]
        if suffix.isdecimal() and int(suffix) > 0 and int(suffix) not in used:
            aliases[identity] = int(suffix)
            used.add(int(suffix))
    number = 1
    for identity in identities:
        if identity not in aliases:
            while number in used:
                number += 1
            aliases[identity] = number
            number += 1
    return {
        key: dict(camera=camera, number=aliases[identity])
        for key, camera, identity in tracks
    }


@router.get("/runs/{rid}/frame/{frame}")
def frame_tracks(rid: UUID, frame: int, session: SessionDep) -> list[dict]:
    row = fetch(session, rid, completed=True)
    if not row.payload["start"] <= frame < row.payload["end"]:
        raise HTTPException(404, "Frame outside run")
    t, o = db.tracks.c, db.observations.c
    query = (
        select(t.key, t.identity, t.camera, t.exclusion, o.payload)
        .select_from(db.observations.join(db.tracks))
        .where(o.run_id == row.id, o.frame == frame)
        .order_by(t.camera, t.key)
    )
    return [
        dict(track=k, identity=i, camera=c, exclusion=e, **obs)
        for k, i, c, e, obs in session.execute(query)
    ]


@router.get("/runs/{rid}/ranking")
def ranking(rid: UUID, track: str, session: SessionDep, limit: Limit = 10) -> dict:
    row = fetch(session, rid, completed=True)
    t = db.decisions.c
    query = select(t.payload).where(
        t.run_id == row.id, (t.left_key == track) | (t.right_key == track)
    )
    rows = list(session.scalars(query))
    result = {}
    for variant in ("appearance", "combined"):

        def order(item, variant=variant):
            value = item["variants"][variant][0]
            return (-(value if value is not None else -1), item["a"], item["b"])

        ranked = sorted((r for r in rows if variant in r["variants"]), key=order)
        result[variant] = ranked[:limit]
    result["rejected"] = [
        item for item in ranked if item["variants"]["combined"][2] != "accepted"
    ][:limit]
    return result
