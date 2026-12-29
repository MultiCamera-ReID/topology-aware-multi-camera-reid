"""Invariants and core planner contract verification against the frozen H1 matrix."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.search.prompts import interpret

MATRIX_PATH = Path("tests/fixtures/r11h_search_matrix.json")


def _load_matrix() -> dict:
    return json.loads(MATRIX_PATH.read_text(encoding="utf-8"))


def _ist_window(row: dict) -> tuple[datetime, datetime] | None:
    if not row.get("picker_from") or not row.get("picker_until"):
        return None
    ist = ZoneInfo("Asia/Kolkata")
    return (
        datetime.fromisoformat(row["picker_from"]).replace(tzinfo=ist).astimezone(UTC),
        datetime.fromisoformat(row["picker_until"]).replace(tzinfo=ist).astimezone(UTC),
    )


def test_r11h_matrix_counts_and_frozen_fields():
    matrix = _load_matrix()
    standalone = matrix["standalone"]
    convs = matrix["conversations"]
    obs = matrix["observations"]
    unseen = matrix["unseen"]

    assert len(standalone) == 165
    assert len(convs) == 20
    assert len(obs) == 12
    assert len(unseen) >= 30
    assert sum(1 for row in standalone if row["orig_submitted"]) == 62

    ids = [row["id"] for row in standalone]
    assert len(set(ids)) == 165
    assert ids[0] == "SEARCH-001" and ids[-1] == "SEARCH-165"

    conv_ids = [row["id"] for row in convs]
    assert len(set(conv_ids)) == 20
    assert conv_ids[0] == "CONV-001" and conv_ids[-1] == "CONV-020"

    unseen_ids = [row["id"] for row in unseen]
    assert len(set(unseen_ids)) == len(unseen)

    required_keys = {
        "id",
        "mode",
        "prompt",
        "expected_intent",
        "expected_camera_scope",
        "expected_location",
        "expected_date",
        "expected_time_start_ist",
        "expected_time_end_ist",
        "expected_clothing",
        "expected_exclusions",
        "expected_ordering",
        "expected_limit",
        "expected_clarification",
        "expected_unsupported",
        "expected_submission_eligible",
        "expected_followup",
        "orig_verdict",
        "orig_submitted",
    }
    for row in standalone:
        missing = required_keys - row.keys()
        assert not missing, f"{row['id']} missing {missing}"


def test_r11h_core_edit_expectations_against_interpret():
    """Verify key R11c-R11g edit regressions directly from the frozen matrix."""
    matrix = _load_matrix()
    cameras = [
        {"id": f"cam-{i}", "name": f"Camera {i}", "location_id": "loc-stairs" if i == 0 else None}
        for i in range(8)
    ]
    locations = [
        {"id": "loc-stairs", "name": "Staircase"},
        {"id": "loc-empty", "name": "R2 demo entrance"},
    ]
    by_id = {row["id"]: row for row in matrix["standalone"]}

    # EDIT-049: typed cameras & exclusions (SEARCH-079..082, 087, 088)
    id_to_name = {c["id"]: c["name"] for c in cameras}
    for cid in ["SEARCH-079", "SEARCH-080", "SEARCH-081", "SEARCH-082", "SEARCH-087", "SEARCH-088"]:
        row = by_id[cid]
        res = interpret(
            row["prompt"],
            "Asia/Kolkata",
            locations,
            cameras,
            [],
            window=_ist_window(row),
        )
        got_names = sorted(id_to_name[i] for i in res["camera_scope"]["included_camera_ids"])
        assert got_names == sorted(row["expected_camera_scope"]), cid

    # EDIT-051: outside Staircase excludes Camera 0 (SEARCH-086)
    s86 = by_id["SEARCH-086"]
    res86 = interpret(
        s86["prompt"],
        "Asia/Kolkata",
        locations,
        cameras,
        [],
        window=_ist_window(s86),
    )
    assert sorted(id_to_name[i] for i in res86["camera_scope"]["included_camera_ids"]) == sorted(
        s86["expected_camera_scope"]
    )

    # EDIT-050: empty location requires clarification without crashing (SEARCH-085)
    s85 = by_id["SEARCH-085"]
    res85 = interpret(
        s85["prompt"],
        "Asia/Kolkata",
        locations,
        cameras,
        [],
        window=_ist_window(s85),
    )
    assert res85["status"] == "clarification"
    assert res85["camera_scope"]["included_camera_ids"] == []


def test_r11h_newly_fixed_search_regressions():
    """Verify H2 defects fixed before R11h sign-off."""
    matrix = _load_matrix()
    by_id = {row["id"]: row for row in matrix["standalone"]}
    unseen_by_id = {row["id"]: row for row in matrix["unseen"]}
    cameras = [
        {"id": f"cam-{i}", "name": f"Camera {i}", "location_id": "loc-stairs" if i == 0 else None}
        for i in range(8)
    ]
    locations = [
        {"id": "loc-stairs", "name": "Staircase"},
        {"id": "loc-empty", "name": "R2 demo entrance"},
    ]

    # SEARCH-092: Explicit All cameras vs typed Camera 2 must trigger conflict
    s92 = by_id["SEARCH-092"]
    res92 = interpret(
        s92["prompt"],
        "Asia/Kolkata",
        locations,
        cameras,
        [],
        window=_ist_window(s92),
        area={"mode": "all", "ids": []},
    )
    assert res92["status"] == "clarification"
    assert "location" in res92["conflicts"]

    # SEARCH-094: Unassigned cameras phrasing must clarify instead of silently all 8
    s94 = by_id["SEARCH-094"]
    res94 = interpret(
        s94["prompt"],
        "Asia/Kolkata",
        locations,
        cameras,
        [],
        window=_ist_window(s94),
    )
    assert res94["status"] == "clarification"
    assert res94["camera_scope"]["included_camera_ids"] == []

    # SEARCH-118, UNSEEN-021, UNSEEN-024: group posture, cycling, crouching must be unsupported
    for row in (by_id["SEARCH-118"], unseen_by_id["UNSEEN-021"], unseen_by_id["UNSEEN-024"]):
        res = interpret(
            row["prompt"],
            "Asia/Kolkata",
            locations,
            cameras,
            [],
            window=_ist_window(row),
        )
        assert res["status"] == "unsupported", row["id"]

    # UNSEEN-018: normalized clothing typos must not fail as unknown location
    u18 = unseen_by_id["UNSEEN-018"]
    res_u18 = interpret(
        u18["prompt"],
        "Asia/Kolkata",
        locations,
        cameras,
        [],
        window=_ist_window(u18),
    )
    assert res_u18["status"] == "ready"
    assert res_u18["appearance_phrase"] == "a grey hoodie and blue jeans"

    # UNSEEN-020: Red parka + duffel bag -> clothing supported, duffel bag omitted cleanly
    u20 = unseen_by_id["UNSEEN-020"]
    res_u20 = interpret(
        u20["prompt"],
        "Asia/Kolkata",
        locations,
        cameras,
        [],
        window=_ist_window(u20),
    )
    assert res_u20["appearance_phrase"] == "a red jacket"
    assert res_u20["omitted"] == ["a black duffel bag"]
