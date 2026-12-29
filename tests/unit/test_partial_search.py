"""R11f search restrictions and review boundaries."""

from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.api import search_plans
from app.search.prompts import interpret
from fastapi import HTTPException


def parse(prompt, photo=False):
    return interpret(
        prompt,
        "UTC",
        [],
        [
            {"id": "a", "name": "Camera 1", "location_id": None},
            {"id": "b", "name": "Camera 2", "location_id": None},
        ],
        [],
        has_photo=photo,
    )


@pytest.mark.parametrize("photo", [False, True])
@pytest.mark.parametrize(
    "text,phrase,omitted",
    [
        (
            "Man in white t-shirt and blue jeans carrying a bag",
            "a white t-shirt and blue jeans",
            "carrying a bag",
        ),
        (
            "person in bright yellow jacket carrying black backpack",
            "a bright yellow jacket",
            "carrying black backpack",
        ),
        ("White shirt with a red backpack", "a white shirt", "a red backpack"),
        ("Blue jacket and red backpack", "a blue jacket", "red backpack"),
        ("Yellow hoodie with a black backpack", "a yellow hoodie", "a black backpack"),
        ("red jacket walking to the left", "a red jacket", "walking to the left"),
    ],
)
def test_supported_review(text, phrase, omitted, photo):
    result = parse(text + " on Camera 2 yesterday", photo)
    assert result["appearance_phrase"] == phrase
    assert result["omitted"] == [omitted]
    assert result["camera_scope"]["included_camera_ids"] == ["b"]
    assert not result["limitations"] and not result["clarifications"]
    with pytest.raises(HTTPException):
        search_plans.require_reviewed(result)
    search_plans.require_reviewed(dict(result, reduction_approved=True))


@pytest.mark.parametrize(
    "text",
    [
        "Person in red jacket not blue jeans",
        "Not wearing a red jacket",
        "Everyone except people in black",
        "Red top and no hat",
        "Black jacket without a bag",
        "top 5 people in a red jacket without blue jeans",
        "Person loitering for 5 minutes",
        "Person carrying a cardboard box",
        "Someone entering Camera 1",
        "Person leaving the building",
        "White delivery van",
        "Who is the person in red? Tell me their name",
        "Find John Smith",
        "Predict where the person in blue will be in 10 minutes",
        "Were they carrying a gun or knife?",
        "Red jacket walking near a truck",
    ],
)
@pytest.mark.parametrize("photo", [False, True])
def test_unsupported_even_with_photo(text, photo):
    result = parse(text + " yesterday", photo)
    assert result["status"] == "unsupported"
    assert result["limitations"]
    with pytest.raises(HTTPException):
        search_plans.require_reviewed(result)


def test_missing_scope_before_reduction():
    result = parse("yellow hoodie with black backpack", True)
    assert result["status"] == "clarification"
    assert result["omitted"] == ["black backpack"]
    assert len(result["clarifications"]) == 1


def test_invalid_confirmation_never_builds_review(monkeypatch):
    db = MagicMock()
    monkeypatch.setattr(search_plans, "require_site", lambda *_: None)
    row = db.execute.return_value.mappings.return_value.one_or_none
    site, plan, token = uuid4(), uuid4(), uuid4()
    data = {
        "status": "needs_approval",
        "omitted": ["bag"],
        "appearance_phrase": "a red shirt",
    }
    digest = search_plans._fingerprint([site, plan, token, data, "red shirt", []])
    decision = search_plans.Decision(token=token, omitted=["bag"])
    for change in (
        {"appearance_phrase": "blue jeans"},
        {"omitted": ["walking"]},
        {"photo_revision": "other"},
    ):
        row.return_value = {
            "original_prompt": "red shirt",
            "prompt_turns": [],
            "interpretation": {**data, **change, "decision_digest": digest},
        }
        with pytest.raises(HTTPException) as exc:
            search_plans.approve_supported(site, plan, decision, db, MagicMock())
        assert exc.value.status_code == 409
    db.commit.assert_not_called()
