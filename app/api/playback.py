"""Run-scoped playback media and bounded observation slices."""

import json
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.api.contracts import Camera
from app.api.runs import SessionDep, fetch
from app.storage import recordings as rec
from app.storage import legacy_run_schema as db

router = APIRouter(prefix="/v1/runs/{rid}/playback")
ROOT = Path("artifacts/playback")
HEADERS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


def folder(session, row):
    if row.payload.get("parent_id"):
        row = fetch(session, row.payload["parent_id"], completed=True)
    path = (ROOT / row.id / str(row.checkpoint["tracking"])).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise HTTPException(404, "Preview unavailable")
    return path


def member(row, camera):
    for source in row.payload["sources"]:
        if source["camera"] == camera:
            return source
    raise HTTPException(404, "Camera outside recording")


@router.get("")
def manifest(rid: UUID, session: SessionDep, response: Response):
    row = fetch(session, rid, completed=True)
    root = folder(session, row)
    c, b = rec.cameras.c, rec.bindings.c
    names = dict(
        session.execute(
            select(c.camera, c.name)
            .join_from(rec.cameras, rec.bindings, c.session_id == b.session_id)
            .where(b.run_id == row.id, c.media_id.is_not(None))
        ).all()
    )
    result = []
    for source in row.payload["sources"]:
        cam = source["camera"]
        meta = root / f"{cam}.json"
        video = root / f"{cam}.mp4"
        item = dict(camera=cam, name=names.get(cam, f"Camera {cam:02d}"))
        if not meta.is_symlink() and not video.is_symlink() and video.is_file():
            try:
                data = json.loads(meta.read_bytes())
                item.update(
                    {k: data[k] for k in ("width", "height", "period", "timeline")}
                )
            except (OSError, ValueError, KeyError, TypeError):
                pass
        result.append(item)
    response.headers.update(HEADERS)
    return result


@router.get("/{camera}/video")
def video(rid: UUID, camera: Camera, session: SessionDep):
    row = fetch(session, rid, completed=True)
    member(row, camera)
    path = folder(session, row) / f"{camera}.mp4"
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, "Preview unavailable")
    return FileResponse(path, media_type="video/mp4", headers=HEADERS)


@router.get("/{camera}/overlays")
def overlays(
    rid: UUID,
    camera: Camera,
    start: int,
    end: int,
    session: SessionDep,
    response: Response,
):
    row = fetch(session, rid, completed=True)
    source = member(row, camera)
    if (
        not row.payload["start"]
        <= start
        < end
        <= (source.get("frames") or row.payload["end"])
        or end - start > 64
    ):
        raise HTTPException(422, "Request up to 64 frames within the camera range")
    t, o = db.tracks.c, db.observations.c
    query = (
        select(t.key, t.identity, t.exclusion, o.payload)
        .select_from(db.observations.join(db.tracks))
        .where(o.run_id == row.id, t.camera == camera, o.frame >= start, o.frame < end)
        .order_by(o.frame, t.key)
        .limit(8193)
    )
    rows = session.execute(query).all()
    if len(rows) > 8192:
        raise HTTPException(413, "Reduce the observation window")
    response.headers.update(HEADERS)
    return [
        dict(track=k, identity=i, camera=camera, exclusion=e, **obs)
        for k, i, e, obs in rows
    ]
