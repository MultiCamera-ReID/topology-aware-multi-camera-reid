import asyncio
from base64 import b64decode
from unittest.mock import Mock
from uuid import uuid4

import pytest
from app.api import images
from fastapi import HTTPException
from pydantic import ValidationError


def test_single_claim_and_cleanup():
    async def scenario():
        task = asyncio.create_task(images.infer(b"synthetic", "a", "detect"))
        await asyncio.sleep(0)
        job = await images.poll()
        assert b64decode(job["image"]) == b"synthetic"
        assert await images.poll() is None
        await images.finish(job["token"], dict(model_id="a", boxes=[]))
        assert (await task)["boxes"] == []
        assert not images.pending

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "reply,status", [({"model_id": "b"}, 409), ({"error": "missing"}, 503)]
)
def test_worker_failure(reply, status):
    async def scenario():
        task = asyncio.create_task(images.infer(b"query", "a", "search"))
        await asyncio.sleep(0)
        job = await images.poll()
        await images.finish(job["token"], reply)
        with pytest.raises(HTTPException) as exc:
            await task
        assert exc.value.status_code == status
        assert not images.pending

    asyncio.run(scenario())


def test_run_and_model_scope_without_camera_exclusion_or_limit():
    session = Mock()
    session.execute.return_value.all.return_value = [("a", 0.9), ("b", 0.8)]
    rid = uuid4()
    assert images.scores(session, rid, "model", [1.0] * 1280) == {"a": 0.9, "b": 0.8}
    stmt = session.execute.call_args.args[0].compile()
    assert {str(rid), "model"} <= set(
        v for v in stmt.params.values() if isinstance(v, str)
    )
    assert "camera" not in str(stmt) and "LIMIT" not in str(stmt)
    with pytest.raises(ValidationError):
        images.scores(session, rid, "model", [0.0] * 1280)


def test_overlap_visibility():
    box = [0, 0, 100, 200]
    assert images.unobstructed(box, [[100, 0, 200, 200]]) == 1
    assert images.unobstructed(box, [[-10, 0, 25, 200]]) == 0.75
    assert images.unobstructed(box, [box, box]) == 0


def test_api_worker_round_trip(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from time import sleep
    from types import SimpleNamespace

    from app.api.main import app
    from app.storage.database import get_db_session
    from fastapi.testclient import TestClient

    session = Mock()
    session.execute.return_value.all.return_value = [("track", 0.93)]
    monkeypatch.setitem(app.dependency_overrides, get_db_session, lambda: session)
    monkeypatch.setattr(images, "fetch", lambda *a, **kw: SimpleNamespace(model_id="m"))
    with TestClient(app) as client, ThreadPoolExecutor(1) as pool:
        url = f"/v1/runs/{uuid4()}/image/search"
        response = pool.submit(client.post, url, content=b"crop")
        for _ in range(100):
            job = client.post("/v1/image-worker/poll", json={}).json()
            if job or response.done():
                break
            sleep(0.01)
        assert job and job["model_id"] == "m"
        client.post(
            "/v1/image-worker/" + job["token"],
            json={"model_id": "m", "vector": [1.0] * 1280},
        ).raise_for_status()
        assert response.result().json() == {"track": 0.93}
        assert not images.pending
