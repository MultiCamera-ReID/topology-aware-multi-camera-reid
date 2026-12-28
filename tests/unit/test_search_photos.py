import asyncio
from io import BytesIO
from uuid import uuid4

import pytest
from app.api import images, search_photos, search_plans
from app.storage.database import get_db_session
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from PIL import Image


def photo(fmt="PNG", size=(12, 8)):
    data = BytesIO()
    image = Image.new("RGB", size, "blue")
    exif = Image.Exif()
    exif[274] = 6
    image.save(data, format=fmt, exif=exif)
    return data.getvalue()


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_type_orientation_and_clean_crop(fmt):
    data = photo(fmt)
    mime = "image/" + fmt.lower()
    decoded = search_photos.decode(data, mime, "test." + fmt, "1,2,8,12")
    assert decoded.size == (7, 10) and not decoded.info
    with pytest.raises(HTTPException):
        search_photos.decode(data, mime, "wrong.gif", "full")


def test_expiry_and_replacement(monkeypatch):
    now = 0
    store = search_photos.PhotoStore(lambda: now)
    monkeypatch.setattr(search_photos, "MAX_MEMORY", 3)

    def attach(previous=None):
        return store.attach("site", "session", previous, (1, 1), b"rgb")

    first = attach()
    with pytest.raises(HTTPException):
        store.attach("site", "other", None, (1, 1), b"rgb")
    second = attach(first.reference)
    with pytest.raises(HTTPException):
        store.resolve("site", "session", first.reference, remove=True)
    for tick in range(0, 3600, 600):
        now = tick
        assert store.resolve("site", "session", second.reference).size == (1, 1)
    now = 3600
    store.sweep()
    assert not store.items
    attach()
    now += 900
    store.sweep()
    assert not store.items


@pytest.fixture
def api(monkeypatch):
    class Database:
        def close(self):
            pass

    app = FastAPI()
    app.include_router(search_photos.router)
    app.include_router(search_plans.router)
    app.dependency_overrides[get_db_session] = Database
    monkeypatch.setattr(search_photos, "require_site", lambda *_: None)
    monkeypatch.setattr(search_photos, "photos", search_photos.PhotoStore())
    monkeypatch.setattr(search_plans, "_site_context", lambda *_: ("UTC", [], [], None))
    with TestClient(app) as client:
        client.headers["X-Photo-Session"] = "a" * 32
        yield client, f"/v2/sites/{uuid4()}"


def upload(client, base, crop="full", data=None, mime="image/png"):
    return client.put(
        base + "/search-photo",
        headers={"Content-Type": mime, "X-Photo-Crop": crop},
        content=photo() if data is None else data,
    )


def test_invalid_images_never_attach(api):
    client, base = api
    for crop in ("", "1,2,0,3", "0,0,50,2", "-1,0,5,5", "1,2,3"):
        assert upload(client, base, crop).status_code == 422
    assert upload(client, base, data=b"bad").status_code == 422
    assert upload(client, base, mime="image/jpeg").status_code == 422
    assert upload(client, base, data=bytes(8388609)).status_code == 413
    large = photo(size=(4001, 4000))
    assert upload(client, base, data=large).status_code == 413
    assert not search_photos.photos.items


def test_photo_scope_and_clear(api):
    client, base = api
    url = base + "/search-plans"
    session = client.headers.pop("X-Photo-Session")
    for body in (
        {},
        {"prompt": "   "},
        {
            "window": {
                "start": "2026-12-25T12:00",
                "end": "2026-12-25T12:01",
                "timezone": "UTC",
            }
        },
    ):
        assert client.post(url, json=body).status_code == 422
    client.headers["X-Photo-Session"] = session
    assert client.post(url, json={"prompt": "blue shirt"}).status_code == 422
    attached = upload(client, base).json()
    client.headers["X-Photo-Reference"] = attached["reference"]
    for prompt, mode in [("", "image"), ("wearing a blue shirt", "combined")]:
        result = client.post(url, json={"prompt": prompt})
        assert result.json()["interpretation"]["input_mode"] == mode
        assert result.json()["status"] == "clarification"
        assert attached["reference"] not in result.text
    assert client.post(f"/v2/sites/{uuid4()}/search-plans", json={}).status_code == 410
    wrong = {"X-Photo-Session": "b" * 32}
    assert client.post(url, headers=wrong, json={}).status_code == 410
    assert client.post(base + "/search-photo/clear").status_code == 204
    assert client.post(url, json={}).status_code == 410
    client.headers.pop("X-Photo-Reference")
    client.headers["X-Photo-Reference"] = upload(client, base).json()["reference"]
    search_photos.photos.reset()
    assert client.post(url, json={}).status_code == 410


def test_timeout_releases_worker_slot(api, monkeypatch):
    client, base = api

    async def timeout(*args):
        raise TimeoutError

    monkeypatch.setattr(search_photos, "infer", timeout)
    for _ in range(3):
        response = client.post(
            base + "/search-photo/detect",
            content=photo(),
            headers={"Content-Type": "image/png"},
        )
        assert response.status_code == 503
    assert upload(client, base).status_code == 200


def test_worker_cancel_discards_pending_image():
    async def cancel():
        task = asyncio.create_task(images.infer(b"test", "archive-person", "detect"))
        await asyncio.sleep(0)
        assert images.claim(True) is None
        assert images.claim(True, photos=True)["action"] == "detect"
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not images.pending

    asyncio.run(cancel())


def test_photo_and_description_clarifications(api):
    client, base = api
    client.headers.pop("X-Photo-Session")
    url = base + "/search-plans"
    for prompt, expected in [
        ("yesterday", "Add a photo or describe the person."),
        ("person in this photo", "Choose Share image"),
        ("wearing a red jacket", "What date or time"),
    ]:
        result = client.post(url, json={"prompt": prompt}).json()
        assert result["status"] == "clarification"
        messages = result["interpretation"]["clarifications"]
        assert any(expected in message for message in messages)
        if prompt.startswith("wearing"):
            assert len(messages) == 1


def test_archive_jobs_fail_fast_when_legacy_worker_cannot_claim(monkeypatch):
    monkeypatch.setattr(images, "ARCHIVE_CLAIM_SECONDS", 0.01)

    async def exercise():
        for model, action in (
            ("archive-person", "detect"),
            ("model", "archive-appearance"),
        ):
            task = asyncio.create_task(images.infer(b"sample", model, action))
            await asyncio.sleep(0)
            assert images.claim(True) is None
            with pytest.raises(HTTPException, match="did not pick up"):
                await task
            assert not images.pending

    asyncio.run(exercise())
