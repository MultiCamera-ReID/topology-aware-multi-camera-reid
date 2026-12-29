"""R11f search restrictions and review boundaries."""

from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.api import search_plans
from app.search.prompts import interpret
from app.search.refinement import followup_mode
from fastapi import HTTPException


@pytest.mark.parametrize(
    "word",
    "watch watches wristwatch wristwatches gloves glove necklace necklaces bracelet "
    "bracelets glasses eyeglasses sunglasses earring earrings belt belts".split(),
)
def test_accessory_requires_consent(word):
    result = parse(f"Blue jacket with {word} on Camera 2 yesterday")
    assert result["appearance_phrase"] == "a blue jacket"
    assert result["omitted"] == [f"with {word}"]
    with pytest.raises(HTTPException):
        search_plans.require_reviewed(result)


def test_watch_camera_is_not_an_accessory():
    assert not parse("Watch Camera 2 yesterday")["omitted"]


@pytest.mark.parametrize(
    "prompt",
    [
        "Do not remove the photo",
        "Don't remove the image",
        "Don’t drop this picture",
        "Do not switch to text only",
        "Keep the photo",
        "Keep this photo and change the description",
        "Use the same image but only Camera 7",
        "Without changing the photo, search Camera 3",
    ],
)
def test_keep_photo(prompt):
    assert followup_mode(prompt) is None


@pytest.mark.parametrize("prompt", ["Remove the photo", "Remove this image", "Search by text only"])
def test_text_only_requires_a_description(prompt):
    mode = followup_mode(prompt)
    assert mode == "text"
    with pytest.raises(HTTPException, match="Describe the person"):
        search_plans._apply_mode({}, mode, None)


def test_image_only_clears_text_but_keeps_scope():
    result = parse("Blue jacket on Camera 2 yesterday", photo=True)
    mode = followup_mode("Remove the description and use the photo only")
    assert mode == "image"
    search_plans._apply_mode(result, mode, 1)
    search_plans.describe_input(result, 1)
    assert result["input_mode"] == "image"
    assert not result.get("appearance_phrase") and not any(result["attributes"].values())
    assert result["camera_scope"]["included_camera_ids"] == ["b"]
    assert result["time_range"]
    with pytest.raises(HTTPException, match="Choose a photo"):
        search_plans._apply_mode(result, mode, None)


def test_conflicting_followup_needs_clarification():
    with pytest.raises(HTTPException, match="keep the photo"):
        search_plans._requested_mode("Keep this photo and use text only")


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
        ("Person wearing glasses and blue hat", "a blue hat", "wearing glasses"),
        ("Black jacket without a bag", "a black jacket", "without a bag"),
        ("Guy wearing dark jacket no backpack", "a dark jacket", "no backpack"),
        ("Someone in white shirt without a backpack", "a white shirt", "without a backpack"),
        ("Two people wearing blue jackets", "a blue jacket", "Two people"),
        ("A person wearing jeans and not carrying anything", "jeans", "not carrying anything"),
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
        "Not wearing white shoes",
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


@pytest.mark.parametrize(
    "text",
    [
        "Person wearing glasses",
        "Two people walking down the stairs",
    ],
)
def test_unsupported_accessory_or_group_without_clothing_or_photo(text):
    result = parse(text + " yesterday", photo=False)
    assert result["status"] == "unsupported"
    assert result["limitations"]
    assert parse(text + " yesterday", photo=True)["omitted"]
