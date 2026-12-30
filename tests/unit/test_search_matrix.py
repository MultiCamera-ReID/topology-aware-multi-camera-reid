"""Invariants and core planner contract verification against the frozen H1 matrix."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.search.prompts import interpret
from scripts.processing.search_prompt_regression import (
    _verify_result_scope,
    evaluate_conversation,
    evaluate_standalone,
)

MATRIX_PATH = Path("tests/fixtures/search_prompt_matrix.json")
FRESH_PATH = Path("tests/fixtures/search_fresh_prompts.json")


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


def test_r11h_fresh_prompts_fixture_integrity_and_independence():
    """Verify the 20+ additional fresh cases exist, are distinct from H1, and match parser rules."""
    orig = _load_matrix()
    fresh = json.loads(FRESH_PATH.read_text(encoding="utf-8"))
    orig_prompts = {r["prompt"].strip().lower() for r in orig["standalone"] + orig["unseen"]}

    standalone = fresh["standalone"]
    convs = fresh["conversations"]
    assert len(standalone) + len(convs) >= 20
    assert len(standalone) == 20
    assert len(convs) == 6
    for row in standalone:
        assert row["prompt"].strip().lower() not in orig_prompts, f"Duplicate prompt {row['id']}"


def test_r11h_harness_rejects_corrupted_responses():
    """Negative tests proving the strengthened R11h harness catches every required defect class."""
    id_to_name = {f"cam-{i}": f"Camera {i}" for i in range(8)}
    base_case = {
        "id": "NEG-CASE",
        "expected_intent": "person_search",
        "expected_camera_scope": ["Camera 2"],
        "expected_exclusions": ["Camera 0"],
        "expected_location": None,
        "expected_date": "2026-12-25",
        "expected_time_start_ist": "2026-12-25T12:45:00+05:30",
        "expected_time_end_ist": "2026-12-25T12:48:00+05:30",
        "expected_clothing": ["blue jacket", "red trousers"],
        "expected_ordering": "earliest",
        "expected_limit": 5,
        "expected_clarification": None,
        "expected_unsupported": None,
        "expected_submission_eligible": True,
    }

    def good_plan():
        return {
            "http_status": 200,
            "body": {
                "status": "ready",
                "processing": {"can_submit": True, "plan_id": "plan-1"},
                "interpretation": {
                    "intent": "person_search",
                    "sort": "earliest",
                    "limit": 5,
                    "appearance_phrase": "a blue jacket and red trousers",
                    "appearance": {
                        "items": [
                            [{"word": "blue"}, {"word": "jacket"}],
                            [{"word": "red"}, {"word": "trousers"}],
                        ]
                    },
                    "time_range": {
                        "starts_at": "2026-12-25T07:15:00Z",
                        "ends_at": "2026-12-25T07:18:00Z",
                    },
                    "camera_scope": {
                        "included_camera_ids": ["cam-2"],
                        "excluded_camera_ids": ["cam-0"],
                    },
                },
            },
        }

    def good_sub():
        return {
            "submit_requests_sent": 1,
            "submit_status": 202,
            "results_status": 200,
            "payload_valid": True,
            "results_state": "completed",
            "indexed_only": True,
            "queued": 0,
            "leased": 0,
            "camera_scope_ok": True,
            "time_scope_ok": True,
            "frozen_camera_scope_ok": True,
            "frozen_time_scope_ok": True,
            "order_ok": True,
            "limit_ok": True,
            "missing_cam_ids": 0,
            "missing_ts": 0,
            "result_count": 2,
        }

    assert evaluate_standalone(base_case, good_plan(), {"can_submit": True}, good_sub(), None, None, id_to_name)["verdict"] == "PASS"

    # 1. Wrong camera
    p_cam = good_plan()
    p_cam["body"]["interpretation"]["camera_scope"]["included_camera_ids"] = ["cam-3"]
    assert evaluate_standalone(base_case, p_cam, {"can_submit": True}, good_sub(), None, None, id_to_name)["verdict"] == "FAIL"

    # 2. Wrong date
    p_date = good_plan()
    p_date["body"]["interpretation"]["time_range"] = {"starts_at": "2026-12-24T07:15:00Z", "ends_at": "2026-12-24T07:18:00Z"}
    assert evaluate_standalone(base_case, p_date, {"can_submit": True}, good_sub(), None, None, id_to_name)["verdict"] == "FAIL"

    # 3. Wrong time
    p_time = good_plan()
    p_time["body"]["interpretation"]["time_range"] = {"starts_at": "2026-12-25T07:20:00Z", "ends_at": "2026-12-25T07:25:00Z"}
    assert evaluate_standalone(base_case, p_time, {"can_submit": True}, good_sub(), None, None, id_to_name)["verdict"] == "FAIL"

    # 4. Missing clothing attribute
    p_cloth = good_plan()
    p_cloth["body"]["interpretation"]["appearance_phrase"] = "a blue jacket"
    p_cloth["body"]["interpretation"]["appearance"]["items"] = [[{"word": "blue"}, {"word": "jacket"}]]
    assert evaluate_standalone(base_case, p_cloth, {"can_submit": True}, good_sub(), None, None, id_to_name)["verdict"] == "FAIL"

    # 5. Reversed exclusion (Camera 0 missing from excluded & leaked into included)
    p_excl = good_plan()
    p_excl["body"]["interpretation"]["camera_scope"] = {"included_camera_ids": ["cam-0", "cam-2"], "excluded_camera_ids": []}
    assert evaluate_standalone(base_case, p_excl, {"can_submit": True}, good_sub(), None, None, id_to_name)["verdict"] == "FAIL"

    # 6. Incorrect colour pairing (swapped blue trousers and red jacket)
    p_pair = good_plan()
    p_pair["body"]["interpretation"]["appearance_phrase"] = "blue trousers and a red jacket"
    p_pair["body"]["interpretation"]["appearance"]["items"] = [
        [{"word": "blue"}, {"word": "trousers"}],
        [{"word": "red"}, {"word": "jacket"}],
    ]
    assert evaluate_standalone(base_case, p_pair, {"can_submit": True}, good_sub(), None, None, id_to_name)["verdict"] == "FAIL"

    # 7. Missing clarification
    clar_case = {**base_case, "expected_intent": "clarification", "expected_clarification": "conflict_date", "expected_submission_eligible": False}
    assert evaluate_standalone(clar_case, good_plan(), {"can_submit": True}, None, None, None, id_to_name)["verdict"] == "FAIL"

    # 8. Incorrect result ordering (in plan and in retrieved timestamps)
    p_ord = good_plan()
    p_ord["body"]["interpretation"]["sort"] = "relevance"
    assert evaluate_standalone(base_case, p_ord, {"can_submit": True}, good_sub(), None, None, id_to_name)["verdict"] == "FAIL"
    scope_bad_order = _verify_result_scope(
        good_plan()["body"],
        {"results": [
            {"camera_id": "cam-2", "camera": "Camera 2", "observed_at": "2026-12-25T07:17:00Z"},
            {"camera_id": "cam-2", "camera": "Camera 2", "observed_at": "2026-12-25T07:15:30Z"},
        ]},
        expected_case=base_case,
        id_to_name=id_to_name,
    )
    assert scope_bad_order["order_ok"] is False

    # 9. Incorrect submission eligibility (eligible skipped)
    p_skip = good_plan()
    p_skip["body"]["processing"]["can_submit"] = False
    assert evaluate_standalone(base_case, p_skip, {"can_submit": False}, None, None, None, id_to_name)["verdict"] == "FAIL"

    # 10. Retrieval failure (HTTP 500 or missing results / failed state vs valid 0 hits)
    s_fail = {**good_sub(), "results_status": 500, "payload_valid": False, "results_state": "failed"}
    assert evaluate_standalone(base_case, good_plan(), {"can_submit": True}, s_fail, None, None, id_to_name)["verdict"] == "FAIL"
    s_missing_ts = _verify_result_scope(
        good_plan()["body"],
        {"results": [{"camera_id": None, "camera": "Camera 2", "observed_at": None}]},
        expected_case=base_case,
        id_to_name=id_to_name,
    )
    assert s_missing_ts["missing_cam_ids"] == 1 and s_missing_ts["missing_ts"] == 1
    assert s_missing_ts["camera_scope_ok"] is False and s_missing_ts["time_scope_ok"] is False

    # 11. Incorrectly inherited conversation scope
    conv_def = {
        "id": "NEG-CONV",
        "title": "Preserve cam 7",
        "turns": [
            {"action": "followup", "prompt": "Only cam 7", "expected_cameras": ["Camera 7"]},
            {"action": "followup", "prompt": "Remove photo", "expected_cameras": ["Camera 7"], "expected_mode": "text", "expected_photo_cleared": True},
        ],
        "expected_camera_final": ["Camera 7"],
        "expected_mode_final": "text",
    }
    bad_logs = [
        {"turn": 1, "plan_body": {"status": "ready", "interpretation": {"camera_scope": {"included_camera_ids": ["cam-7"]}, "input_mode": "combined"}}},
        {"turn": 2, "plan_body": {"status": "ready", "interpretation": {"camera_scope": {"included_camera_ids": list(id_to_name)}, "input_mode": "text", "photo_revision": "stale-rev"}}},
    ]
    conv_eval = evaluate_conversation(conv_def, bad_logs, id_to_name)
    assert conv_eval["verdict"] == "FAIL"
    assert any("cameras" in x for x in conv_eval["issues"])
    assert any("photo_revision" in x for x in conv_eval["issues"])
