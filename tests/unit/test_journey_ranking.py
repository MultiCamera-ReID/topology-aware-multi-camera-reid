from datetime import UTC, datetime, timedelta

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

    unverified = {**items[1], "clock_revision": "different"}
    assert not rank_reference(reference, [unverified], edges)[0]["timing_used"]
