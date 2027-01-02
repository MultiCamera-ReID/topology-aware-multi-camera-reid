"""Ephemeral handoff to the trusted loopback worker. One API process."""

import asyncio
import logging
import time
from base64 import b64encode
from collections import defaultdict
from typing import Literal
from uuid import UUID, uuid4

import numpy as np
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.api.contracts import Search
from app.api.runs import SessionDep, fetch, history
from app.storage import legacy_run_schema as db

router = APIRouter(prefix="/v1")
pending = {}
ARCHIVE_CLAIM_SECONDS = 5
ARCHIVE_BUSY_SECONDS = 20
last_poll = {}
queued_at = {}
log = logging.getLogger("uvicorn.error")


@router.post("/image-worker/poll")
async def poll():
    return claim(False)


@router.post("/semantic-worker/poll")
async def semantic_poll(
    photos: bool = False,
    appearance: bool = False,
    text_jobs: bool = True,
    warming: bool = False,
):
    if warming:
        last_poll["warming"] = time.monotonic()
        text_jobs = False
    for action, supported in (
        ("text", text_jobs),
        ("detect", photos),
        ("archive-appearance", appearance),
    ):
        if supported:
            last_poll[action] = time.monotonic()
    return claim(True, photos, appearance, text_jobs)


def claim(semantic, photos=False, appearance=False, text_jobs=True):
    for token, (job, future) in pending.items():
        if not job or future.done():
            continue
        archive_photo = (
            job["action"] == "detect" and job["model_id"] == "archive-person"
        )
        if job["action"] == "archive-appearance":
            eligible = appearance
        elif job["action"] == "text":
            eligible = semantic and text_jobs
        else:
            eligible = not semantic or (photos and archive_photo)
        if eligible:
            pending[token] = (None, future)
            if token in queued_at:
                log.info(
                    "Search pickup action=%s wait_ms=%.1f",
                    job["action"],
                    (time.monotonic() - queued_at[token]) * 1000,
                )
            return dict(token=token, **job)


@router.post("/image-worker/{token}")
async def finish(token: UUID, result: dict):
    job, future = pending.get(token, (None, None))
    if future and not job and not future.done():
        future.set_result(result)


def search_warming(action):
    now = time.monotonic()
    return (
        now - last_poll.get("warming", float("-inf")) < 6
        and now - last_poll.get(action, float("-inf")) >= 2
    )


async def infer(
    image, model_id, action, *, archive_query=False, request=None, comparisons=None
):
    worker = "Text" if action == "text" else "Image"
    if len(pending) >= 3:
        raise HTTPException(429, f"{worker} worker busy. Try again shortly.")
    token = uuid4()
    future = asyncio.get_running_loop().create_future()
    job = dict(image=b64encode(image).decode(), model_id=model_id, action=action)
    if comparisons:
        job["comparisons"] = comparisons
    pending[token] = (job, future)
    try:
        if (
            archive_query
            or action == "archive-appearance"
            or model_id == "archive-person"
        ):
            queued_at[token] = time.monotonic()
            while not future.done():
                elapsed = time.monotonic() - queued_at[token]
                if request is not None and await request.is_disconnected():
                    raise HTTPException(499, "Search review closed.")
                if pending[token][0] is not None and search_warming(action):
                    raise HTTPException(
                        503,
                        "Search is starting. Retry shortly.",
                        headers={"X-Search-State": "warming"},
                    )
                if pending[token][0] is not None and elapsed >= ARCHIVE_CLAIM_SECONDS:
                    busy = any(
                        job is None and not f.done() for job, f in pending.values()
                    )
                    if not busy or elapsed >= ARCHIVE_BUSY_SECONDS:
                        recent = (
                            time.monotonic() - last_poll.get(action, float("-inf")) < 10
                        )
                        message = (
                            "Search is busy. Retry this review shortly."
                            if busy or recent
                            else "The search worker did not pick up this request. "
                            "No recent contact. Check the local worker and retry."
                        )
                        raise HTTPException(503, message)
                if elapsed >= 50:
                    raise HTTPException(503, "Search took too long. Retry this review.")
                await asyncio.wait({future}, timeout=min(0.25, ARCHIVE_CLAIM_SECONDS))
        result = await asyncio.wait_for(future, 120)
    except TimeoutError as exc:
        raise HTTPException(
            503, f"{worker} worker timed out. Check Start Cameras."
        ) from exc
    finally:
        pending.pop(token, None)
        queued_at.pop(token, None)
        if not future.done():
            future.cancel()
    if result.get("error"):
        raise HTTPException(503, result["error"])
    if result.get("model_id") != model_id:
        raise HTTPException(409, "Incompatible model")
    return result


def scores(session, rid, model_id, vector):
    query = Search(model_id=model_id, vector=vector)
    v = db.vectors.c
    distance = v.embedding.cosine_distance(vector / np.linalg.norm(query.vector))
    rows = session.execute(
        select(v.track, 1 - distance).where(
            v.run_id == str(rid), v.model_id == model_id
        )
    )
    return dict(rows.all())


@router.post("/runs/{rid}/image/{action}")
async def image_query(
    rid: UUID,
    action: Literal["detect", "search"],
    request: Request,
    session: SessionDep,
):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 8 * 1024**2:
            raise HTTPException(413, "Choose an image under 8 MiB.")
        data.extend(chunk)
    if not data:
        raise HTTPException(422, "Empty image")
    row = await run_in_threadpool(fetch, session, rid, completed=True)
    await run_in_threadpool(session.close)
    if not row.model_id:
        raise HTTPException(409, "Recording has no encoder")
    result = await infer(data, row.model_id, action)
    if action == "detect":
        return result["boxes"]
    return await run_in_threadpool(scores, session, rid, row.model_id, result["vector"])


def unobstructed(box, others):
    """Conservative visibility estimate from overlapping person detections."""
    x, y, right, bottom = box
    area = (right - x) * (bottom - y)
    overlap = sum(
        max(0, min(right, r) - max(x, lft)) * max(0, min(bottom, b) - max(y, top))
        for lft, top, r, b in others
    )
    return max(0, 1 - overlap / area) if area > 0 else 0


@router.get("/runs/{rid}/gallery/{identity}")
def gallery(rid: UUID, identity: str, session: SessionDep):
    crops = history(rid, identity, session).crops
    if not crops:
        return {"crops": []}
    t, o = db.tracks.c, db.observations.c
    query = (
        select(t.camera, o.frame, o.track, o.payload["detection"]["box"])
        .select_from(db.observations.join(db.tracks))
        .where(o.run_id == str(rid), o.frame.in_({c["frame"] for c in crops}))
    )
    cameras = {}
    frames = defaultdict(dict)
    for camera, frame, track, box in session.execute(query):
        cameras[track] = camera
        frames[camera, frame][track] = box
    for crop in crops:
        key = crop["key"]
        boxes = frames[cameras.get(key), crop["frame"]]
        if "box" in crop:
            crop["visibility"] = unobstructed(
                crop["box"], (box for k, box in boxes.items() if k != key)
            )
    return {"crops": crops}
