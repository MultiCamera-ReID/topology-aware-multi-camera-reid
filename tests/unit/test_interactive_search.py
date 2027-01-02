"""Keep the interactive queue independent of long-running archive stages."""

import asyncio
from threading import Event

import pytest
from app.api import images
from fastapi import HTTPException


def test_combined_worker_polls_during_blocking_index(monkeypatch):
    from scripts.processing import archive_worker as worker

    started, picked, exited = Event(), Event(), Event()
    clients = []

    def indexing(api):
        clients.append(api)
        started.set()
        assert picked.wait(3)

    def query(api, stopped):
        assert started.wait(3)
        clients.append(api)
        picked.set()
        if stopped.wait(3):
            exited.set()

    monkeypatch.setenv("ARCHIVE_ROLE", "all")
    monkeypatch.setattr(worker, "processing_device", lambda: "cpu")
    monkeypatch.setattr(worker, "serve_indexing", indexing)
    monkeypatch.setattr(worker, "serve_queries", query)
    worker.main()
    assert exited.is_set()
    assert clients[0] is not clients[1]
    assert clients[0].url == clients[1].url


def test_poller_recovers_after_connection_failure(monkeypatch):
    from scripts.processing import archive_worker as worker

    stopped = Event()
    attempts = []

    def poll(api, *, appearance_only):
        attempts.append(appearance_only)
        if len(attempts) == 1:
            raise ConnectionError()
        stopped.set()
        return True

    monkeypatch.setattr(worker, "text_query", poll)
    worker.serve_queries(None, stopped, appearance_only=True)
    assert attempts == [True, True]


@pytest.fixture
def queue(monkeypatch):
    for name in ("pending", "last_poll", "queued_at"):
        monkeypatch.setattr(images, name, {})
    monkeypatch.setattr(images, "ARCHIVE_CLAIM_SECONDS", 0.01)
    yield
    assert not images.pending and not images.queued_at


def search():
    return images.infer(b"test", "model", "text", archive_query=True)


def test_warmup_defers_search_without_claiming_and_ready_poll_recovers(queue):
    async def run():
        assert await images.semantic_poll(warming=True, photos=True) is None
        with pytest.raises(HTTPException) as exc:
            await search()
        assert exc.value.headers == {"X-Search-State": "warming"}
        assert not images.pending
        assert not images.search_warming("detect")
        await images.semantic_poll()
        retry = asyncio.create_task(search())
        await asyncio.sleep(0)
        job = await images.semantic_poll()
        await images.finish(job["token"], {"model_id": "model"})
        assert await retry == {"model_id": "model"}
        images.last_poll.clear()
        images.last_poll["warming"] = -10
        assert not images.search_warming("text")

    asyncio.run(run())


def test_worker_reports_startup_until_encoder_ready(monkeypatch):
    from scripts.processing import archive_worker as worker

    started, release, stop = Event(), Event(), Event()
    calls = []

    class Encoder:
        def text(self, queries):
            started.set()
            assert release.wait(4)

    def poll(api, **options):
        calls.append(options)
        if options.get("warming"):
            assert started.wait(4)
            release.set()
        else:
            stop.set()
        if len(calls) > 3:
            stop.set()
        return True

    monkeypatch.setenv("ARCHIVE_WARM_TEXT", "1")
    monkeypatch.setattr(worker, "load_encoder", Encoder)
    monkeypatch.setattr(worker, "text_query", poll)
    worker.serve_queries(None, stop)
    assert calls[0] == {"warming": True}
    assert calls[-1] == {"appearance_only": False}


def test_claim_after_cold_query_preserves_waiting_request(queue):
    async def run():
        first = asyncio.create_task(search())
        await asyncio.sleep(0)
        job = await images.semantic_poll()
        second = asyncio.create_task(search())
        await asyncio.sleep(0.04)
        assert not second.done()
        await images.finish(job["token"], {"model_id": "model", "n": 1})
        job2 = await images.semantic_poll()
        await images.finish(job2["token"], {"model_id": "model", "n": 2})
        assert (await first)["n"] == 1
        assert (await second)["n"] == 2

    asyncio.run(run())


def test_missing_worker_busy_and_retry(queue):
    async def run():
        with pytest.raises(HTTPException, match="No recent contact"):
            await search()
        await images.semantic_poll()
        with pytest.raises(HTTPException, match="busy"):
            await search()
        retry = asyncio.create_task(search())
        await asyncio.sleep(0)
        job = await images.semantic_poll()
        await images.finish(job["token"], {"model_id": "model"})
        assert await retry == {"model_id": "model"}

    asyncio.run(run())


def test_disconnected_client_releases_query_slot(queue):
    class Closed:
        async def is_disconnected(self):
            return True

    with pytest.raises(HTTPException) as error:
        asyncio.run(images.infer(b"x", "model", "archive-appearance", request=Closed()))
    assert error.value.status_code == 499
