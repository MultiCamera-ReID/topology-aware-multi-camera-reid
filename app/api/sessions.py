"""Private upload drafts. Processing registration is a separate operation."""

import errno
import hashlib
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import sqlalchemy as sa
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import Field, StringConstraints, model_validator
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.api.contracts import Body, Camera
from app.api.runs import SessionDep
from app.storage import recordings as rec

router = APIRouter(prefix="/v1/sessions")
ROOT = Path(os.getenv("DATA_ROOT", "data")) / "videos"
MAX_BYTES = int(os.getenv("VIDEO_MAX_BYTES", 2**31))
RESERVE = int(os.getenv("VIDEO_RESERVE_BYTES", 2**30))
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00-\x1f]+$"
    ),
]
FORMATS = {".mp4": "mov", ".mov": "mov", ".avi": "avi", ".mkv": "matroska"}


class SessionInfo(Body):
    name: Name
    start: datetime
    timezone: Name

    @model_validator(mode="after")
    def valid_time(self):
        try:
            zone = ZoneInfo(self.timezone)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValueError("Use a valid IANA time zone") from exc
        if self.start.tzinfo is not None:
            raise ValueError("Supply local time without an offset")
        local = self.start.replace(tzinfo=zone)
        if local.utcoffset() != local.replace(fold=1).utcoffset():
            raise ValueError("Choose an unambiguous local start time or use UTC")
        return self


class CameraInfo(Body):
    id: UUID
    name: Name
    offset_us: int = Field(ge=-86400000000, le=86400000000)


class Edit(SessionInfo):
    revision: int = Field(ge=1)
    cameras: list[CameraInfo] = Field(max_length=8)


def lookup(db, sid, expected=None):
    query = sa.select(rec.sessions).where(rec.sessions.c.id == str(sid))
    if expected is not None:
        query = query.with_for_update()
    row = db.execute(query).first()
    if row is None:
        raise HTTPException(404, "Recording session not found")
    if expected is not None:
        if db.scalar(
            sa.select(rec.bindings.c.run_id).where(rec.bindings.c.session_id == row.id)
        ):
            raise HTTPException(409, "This recording is attached to a run")
        if expected != row.revision:
            raise HTTPException(409, "Session changed. Reload the current version.")
    return row


def snapshot(db, row):
    c, m = rec.cameras, rec.media
    sources = []
    for cam in db.execute(
        sa.select(c).where(c.c.session_id == row.id).order_by(c.c.camera)
    ).mappings():
        media = (
            db.execute(sa.select(m).where(m.c.id == cam["media_id"])).mappings().first()
            if cam["media_id"]
            else None
        )
        sources.append(dict(cam, media=dict(media) if media else None))
    return dict(
        id=row.id,
        name=row.name,
        start=row.start,
        timezone=row.timezone,
        revision=row.revision,
        cameras=sources,
    )


def save(db, sid, **changes):
    row = db.execute(
        rec.sessions.update()
        .where(rec.sessions.c.id == sid)
        .values(revision=rec.sessions.c.revision + 1, **changes)
        .returning(rec.sessions)
    ).one()
    data = snapshot(db, row)
    db.execute(
        rec.revisions.insert().values(
            session_id=sid, revision=row.revision, snapshot=data
        )
    )
    db.commit()
    return data


@router.get("")
def listing(db: SessionDep):
    s = rec.sessions
    query = (
        sa.select(s)
        .where(~sa.exists().where(rec.bindings.c.session_id == s.c.id))
        .order_by(s.c.created.desc())
    )
    return [dict(r) for r in db.execute(query).mappings()]


@router.post("", status_code=201)
def create(info: SessionInfo, db: SessionDep):
    sid = str(uuid4())
    db.execute(
        rec.sessions.insert().values(id=sid, revision=0, **info.model_dump(mode="json"))
    )
    return save(db, sid)


@router.get("/{sid}")
def detail(sid: UUID, db: SessionDep):
    return snapshot(db, lookup(db, sid))


@router.get("/{sid}/revisions/{revision}")
def historical(sid: UUID, revision: int, db: SessionDep):
    t = rec.revisions.c
    data = db.scalar(
        sa.select(t.snapshot).where(t.session_id == str(sid), t.revision == revision)
    )
    if not data:
        raise HTTPException(404, "Unknown session revision")
    return data


@router.put("/{sid}")
def update(sid: UUID, edit: Edit, db: SessionDep):
    row = lookup(db, sid, edit.revision)
    cameras = edit.cameras
    saved = set(
        db.scalars(
            sa.select(rec.cameras.c.id).where(rec.cameras.c.session_id == row.id)
        )
    )
    if len(cameras) != len(saved) or {str(c.id) for c in cameras} != saved:
        raise HTTPException(422, "Camera IDs must match the draft exactly")
    if len({c.name.casefold() for c in cameras}) != len(cameras):
        raise HTTPException(422, "Camera names must be unique")
    for c in cameras:
        db.execute(
            rec.cameras.update()
            .where(rec.cameras.c.id == str(c.id))
            .values(name=c.name, offset_us=c.offset_us)
        )
    return save(
        db, row.id, **edit.model_dump(mode="json", exclude={"revision", "cameras"})
    )


