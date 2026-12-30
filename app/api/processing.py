"""Browser recording queue. The native CLI and queue share the same leases."""

import time
from datetime import UTC, datetime
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, HTTPException, Request

from app.api.contracts import Body, Job, Registration
from app.api.runs import SessionDep, change, fetch, public, register_job
from app.api.sessions import FORMATS, lookup, media_path, snapshot
from app.storage import recordings as rec
from app.storage import legacy_run_schema as db

router = APIRouter(prefix="/v1")


class Start(Body):
    revision: int


def frame_count(media):
    import av

    path = media_path(media["filename"])
    try:
        if path.stat().st_size != media["bytes"]:
            raise ValueError
        with (
            path.open("rb") as stream,
            av.open(
                stream,
                format=FORMATS[path.suffix],
                options={"enable_drefs": "0", "use_absolute_path": "0"},
            ) as container,
        ):
            video = container.streams.video[0]
            count = video.frames or sum(
                1 for packet in container.demux(video) if packet.size
            )
            if count < 1:
                raise ValueError
            return count
    except (OSError, IndexError, ValueError, av.error.FFmpegError) as exc:
        raise HTTPException(
            422, "Missing or invalid recording. Remove it and upload again."
        ) from exc


@router.post("/sessions/{sid}/start")
def start(sid: UUID, body: Start, session: SessionDep) -> Job:
    # Serialize against camera edits, removals and concurrent start requests.
    row = session.execute(
        sa.select(rec.sessions).where(rec.sessions.c.id == str(sid)).with_for_update()
    ).first()
    if not row:
        raise HTTPException(404, "Unknown recording session")
    if row.revision != body.revision:
        raise HTTPException(409, "Session changed. Reload the draft.")
    key = f"upload-{sid}-{body.revision}"
    prior = session.execute(
        sa.select(db.runs).where(db.runs.c.request_key == key)
    ).first()
    if prior:
        return public(prior)
    lookup(session, sid, body.revision)
    sources = []
    for camera in snapshot(session, row)["cameras"]:
        media = camera["media"]
        sources.append(
            dict(
                camera=camera["camera"],
                file=media["filename"],
                offset_us=camera["offset_us"],
                sha256=media["sha256"],
                frames=frame_count(media),
            )
        )
    if not sources:
        raise HTTPException(422, "Upload a recording first.")
    job = Registration(
        mode="video", start=0, end=max(s["frames"] for s in sources), sources=sources
    )
    return register_job(job, session, key, row)


@router.post("/queue/poll")
def poll(request: Request, session: SessionDep) -> list[str]:
    request.app.state.last_poll = time.monotonic()
    r = db.runs.c
    ready = (r.status == "pending") | (
        (r.status == "running") & (r.expires <= sa.func.now())
    )
    return list(
        session.scalars(
            sa.select(r.id)
            .where(
                r.request_key.startswith("upload-"),
                r.payload["sources"][0]["sha256"].astext.is_not(None),
                ready,
            )
            .order_by(r.created)
            .limit(1)
        )
    )


def uploaded(session, rid, lock=False):
    row = fetch(session, rid, lock=lock)
    if not row.request_key.startswith("upload-") or not row.payload["sources"][0].get(
        "sha256"
    ):
        raise HTTPException(404, "Not an upload job")
    return row


@router.get("/sessions/jobs/{rid}")
def readiness(rid: UUID, request: Request, session: SessionDep):
    row = uploaded(session, rid)
    sid = session.scalar(
        sa.select(rec.bindings.c.session_id).where(rec.bindings.c.run_id == row.id)
    )
    data = snapshot(session, lookup(session, sid))
    complete = row.status == "completed"
    return dict(
        name=data["name"],
        media=all(
            media_path(c["media"]["filename"]).is_file() for c in data["cameras"]
        ),
        indexed=complete
        and bool(
            session.scalar(sa.select(sa.exists().where(db.vectors.c.run_id == row.id)))
        ),
        graph=bool(complete and row.graph_id),
        worker=time.monotonic() - getattr(request.app.state, "last_poll", float("-inf"))
        < 20
        or bool(
            session.scalar(
                sa.select(
                    sa.exists().where(
                        db.runs.c.request_key.startswith("upload-"),
                        db.runs.c.status == "running",
                        db.runs.c.expires > sa.func.now(),
                    )
                )
            )
        ),
        expired=row.status == "running" and row.expires <= datetime.now(UTC),
    )


class Attempt(Body):
    attempt: int


@router.post("/sessions/jobs/{rid}/{action}")
def control(rid: UUID, action: str, body: Attempt, session: SessionDep) -> Job:
    row = uploaded(session, rid, True)
    if row.attempt != body.attempt:
        raise HTTPException(409, "Job changed. Refresh the dashboard.")
    if action == "retry" and row.status == "failed":
        return change(
            session, row, status="pending", lease=None, error=None, expires=None
        )
    if action == "cancel" and row.status in ("pending", "running"):
        return change(
            session,
            row,
            status="failed",
            lease=None,
            error="Cancelled. Retry to resume saved stages.",
            expires=None,
        )
    raise HTTPException(409, "Job state changed. Refresh the dashboard.")
