"""Temporary V2 query crops for the single-process local API."""

import asyncio
import math
import re
from dataclasses import dataclass, replace
from io import BytesIO
from secrets import token_urlsafe
from threading import BoundedSemaphore, Lock
from time import monotonic
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from PIL import Image, ImageOps
from starlette.concurrency import run_in_threadpool

from app.api.images import infer
from app.api.registry import require_site
from app.api.runs import SessionDep

router = APIRouter(prefix="/v2/sites/{site}/search-photo", tags=["Search photos"])
MAX_UPLOAD = 8 * 1024**2
MAX_PIXELS = 16_000_000
MAX_MEMORY = 64 * 1024**2
IDLE_SECONDS = 900
MAX_SECONDS = 3600
FORMATS = {"JPEG": ("jpg", "jpeg"), "PNG": ("png",), "WEBP": ("webp",)}
slots = BoundedSemaphore(2)


@dataclass(frozen=True, repr=False)
class Photo:
    site: UUID
    reference: str
    revision: str
    size: tuple[int, int]
    rgb: bytes
    created: float
    touched: float


class PhotoStore:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.lock = Lock()
        self.items: dict[str, Photo] = {}

    def _expire(self, now):
        self.items = {
            key: item
            for key, item in self.items.items()
            if now - item.touched < IDLE_SECONDS and now - item.created < MAX_SECONDS
        }

    def sweep(self):
        with self.lock:
            self._expire(self.clock())

    def reset(self):
        with self.lock:
            self.items.clear()

    def attach(self, site, session, previous, size, rgb):
        with self.lock:
            now = self.clock()
            self._expire(now)
            old = self.items.get(session)
            if old and (old.site != site or old.reference != previous):
                raise HTTPException(
                    409, "The selected photo changed. Refresh the selection."
                )
            if previous and not old:
                raise HTTPException(410, "Photo expired. Attach it again.")
            used = sum(len(p.rgb) for p in self.items.values() if p is not old)
            if (not old and len(self.items) >= 32) or used + len(rgb) > MAX_MEMORY:
                raise HTTPException(429, "Photo storage is busy. Try again shortly.")
            item = Photo(site, token_urlsafe(32), str(uuid4()), size, rgb, now, now)
            self.items[session] = item
            return item

    def resolve(self, site, session, reference, *, remove=False):
        with self.lock:
            now = self.clock()
            self._expire(now)
            item = self.items.get(session)
            if not item or item.site != site or item.reference != reference:
                raise HTTPException(410, "Photo unavailable. Attach it again.")
            if remove:
                del self.items[session]
            else:
                self.items[session] = replace(item, touched=now)
            return item


photos = PhotoStore()


def session_key(request):
    key = request.headers.get("x-photo-session", "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", key):
        raise HTTPException(422, "Provide a random photo session key.")
    digest = getattr(getattr(request, "state", None), "session_digest", None)
    return f"{digest}.{key}" if digest else key


def selected_photo(site, request, previous=None):
    """Only a non-secret revision marker goes into the reviewed interpretation."""
    reference = request.headers.get("x-photo-reference")
    expected = (previous or {}).get("photo_revision")
    if not reference and not expected:
        if "x-photo-session" in request.headers:
            raise HTTPException(422, "Select one person before planning the search.")
        return None
    item = photos.resolve(site, session_key(request), reference)
    if previous is not None and expected != item.revision:
        raise HTTPException(409, "The photo changed. Review a new search.")
    return item


def photo_revision(site, request, previous=None):
    item = selected_photo(site, request, previous)
    return item.revision if item else None


def encode_crop(photo):
    # Lossless in-memory transfer to the same encoder used by the indexer.
    data = BytesIO()
    Image.frombytes("RGB", photo.size, photo.rgb).save(data, "PNG", compress_level=1)
    return data.getvalue()


