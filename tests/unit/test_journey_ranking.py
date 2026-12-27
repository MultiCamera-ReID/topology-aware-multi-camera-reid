from datetime import UTC, datetime, timedelta

import numpy as np

from app.association import archive
from app.association.archive import rank_reference


def test_reference_ranking_applies_direction_and_preserves_unknown_routes():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    reference = {
        "camera_id": "gate",
        "clock_revision": "verified",
        "observed_at": start,
        "track_start": start,
        "track_end": start + timedelta(seconds=3),
    }

    def candidate(camera, seconds, track):
        time = start + timedelta(seconds=seconds)
        return {
            **reference,
            "camera_id": camera,
            "track_id": track,
            "observed_at": time,
            "track_start": time,
            "track_end": time + timedelta(seconds=1),
            "similarity": 0.6,
        }

    edges = [
        {
            "source_camera_id": "gate",
            "target_camera_id": "lobby",
            "relationship": "transition",
            "travel_seconds": [8, 10, 12],
            "uncertainty": "low",
        }
    ]
    items = [
        candidate("lobby", -12, "reverse"),
        candidate("lobby", 13, "forward"),
        candidate("gate", 30, "same"),
    ]
    rows = rank_reference(reference, items, edges)
    assert [row["track_id"] for row in rows] == ["forward", "reverse", "same"]
    assert rows[0]["timing_used"]
    assert rows[1]["topology_reason"] == "unknown_route"
    assert rows[2]["topology_reason"] == "same_camera"
    no_map = rank_reference(reference, items, None)
    assert [row["track_id"] for row in no_map] == ["reverse", "forward", "same"]
    assert {row["topology_reason"] for row in no_map} == {"appearance_only"}

    unverified = {**items[1], "clock_revision": "different"}
    assert not rank_reference(reference, [unverified], edges)[0]["timing_used"]


def test_map_off_skips_graph_calls_and_keeps_appearance_groups(monkeypatch):
    def unexpected_graph(*args, **kwargs):
        raise AssertionError("Map-off search constructed or scored a camera graph")

    monkeypatch.setattr(archive, "_graph", unexpected_graph)
    monkeypatch.setattr(archive, "score", unexpected_graph)
    when = datetime(2026, 1, 1, tzinfo=UTC)
    vector = np.zeros(1280)
    vector[0] = 1.0
    sightings = [
        dict(camera_id=camera, camera=camera, track_id=camera, clock_revision="clock",
             observed_at=when, track_start=when, track_end=when + timedelta(seconds=1),
             appearance_vector=vector, similarity=1.0)
        for camera in ("gate", "lobby")
    ]
    ranked = rank_reference(sightings[0], sightings[1:], None)
    assert ranked[0]["topology_reason"] == "appearance_only"
    rows, association = archive.associate_results(
        sightings, ["gate", "lobby"], [], 0, "request"
    )
    assert rows[0]["appearance_group"] == rows[1]["appearance_group"]
    assert all("topology_group" not in row for row in rows)
    assert association["candidate_pairs"] == []