def probe(path, suffix):
    import av

    try:
        with (
            path.open("rb") as stream,
            av.open(
                stream,
                format=FORMATS[suffix],
                options={
                    "protocol_whitelist": "file",
                    "enable_drefs": "0",
                    "use_absolute_path": "0",
                },
            ) as container,
        ):
            video = container.streams.video[0]
            width, height = video.width, video.height
            fps = video.average_rate or video.guessed_rate
            duration = (
                round(video.duration * video.time_base * 1000000)
                if video.duration
                else container.duration
            )
            if not (
                0 < width <= 7680
                and 0 < height <= 7680
                and width * height <= 33177600
                and fps
                and 0 < fps <= 240
                and duration
                and 0 < duration <= 86400000000
            ):
                raise ValueError
            first = next(container.decode(video=0))
            if first.width != width or first.height != height:
                raise ValueError
            return dict(
                width=width,
                height=height,
                duration_us=duration,
                time_base=str(video.time_base),
                fps=str(fps),
            )
    except (
        IndexError,
        StopIteration,
        ValueError,
        TypeError,
        OverflowError,
        OSError,
        av.error.FFmpegError,
    ) as exc:
        raise HTTPException(
            422, "Cannot decode this recording. Check its format and duration."
        ) from exc


def media_path(filename):
    path = ROOT / filename
    if path.is_symlink() or path.resolve().parent != ROOT.resolve():
        raise HTTPException(400, "Invalid media path")
    return path


def install(db, sid, revision, camera, name, filename, mid, tmp, metadata):
    row = lookup(db, sid, revision)
    c = rec.cameras.c
    for existing in db.execute(
        sa.select(c.camera, c.name).where(c.session_id == row.id)
    ):
        if existing.camera == camera or existing.name.casefold() == name.casefold():
            raise HTTPException(409, "Camera number or name already in use")
    target = media_path(mid + Path(filename).suffix.lower())
    db.execute(
        rec.media.insert().values(
            id=mid,
            session_id=row.id,
            original_name=filename,
            filename=target.name,
            **metadata,
        )
    )
    db.execute(
        rec.cameras.insert().values(
            id=str(uuid4()),
            session_id=row.id,
            media_id=mid,
            camera=camera,
            name=name,
            offset_us=0,
        )
    )
    tmp.rename(target)
    try:
        return save(db, row.id)
    except Exception:
        target.unlink(missing_ok=True)
        raise


def space(required):
    if shutil.disk_usage(ROOT).free < required + RESERVE:
        raise HTTPException(507, "Insufficient private video storage")


@router.put("/{sid}/media/{camera}", status_code=201)
async def upload(
    sid: UUID,
    camera: Camera,
    name: Name,
    filename: str,
    revision: int,
    request: Request,
    db: SessionDep,
):
    suffix = Path(filename).suffix.lower()
    if (
        suffix not in FORMATS
        or len(filename) > 200
        or any(ord(char) < 32 or char in "/\\:" for char in filename)
    ):
        raise HTTPException(422, "Use an MP4, MOV, AVI or MKV filename without a path")
    size = request.headers.get("content-length", "")
    if not size.isdecimal() or int(size) <= 0:
        raise HTTPException(400, "Expected a non-empty recording with a known length")
    expected = int(size)
    if expected > MAX_BYTES:
        raise HTTPException(413, "Video exceeds the configured file limit")
    mid = str(uuid4())
    partial = ROOT / ".incoming"
    tmp = partial / (mid + ".part")
    try:
        partial.mkdir(parents=True, exist_ok=True)
        space(expected)
        checksum = hashlib.sha256()
        count = 0
        with tmp.open("xb") as stream:
            async for block in request.stream():
                count += len(block)
                if count > expected:
                    raise HTTPException(400, "Unexpected upload length")
                space(len(block))
                checksum.update(block)
                await run_in_threadpool(stream.write, block)
        if count != expected:
            raise HTTPException(400, "Incomplete recording")
        metadata = await run_in_threadpool(probe, tmp, suffix)
        metadata.update(sha256=checksum.hexdigest(), bytes=count)
        return await run_in_threadpool(
            install, db, sid, revision, camera, name, filename, mid, tmp, metadata
        )
    except ClientDisconnect as exc:
        raise HTTPException(400, "Upload interrupted") from exc
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise HTTPException(507, "Insufficient private video storage") from exc
        raise
    finally:
        tmp.unlink(missing_ok=True)


@router.get("/{sid}/media/{mid}")
def preview(sid: UUID, mid: UUID, db: SessionDep):
    m = rec.media.c
    filename = db.scalar(
        sa.select(m.filename).where(m.session_id == str(sid), m.id == str(mid))
    )
    if not filename or not media_path(filename).is_file():
        raise HTTPException(404, "Recording unavailable")
    mime = {
        ".mov": "video/quicktime",
        ".mp4": "video/mp4",
        ".avi": "video/x-msvideo",
        ".mkv": "video/x-matroska",
    }
    return FileResponse(
        media_path(filename),
        media_type=mime[Path(filename).suffix],
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{sid}/media/{mid}")
def remove(sid: UUID, mid: UUID, revision: int, db: SessionDep):
    row = lookup(db, sid, revision)
    camera = rec.cameras.c
    db.execute(
        rec.cameras.delete().where(
            camera.session_id == row.id, camera.media_id == str(mid)
        )
    )
    m = rec.media.c
    file = db.scalar(
        rec.media.delete()
        .where(m.session_id == row.id, m.id == str(mid))
        .returning(m.filename)
    )
    if not file:
        raise HTTPException(404, "Unknown recording")
    path = media_path(file)
    result = save(db, row.id)
    path.unlink(missing_ok=True)
    return result


@router.delete("/{sid}", status_code=204)
def discard(sid: UUID, revision: int, db: SessionDep):
    row = lookup(db, sid, revision)
    if db.scalar(sa.select(rec.cameras.c.id).where(rec.cameras.c.session_id == row.id)):
        raise HTTPException(409, "Remove recordings before deleting this session")
    db.execute(rec.sessions.delete().where(rec.sessions.c.id == row.id))
    db.commit()
