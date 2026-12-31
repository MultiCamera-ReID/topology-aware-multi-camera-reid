"""Independent archive candidate lists and query validation."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from app.api import images, search_plans
from app.search.archive_ranking import DEPTH, checked_vector, fusion, ranking_info
from fastapi import HTTPException


def row(track, second=0):
    return dict(
        track_id=track,
        observed_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=second),
    )


def order(visual, text, sort="relevance", limit=20):
    return [item["track_id"] for item in fusion(visual, text, sort, limit)]


def test_independent_shortlists_and_stable_fusion():
    a, b, c, d = [row(i) for i in range(4)]
    # A visual match can enter the result even when absent from text candidates.
    assert order([a, b], [c, b]) == [1, 0, 2]
    assert order([c, b], [c, b]) == [2, 1]
    assert order([a, b], [a, c]) == [0, 1, 2]
    result = fusion([b, b, a], [a, b], "relevance", 1)
    assert result[0]["track_id"] == 0
    assert result[0]["ranks"] == {"image": 2, "text": 1}
    assert result[0]["similarity"] == pytest.approx(1 / 61 + 1 / 62)
    assert order([], []) == []


def test_time_and_id_ties():
    early, late = row(2, 1), row(1, 2)
    assert order([late, early], [early, late]) == [2, 1]
    assert order([late, early], [late, early], "earliest", 1) == [2]
    assert order([early, late], [early, late], "latest", 1) == [1]


@pytest.mark.parametrize("mode", ["text", "photo", "combined"])
def test_global_camera_order_before_limit(monkeypatch, mode):
    from types import SimpleNamespace

    from app.api import archive_search as search

    pool = [
        dict(row(i, second), camera_id=i, similarity=score, evidence={"confidence": detection})
        for i, second, score, detection in [
            (0, 0, .7, .99), (3, 2, .9, .75), (2, 1, .9, .75), (1, 1, .9, .75)
        ]
    ]
    db = SimpleNamespace(scalars=lambda *_: SimpleNamespace(all=lambda: list(range(4))))
    monkeypatch.setattr(search, "_rank_slice", lambda *args, **kw: [pool[args[7][0]]])
    monkeypatch.setattr(search, "hydrate", lambda db, site, rows, *args: rows)
    vector = None if mode == "photo" else [1]
    photo = None if mode == "text" else [1]
    results = search.retrieve(db, None, None, None, vector, "relevance", 3, None,
                              slice_size=1, image_vector=photo)
    assert [r["track_id"] for r in results] == [1, 2, 3]


def test_depth_against_exhaustive_fixture():
    # A strong agreement at rank 120 is invisible to top-100 per-input retrieval.
    common = [row(i) for i in range(1000)]
    visual = common[:]
    text = common[600:719] + common[119:600] + common[:119] + common[719:]
    exhaustive = order(visual, text, limit=100)
    assert order(visual[:100], text[:100], limit=100) != exhaustive
    assert order(visual[:512], text[:512], limit=100) != exhaustive
    assert order(visual[:DEPTH], text[:DEPTH], limit=100) == exhaustive


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        [1.0],
        [0, 0],
        [0.5, 0],
        [True, 0],
        [float("nan"), 0],
        [float("inf"), 0],
    ],
)
def test_query_validation(bad):
    with pytest.raises(HTTPException) as exc:
        checked_vector({"vector": bad}, 2)
    assert exc.value.status_code == 502
    assert checked_vector({"vector": [0.6, 0.8]}, 2) == [0.6, 0.8]


def test_image_only_scope_and_ranking_version(monkeypatch):
    monkeypatch.setattr(
        search_plans,
        "_features",
        lambda: dict(semantic="s", appearance="a", tracking="t"),
    )
    parsed = dict(intent="person_search", attributes={})
    search_plans.describe_input(parsed, "revision")
    assert set(search_plans.search_features(parsed)) == {"tracking", "appearance"}
    parsed["attributes"] = {"colors": ["blue"]}
    search_plans.describe_input(parsed, "revision")
    assert "semantic" in search_plans.search_features(parsed)
    assert parsed["retrieval"] == ranking_info("combined")
    parsed["retrieval"]["candidate_depth"] = 1
    with pytest.raises(HTTPException) as exc:
        search_plans.search_features(parsed)
    assert exc.value.status_code == 409


def test_appearance_job_requires_capable_worker_and_releases_slot():
    async def exercise():
        task = asyncio.create_task(images.infer(b"crop", "model", "archive-appearance"))
        await asyncio.sleep(0)
        assert images.claim(False) is None
        assert images.claim(True, photos=True) is None
        job = images.claim(True, appearance=True, text_jobs=False)
        await images.finish(job["token"], {"error": "Worker unavailable"})
        with pytest.raises(HTTPException) as exc:
            await task
        assert exc.value.status_code == 503
        assert not images.pending

    asyncio.run(exercise())


@pytest.mark.parametrize("mode", ["text", "image", "combined"])
def test_query_worker_selection(monkeypatch, mode):
    from app.api import archive_search

    calls = []

    async def infer(data, model, action, **kwargs):
        calls.append(action)
        dimensions = 512 if action == "text" else 1280
        return {"vector": [1.0] + [0.0] * (dimensions - 1), "preprocessing": "prep"}

    monkeypatch.setattr(archive_search, "infer", infer)
    monkeypatch.setattr(archive_search, "encode_crop", lambda photo: b"image")
    monkeypatch.setattr(archive_search, "photo_revision", lambda *args: "revision")
    semantic, visual = asyncio.run(
        archive_search.query_vectors(
            None, None, {"input_mode": mode}, mode != "text", ("model", "prep")
        )
    )
    assert bool(semantic) == (mode != "image")
    assert bool(visual) == (mode != "text")
    assert (
        calls
        == {
            "image": ["archive-appearance"],
            "text": ["text"],
            "combined": ["archive-appearance", "text"],
        }[mode]
    )


@pytest.mark.parametrize(
    "failure, status", [("text", 503), ("image", 503), ("mismatch", 409)]
)
def test_combined_query_never_drops_a_failed_input(monkeypatch, failure, status):
    from app.api import archive_search

    async def infer(data, model, action, **kwargs):
        if failure == "image" or action == "text":
            raise TimeoutError
        return {
            "vector": [1.0] + [0.0] * 1279,
            "preprocessing": "bad" if failure == "mismatch" else "prep",
        }

    monkeypatch.setattr(archive_search, "infer", infer)
    monkeypatch.setattr(archive_search, "encode_crop", lambda photo: b"image")
    monkeypatch.setattr(archive_search, "photo_revision", lambda *args: "revision")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            archive_search.query_vectors(
                None, None, {"input_mode": "combined"}, True, ("model", "prep")
            )
        )
    assert exc.value.status_code == status
