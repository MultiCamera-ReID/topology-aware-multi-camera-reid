from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.storage.scheduler import _indexed_coverage


def test_review_pins_attempts_and_requires_all_compatible_stages():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    middle = start + timedelta(minutes=5)
    end = middle + timedelta(minutes=5)
    features = {
        stage: stage + "-v1" for stage in ("tracking", "appearance", "semantic")
    }
    camera = uuid4()
    head, tail = uuid4(), uuid4()
    segments = [
        dict(segment_id=id_, camera_id=camera, requested_start=low, requested_end=high)
        for id_, low, high in ((head, start, middle), (tail, middle, end))
    ]
    jobs = {}
    for segment in (head, tail):
        tracking = uuid4()
        for stage, fingerprint in features.items():
            jobs[segment, stage, fingerprint] = {
                "id": tracking if stage == "tracking" else uuid4(),
                "stage": stage,
                "attempt": 1,
                "state": "complete",
                "prerequisites": [] if stage == "tracking" else [tracking],
            }
    semantic = jobs[tail, "semantic", features["semantic"]]
    semantic["state"] = "pending"
    registered = [
        dict(camera_id=str(camera), requested_seconds=600, covered_seconds=600, gaps=[])
    ]

    def inspect(snapshot=None):
        return _indexed_coverage(
            start, end, registered, segments, jobs, features, [], [], {}, snapshot
        )

    review = inspect()
    assert review["segments"] == segments[:1]
    assert review["coverage"][0]["covered_seconds"] == 300
    assert review["coverage"][0]["index_gaps"][0]["reason"] == "pending"
    assert review["work_counts"] == {"cached": 3, "shared": 0, "to_queue": 0}
    snapshot = review["indexed_work"]

    semantic["state"] = "complete"
    assert inspect()["segments"] == segments
    assert inspect(snapshot)["segments"] == segments[:1]

    jobs[head, "tracking", features["tracking"]]["attempt"] += 1
    assert inspect(snapshot)["segments"] == []

    semantic["prerequisites"] = [uuid4()]
    assert inspect()["segments"] == segments[:1]