def decode(data, media_type, name, crop):
    try:
        with Image.open(BytesIO(data), formats=tuple(FORMATS)) as src:
            if src.width * src.height > MAX_PIXELS:
                raise HTTPException(413, "Choose a photo up to 16 megapixels.")
            if media_type != "image/" + src.format.lower() or (
                name and name.lower().rpartition(".")[-1] not in FORMATS[src.format]
            ):
                raise HTTPException(
                    422, "Photo type or filename does not match the file."
                )
            if getattr(src, "is_animated", False):
                raise HTTPException(422, "Choose one still photo.")
            image = ImageOps.exif_transpose(src)
            if crop != "full":
                if not re.fullmatch(r"[0-9]{1,8}(,[0-9]{1,8}){3}", crop):
                    raise HTTPException(
                        422, "Select one person or choose the full photo."
                    )
                x, y, right, bottom = map(int, crop.split(","))
                if not (x < right <= image.width and y < bottom <= image.height):
                    raise HTTPException(422, "Select a crop inside the photo.")
                image = image.crop((x, y, right, bottom))
            image = image.convert("RGB")
            image.info.clear()
            return image
    except Image.DecompressionBombError as exc:
        raise HTTPException(413, "Choose a photo up to 16 megapixels.") from exc
    except (OSError, ValueError, SyntaxError, EOFError, OverflowError) as exc:
        raise HTTPException(422, "Choose a readable JPEG, PNG or WebP photo.") from exc


async def read_photo(request, crop):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_UPLOAD:
            raise HTTPException(413, "Choose a photo up to 8 MiB.")
        raw.extend(chunk)
    return await run_in_threadpool(
        decode,
        raw,
        request.headers.get("content-type", "").split(";")[0].lower(),
        request.headers.get("x-photo-filename"),
        crop,
    )


def detector_input(image):
    image.thumbnail((1600, 1600))
    data = BytesIO()
    image.save(data, "JPEG", quality=95)
    return data.getvalue()


@router.post("/detect")
async def detect(site: UUID, request: Request, db: SessionDep):
    session_key(request)
    await run_in_threadpool(require_site, db, site)
    await run_in_threadpool(db.close)
    if not slots.acquire(False):
        raise HTTPException(429, "Photo processing is busy.")
    try:
        image = await read_photo(request, "full")
        width, height = image.size
        data = await run_in_threadpool(detector_input, image)
        try:
            result = await asyncio.wait_for(infer(data, "archive-person", "detect"), 30)
        except TimeoutError as exc:
            raise HTTPException(
                503, "Person detection took too long. Retry detection or crop manually."
            ) from exc
        boxes = []
        for box in result.get("boxes", []):
            x, y, r, b = box
            if 0 <= x < r <= image.width and 0 <= y < b <= image.height:
                boxes.append(
                    [
                        math.floor(x * width / image.width),
                        math.floor(y * height / image.height),
                        math.ceil(r * width / image.width),
                        math.ceil(b * height / image.height),
                    ]
                )
        return {"width": width, "height": height, "boxes": boxes}
    finally:
        slots.release()


@router.put("")
async def attach(site: UUID, request: Request, response: Response, db: SessionDep):
    key = session_key(request)
    await run_in_threadpool(require_site, db, site)
    await run_in_threadpool(db.close)
    if not slots.acquire(False):
        raise HTTPException(429, "Photo processing is busy.")
    try:
        image = await read_photo(request, request.headers.get("x-photo-crop", ""))
        rgb = await run_in_threadpool(image.tobytes)
        if await request.is_disconnected():
            raise HTTPException(400, "Upload cancelled.")
        item = photos.attach(
            site, key, request.headers.get("x-photo-reference"), image.size, rgb
        )
        response.headers["Cache-Control"] = "no-store"
        return {
            "reference": item.reference,
            "width": image.width,
            "height": image.height,
            "idle_seconds": IDLE_SECONDS,
            "max_seconds": MAX_SECONDS,
        }
    finally:
        slots.release()


@router.post("/clear", status_code=204)
def clear(site: UUID, request: Request):
    photos.resolve(
        site,
        session_key(request),
        request.headers.get("x-photo-reference"),
        remove=True,
    )
