"""Regression cases from the operator's English prompt walkthrough."""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.api import search_plans as plans
from app.search.prompts import interpret
from app.search.refinement import merge_followup
from fastapi.encoders import jsonable_encoder

NOW = datetime(2027, 1, 1, tzinfo=UTC)
START = datetime(2026, 12, 29, 18, 30, tzinfo=UTC)
WINDOW = START, START + timedelta(seconds=6)
CAMERAS = [{"id": str(i), "name": f"Camera {i}", "location_id": None} for i in range(5)]


def parse(prompt, window=WINDOW, **kwargs):
    return interpret(
        prompt, "Asia/Kolkata", [], CAMERAS, [], NOW, window=window, **kwargs
    )


@pytest.mark.parametrize(
    "prompt,reason",
    [
        ("Where will the person in grey hoodie go next?", "predict"),
        ("Which camera will she appear on next?", "predict"),
        ("Someone seen on cam_0 then cam_1 within 10 seconds", "order"),
        ("Red shirt on camera one followed by camera two", "order"),
        ("What is John Smith wearing today?", "name"),
    ],
)
def test_unsupported_meaning(prompt, reason):
    result = parse(prompt)
    assert result["status"] == "unsupported"
    assert reason in " ".join(result["limitations"]).lower()
    assert (
        merge_followup(parse("red jacket"), result, prompt)["status"] == "unsupported"
    )


def test_camera_list_and_history_stay_available():
    result = parse("Someone in grey on cam_0 and cam_1")
    assert result["status"] == "ready"
    assert sorted(result["camera_scope"]["included_camera_ids"]) == ["0", "1"]
    assert parse("Where did this person go next?")["status"] == "clarification"


def test_sighting_followup():
    first = parse("Show me the first five sightings")
    latest = parse("Show me the latest sightings")
    camera = parse("Show earliest 3 sightings in Camera 3")
    assert first["status"] == latest["status"] == camera["status"] == "ready"
    assert (first["sort"], first["limit"], latest["sort"]) == ("earliest", 5, "latest")
    assert camera["camera_scope"]["included_camera_ids"] == ["3"]
    assert camera["limit"] == 3
    prompt = "Find the same person in another camera"
    result = merge_followup(camera, parse(prompt), prompt)
    assert result["status"] == "clarification"
    assert "Lock person" in " ".join(result["clarifications"])
    assert "match that place" not in str(result["clarifications"])
    assert result["camera_scope"]["included_camera_ids"] == ["3"]


def test_typo_requires_confirmation():
    result = parse("Find someone wearing a wite shirt")
    assert result["status"] == "clarification"
    assert "white" in str(result["clarifications"])
    assert parse("Find someone wearing a white shirt")["status"] == "ready"
    more = "only Camera 2"
    assert merge_followup(result, parse(more), more)["status"] == "clarification"
    assert merge_followup(result, parse("white"), "white")["status"] == "ready"


def test_sequence_across_turns():
    previous = parse("red shirt on camera 1")
    for text in ("then camera 2", "camera 2 within 10 seconds"):
        turn = parse(text, appearance_turn=1)
        assert merge_followup(previous, turn, text)["status"] == "unsupported"
    assert parse("Only Camera 2", appearance_turn=1)["status"] != "unsupported"


def test_vehicle_exclusion_is_not_a_search():
    result = parse("Show me cars parked outside cam_1")
    assert result["status"] == "unsupported"
    assert not result["camera_scope"]["excluded_camera_ids"]
    assert not result["camera_scope"]["included_camera_ids"]


def test_single_time_requires_review():
    prompt = "Anyone wearing beige jacket on 30 Dec 2026 at 12:00:03 AM"
    result = parse(prompt, None)
    assert result["status"] == "clarification"
    assert not result["time_range"]
    assert result["suggested_window"] == {
        "starts_at": START - timedelta(seconds=27),
        "ends_at": START + timedelta(seconds=33),
    }
    assert parse(prompt, overrides=["time"])["status"] == "ready"
    timed = parse("Person running near Camera 4 from 00:00:02 to 00:00:05", None)
    assert "date" in str(timed["clarifications"]).lower()
    assert timed["status"] != "ready"


@pytest.mark.parametrize(
    "prompt",
    [
        "Where will the person in grey hoodie go next?",
        "Someone seen on cam_0 then cam_1 within 10 seconds",
        "Show me cars parked outside cam_1",
        "Find the same person in another camera",
        "Find someone wearing a wite shirt",
    ],
)
def test_blocked_plans_do_not_start_work(monkeypatch, prompt):
    site, db, http = uuid4(), MagicMock(), MagicMock()
    cameras = [dict(c, id=str(uuid4())) for c in CAMERAS]
    monkeypatch.setattr(
        plans, "_site_context", lambda *_: ("Asia/Kolkata", [], cameras, None)
    )
    monkeypatch.setattr(plans, "photo_revision", lambda *_: None)
    review = MagicMock(side_effect=AssertionError("unexpected processing plan"))
    monkeypatch.setattr(plans, "_review", review)
    body = plans.InitialRequest(
        prompt=prompt, coverage_window={"start": WINDOW[0], "end": WINDOW[1]}
    )
    result = plans.plan_prompt(site, body, db, http)
    assert result["processing"] is None
    db.execute.assert_not_called()
    with pytest.raises(plans.HTTPException) as exc:
        plans.require_reviewed(result["interpretation"])
    assert exc.value.status_code == 409
    prior = jsonable_encoder(
        interpret("red shirt", "Asia/Kolkata", [], cameras, [], NOW, window=WINDOW)
    )
    db.execute.return_value.mappings.return_value.one_or_none.return_value = {
        "interpretation": prior,
        "prompt_turns": [],
        "original_prompt": "red shirt",
    }
    follow = plans.refine_prompt(
        site, uuid4(), plans.FollowUpRequest(prompt=prompt), db, http
    )
    assert follow["processing"] is None
    assert follow["status"] in {"unsupported", "clarification"}
    assert prior["camera_scope"]["excluded_camera_ids"] == []
    assert len(prior["camera_scope"]["included_camera_ids"]) == len(cameras)
    review.assert_not_called()
