from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from app.api import archive_search
from app.search.prompts import _quantity, interpret


@pytest.mark.parametrize(
    "prompt,limit,order",
    [
        ("Earliest person in red jacket", 20, "earliest"),
        ("Latest person in blue denim jacket", 20, "latest"),
        ("Show the earliest three", 3, "earliest"),
        ("Only 2 earliest", 2, "earliest"),
        ("Latest sightings first", 20, "latest"),
        ("Show top 5", 5, "relevance"),
        ("last 2 hours", 20, "relevance"),
    ],
)
def test_order_and_limit(prompt, limit, order):
    assert _quantity(prompt) == (limit, order)


@pytest.mark.parametrize("mode", ["text", "image", "combined"])
@pytest.mark.parametrize("sort,expected", [("earliest", [1, 2]), ("latest", [3, 1])])
def test_relevance_before_time(monkeypatch, mode, sort, expected):
    db = MagicMock()
    db.scalars.return_value.all.return_value = ["a", "b"]

    def row(key, second, score):
        return dict(
            track_id=key,
            observed_at=datetime(2026, 1, 1, 0, 0, second, tzinfo=UTC),
            similarity=score,
        )

    def rank(db, site, request, model, vector, order, depth, segments, appearance):
        assert order == "relevance" and depth == 768
        return (
            [row(1, 3, 0.91), row(0, 1, 0.1)]
            if segments == ["a"]
            else [row(3, 4, 0.92), row(2, 3, 0.91)]
        )

    monkeypatch.setattr(archive_search, "_rank_slice", rank)
    monkeypatch.setattr(archive_search, "hydrate", lambda db, site, rows, *args: rows)
    rows = archive_search.retrieve(
        db,
        None,
        None,
        None,
        None if mode == "image" else [1],
        sort,
        2,
        ("image", "v1"),
        image_vector=None if mode == "text" else [2],
        slice_size=1,
    )
    assert [r["track_id"] for r in rows] == expected


@pytest.mark.parametrize("text", ["count tracklets", "which camera was most crowded"])
def test_stats(text):
    result = interpret(
        text + " yesterday",
        "UTC",
        [],
        [dict(id="a", name="Camera 2", location_id=None)],
        [],
    )
    assert result["intent"] == "tracklet_statistics"
    assert result["status"] == "ready"


@pytest.mark.parametrize(
    "prompt",
    [
        "first sighting per camera",
        "deduplicate repeated sightings",
        "count total visits in yellow hoodie",
    ],
)
def test_unsupported_grouping(prompt):
    assert (
        interpret(prompt + " yesterday", "UTC", [], [], [])["status"] == "unsupported"
    )


def test_fresh_outfit_and_camera_refinement():
    from app.search.refinement import merge_followup

    cameras = [
        {"id": str(i), "name": f"Camera {i}", "location_id": None} for i in (2, 5)
    ]

    def parse(text):
        return interpret(text, "UTC", [], cameras, [])

    prior = parse("Red sweater blue jeans yesterday")
    for prompt, phrase, ids in [
        ("White t-shirt on Camera 2", "a white t-shirt", ["2"]),
        ("Include Camera 5 too", "a white t-shirt", ["2", "5"]),
        (
            "Instead look for black hoodie with white pants",
            "a black hoodie and white pants",
            ["2", "5"],
        ),
        ("Show the earliest three", "a black hoodie and white pants", ["2", "5"]),
    ]:
        prior = merge_followup(prior, parse(prompt), prompt)
        assert prior["appearance_phrase"] == phrase
        assert prior["camera_scope"]["included_camera_ids"] == ids
        assert prior["status"] == "ready"
    assert (prior["limit"], prior["sort"]) == (3, "earliest")


def test_combined_relevance_respects_limit(monkeypatch):
    db = MagicMock()
    db.scalars.return_value.all.return_value = ["a"]

    def rank(db, site, request, model, vector, order, depth, segments, appearance):
        assert order == "relevance" and depth == 768
        return [
            dict(
                track_id=i,
                observed_at=datetime(2026, 1, 1, 0, 0, i % 50, tzinfo=UTC),
                similarity=1.0 - i * 0.001,
            )
            for i in range(150)
        ]

    monkeypatch.setattr(archive_search, "_rank_slice", rank)
    monkeypatch.setattr(archive_search, "hydrate", lambda db, site, rows, *args: rows)
    rows = archive_search.retrieve(
        db,
        None,
        None,
        None,
        [1],
        "relevance",
        20,
        ("image", "v1"),
        image_vector=[2],
        slice_size=1,
    )
    assert len(rows) == 20
