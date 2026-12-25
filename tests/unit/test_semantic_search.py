import asyncio
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from app.api import images, semantic
from app.reid.semantic import MODEL, rank_candidates
from fastapi import HTTPException
from pydantic import ValidationError


def test_text_jobs_never_reach_image_worker():
    async def exercise():
        task = asyncio.create_task(images.infer(b"red jacket", MODEL, "text"))
        await asyncio.sleep(0)
        assert await images.poll() is None
        claim = await images.semantic_poll()
        assert claim["model_id"] == MODEL
        await images.finish(claim["token"], dict(model_id=MODEL, vector=[1]))
        assert (await task)["vector"] == [1]
        assert not images.pending

    asyncio.run(exercise())


def test_index_validation_and_resume():
    session = Mock()
    for model, vec in [
        ("wrong", [1] + [0] * 511),
        (MODEL, [0] * 512),
        (MODEL, [1] * 1280),
    ]:
        with pytest.raises(HTTPException):
            semantic.save(
                semantic.Result(rid=uuid4(), model=model, items=[("a", 1, vec)]),
                session,
            )
    session.commit.assert_not_called()
    semantic.save(
        semantic.Result(rid=uuid4(), model=MODEL, items=[("a", 1, [1] + [0] * 511)]),
        session,
    )
    assert "embedding IS NULL" in str(session.execute.call_args.args[0])
    session.commit.assert_called_once()


@pytest.mark.parametrize("value", ["", "   ", "z" * 301])
def test_invalid_description(value):
    with pytest.raises(ValidationError):
        semantic.Description(description=value)


def test_fusion_and_weak_results():
    text = {"a": 0.31, "b": 0.32, "c": 0.20, "d": 0.21}
    image = {"a": 0.92, "b": 0.61, "c": 0.65, "d": 0.72}
    threshold, only = rank_candidates(text)
    assert threshold == 0.27 and only["b"][0] > only["a"][0]
    _, both = rank_candidates(text, image)
    assert both["a"][0] > both["b"][0] and both["a"][1] and not both["b"][1]
    _, flat = rank_candidates(dict.fromkeys(text, 0.21), image)
    assert not any(accepted for _, accepted in flat.values())


def test_large_gallery_weak_outlier_stays_optional():
    scores = dict.fromkeys(range(1308), 0.21)
    scores[1] = 0.303
    scores[2] = 0.33
    threshold, ranked = rank_candidates(scores)
    assert threshold == pytest.approx(0.31)
    assert not ranked[1][1] and ranked[2][1]
    image = dict.fromkeys(scores, 0.4)
    image[2] = 0.65
    assert not rank_candidates(scores, image)[1][2][1]


def test_launcher_queue_starts_semantic_process(monkeypatch):
    from scripts.processing import queue_worker

    url = "http://127.0.0.1:8077"
    monkeypatch.setattr(
        queue_worker, "load_settings", lambda: SimpleNamespace(api_base_url=url)
    )
    threads = Mock()
    monkeypatch.setattr(queue_worker.threading, "Thread", threads)
    monkeypatch.setattr(queue_worker, "Client", Mock(side_effect=KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        queue_worker.main()
    threads.assert_any_call(
        target=queue_worker.semantic_worker, args=(url,), daemon=True
    )
    threads.assert_any_call(target=queue_worker.images, args=(url,), daemon=True)
    assert threads.return_value.start.call_count == 2
    run = Mock(side_effect=KeyboardInterrupt)
    monkeypatch.setattr(queue_worker.subprocess, "run", run)
    with pytest.raises(KeyboardInterrupt):
        queue_worker.semantic_worker(url)
    assert run.call_args.args[0][1:3] == ["-m", "scripts.processing.semantic_worker"]
    assert run.call_args.kwargs["env"]["API_BASE_URL"] == url


def test_anchor_direction_and_fallback():
    anchor = semantic.Anchor(camera=0, seconds=15)
    row = SimpleNamespace(
        camera=1,
        start_us=20000000,
        end_us=23000000,
        similarity=0.22,
        frame=13,
        track="t",
    )
    graph = {
        "graph": {"config": {"version": "scout-geometry-v1"}},
        "edges": [dict(source=0, target=1, adjacent=True, seconds=[3, 5, 7])],
    }
    query = semantic.Description(description="a hat", anchor=anchor)
    hit = semantic.rank_results([row], query, graph)["matches"]["t"]
    assert hit["route"] and not hit["accepted"] and hit["frame"] == 13
    assert not semantic.route_support(None, row, graph)
    assert not semantic.route_support(anchor, row, {})
    anchor.seconds = 28
    assert not semantic.route_support(anchor, row, graph)
    graph["edges"][0].update(source=1, target=0)
    assert semantic.route_support(anchor, row, graph)
    anchor.seconds = 100
    assert not semantic.route_support(anchor, row, graph)


def test_wrong_run_and_partial_index_rejected_before_inference(monkeypatch):
    row = SimpleNamespace(payload={"sources": [{"camera": 0}]})
    monkeypatch.setattr(semantic, "fetch", lambda *args, **kwargs: row)
    monkeypatch.setattr(
        semantic, "status", lambda *args: dict(done=1, total=2, error=None)
    )
    for extra in [dict(image={"a": 0.9}, image_run=uuid4()), {}]:
        query = semantic.Description(description="red shirt", **extra)
        with pytest.raises(HTTPException) as exc:
            asyncio.run(semantic.search_description(uuid4(), query, Mock()))
        assert exc.value.status_code == 409
