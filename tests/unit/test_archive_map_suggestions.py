import json

import numpy as np
from app.api import topology_generation
from app.topology.archive_suggestions import (
    Sample,
    camera_pair,
    changes_since,
    summarize,
)


def samples(camera, offset, clock="synchronized"):
    vectors = np.eye(3, dtype=np.float32)
    return [
        Sample(
            f"{camera}-{index}",
            camera,
            [base + offset + frame * 0.25 for frame in range(3)],
            clock,
            vectors[index],
            {"camera_id": camera},
        )
        for index, base in enumerate((10, 50, 90))
    ]


def test_independent_transitions_and_synchronous_overlap():
    left, right, overlap = samples("A", 0), samples("B", 8), samples("C", 8.05)
    transitions, _ = camera_pair(left, right, True)
    overlaps, _ = camera_pair(right, overlap, True)
    suggestions, weak = summarize(transitions + overlaps)

    assert weak == 0
    assert [
        (row["source_camera_id"], row["target_camera_id"], row["relationship"])
        for row in suggestions
    ] == [("A", "B", "transition"), ("B", "C", "overlap")]
    assert suggestions[0]["travel_seconds"] == [7.5, 7.5, 7.5]
    assert suggestions[1]["travel_seconds"] is None
    assert all(row["support"] == len(row["examples"]) == 3 for row in suggestions)
    assert all(row["uncertainty"] == "high" for row in suggestions)


def test_clock_verification_and_similar_appearance():
    left = samples("A", 0)
    right = samples("B", 8)
    assert camera_pair(left, right, False)[1]["clock_skipped"] == 3
    assert camera_pair(left, samples("B", 8, "other-clock"), True)[0] == []
    assert camera_pair(left, samples("B", 8, "unverified"), True)[0] == []

    right[1].vector = right[0].vector
    events, metrics = camera_pair(left, right, True)
    assert len(events) == 1
    assert metrics["ambiguous_or_weak"] > 0
    assert summarize(events) == ([], 1)


def test_no_votes_from_duplicate_windows_or_shortcut_routes():
    left, middle, right = samples("A", 0), samples("B", 5), samples("C", 11)
    first, _ = camera_pair(left, middle, True)
    second, _ = camera_pair(middle, right, True)
    shortcut, _ = camera_pair(left, right, True)
    suggestions, weak = summarize(first + second + shortcut)
    assert weak == 0
    assert [
        (row["source_camera_id"], row["target_camera_id"]) for row in suggestions
    ] == [("A", "B"), ("B", "C")]

    clustered = [{**row, "start_b": 10 + index} for index, row in enumerate(first)]
    assert summarize(clustered) == ([], 1)


def test_refresh_reports_only_new_updated_and_withdrawn_evidence():
    def route(source, target, support=3, kind="transition"):
        return dict(
            source_camera_id=source,
            target_camera_id=target,
            relationship=kind,
            support=support,
        )

    cross = route("A", "B")
    old = route("A", "C")
    old_overlap = route("C", "B", kind="overlap")
    revised_overlap = route("B", "C", 4, kind="overlap")
    added = route("D", "A")
    assert changes_since(
        [cross, old, old_overlap], [cross, revised_overlap, added]
    ) == {
        "new": ["transition:D:A"],
        "updated": ["overlap:B:C"],
        "withdrawn": [old],
    }
    assert changes_since([cross], [cross]) == {
        "new": [],
        "updated": [],
        "withdrawn": [],
    }


def test_automatic_pair_reuses_evidence_until_one_input_changes(monkeypatch):
    class Cache:
        saved = None

        def scalar(self, _query, params):
            if self.saved and self.saved["key"] == params["key"]:
                return json.loads(self.saved["payload"])
            return None

        def execute(self, _query, params):
            self.saved = params

    db = Cache()
    row = {
        "automatic_revision": 1,
        "site_id": "site",
        "sample_keys": {"A": "old", "B": "stable"},
        "sample": {"A": ["A"], "B": ["B"]},
        "review": {"clocks_verified": True},
    }
    attempts = []

    def load_samples(_db, _run, ids):
        attempts.extend(ids)
        return samples(ids[0], 0 if ids[0] == "A" else 8)

    monkeypatch.setattr(topology_generation, "_load_samples", load_samples)
    first = topology_generation._pair_payload(db, row, "A", "B")
    second = topology_generation._pair_payload(db, row, "A", "B")
    assert first["events"] == second["events"]
    assert (
        first["metrics"]["recomputed_pairs"] == second["metrics"]["reused_pairs"] == 1
    )
    assert attempts == ["A", "B"]

    row["sample_keys"]["A"] = "replacement"
    replaced = topology_generation._pair_payload(db, row, "A", "B")
    assert replaced["metrics"]["recomputed_pairs"] == 1
    assert attempts == ["A", "B", "A", "B"]
