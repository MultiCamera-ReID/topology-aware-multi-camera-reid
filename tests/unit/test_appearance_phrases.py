"""R11e query binding from review to the text worker."""

import pytest
from app.api.archive_search import query_description
from app.search.prompts import interpret
from app.search.refinement import merge_followup


def parse(text, turn=0):
    return interpret(
        text,
        "UTC",
        [],
        [{"id": "a", "name": "Camera 1", "location_id": None}],
        [],
        appearance_turn=turn,
    )


@pytest.mark.parametrize(
    "prompt,expected",
    [
        ("red jacket and blue jeans", "a red jacket and blue jeans"),
        ("blue jacet and red jeens", "a blue jacket and red jeans"),
        (
            "navy hoodie and light grey trousers",
            "a navy hoodie and light grey trousers",
        ),
        ("blue hat", "a blue hat"),
        ("navy blue jacket", "a navy blue jacket"),
        ("black and white striped shirt", "a black and white striped shirt"),
        ("dark coloured trousers", "dark coloured trousers"),
        ("crimson coat and dark denim", "a crimson coat and dark jeans"),
        ("kurta or long tunic in white", "a white kurta or a white long tunic"),
        (
            "bright orange safety vest and neon green hardhat",
            "a bright orange safety vest and a neon green hardhat",
        ),
        ("white tshrt and khaki trousers", "a white t-shirt and khaki trousers"),
        (
            "blue denim jacket and black trousers",
            "a blue denim jacket and black trousers",
        ),
        ("top 5 people in a red jacket", "a red jacket"),
    ],
)
def test_review_and_worker_agree(prompt, expected):
    result = parse(prompt + " yesterday")
    assert result["status"] == "ready", result["clarifications"]
    assert result["appearance_phrase"] == expected
    assert query_description(result) == "a person wearing " + expected


def test_legacy():
    assert (
        query_description({"attributes": {"colors": ["red"], "clothing": ["shirt"]}})
        == "a person wearing red shirt"
    )


def test_spans_and_unknowns():
    prompt = "person wearing  xyzzy and blue jacet"
    result = parse(prompt)["appearance"]
    assert result["unknown"][0]["word"] == "xyzzy"
    token = result["items"][-1][-1]
    assert prompt[token["start"] : token["end"]] == "jacet"
    assert token["word"] == "jacket"


@pytest.mark.parametrize(
    "prompt", ["red shirt or blue shirt", "red or blue jacket", "red and blue jeans"]
)
def test_alternatives(prompt):
    result = parse(prompt + " yesterday")
    assert result["status"] == "clarification"
    if " or " in prompt:
        assert result["appearance"]["alternatives"] == [[0, 1]]


@pytest.mark.parametrize(
    "follow,expected",
    [
        ("change the jacket to green", "a green jacket and blue jeans"),
        ("make the jeans black", "a red jacket and black jeans"),
        ("not red but green", "a green jacket and blue jeans"),
        ("show earliest 5", "a red jacket and blue jeans"),
        ("green jacket instead", "a green jacket and blue jeans"),
        ("change to green", None),
    ],
)
def test_pair_correction(follow, expected):
    initial = parse("red jacket and blue jeans yesterday")
    result = merge_followup(initial, parse(follow, 1), follow)
    if expected:
        assert result["status"] == "ready", result["clarifications"]
        assert query_description(result) == "a person wearing " + expected
    else:
        assert result["status"] == "clarification"


def test_recolour_preserves_material_and_provenance():
    initial = parse("a blue denim jacket and black trousers yesterday")
    follow = "change the jacket to red"
    revised = merge_followup(initial, parse(follow, 1), follow)
    assert revised["appearance_phrase"] == "a red denim jacket and black trousers"
    assert [t["turn"] for t in revised["appearance"]["items"][0]] == [1, 0, 0]


def test_unresolved_choice_survives_scope_changes():
    initial = parse("red shirt or blue shirt yesterday")
    follow = "show earliest 5"
    revised = merge_followup(initial, parse(follow, 1), follow)
    assert revised["status"] == "clarification"
    assert revised["appearance"]["alternatives"] == [[0, 1]]


def test_unknown_noun_is_disclosed():
    result = parse("blue frobnicator yesterday")
    assert result["appearance"]["unknown"][0]["word"] == "frobnicator"
    assert any("frobnicator" in warning for warning in result["warnings"])
