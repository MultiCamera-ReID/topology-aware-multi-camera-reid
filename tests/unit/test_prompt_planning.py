"""Deterministic first-pass prompt parsing for V2."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.search.prompts import interpret
from app.search.refinement import merge_followup


def _context():
    lobby, hall, office = [str(uuid4()) for _ in range(3)]
    entrance, wing = [str(uuid4()) for _ in range(2)]
    locations = [
        {"id": entrance, "name": "East Entrance", "parent_id": None},
        {"id": wing, "name": "East Wing", "parent_id": None},
    ]
    cameras = [
        {"id": lobby, "name": "Camera 1", "location_id": entrance},
        {"id": hall, "name": "Camera 2", "location_id": wing},
        {"id": office, "name": "Camera 3", "location_id": None},
    ]
    edges = [
        {
            "source_camera_id": lobby,
            "target_camera_id": hall,
            "relationship": "transition",
            "uncertainty": "high",
            "effective_from": None,
            "effective_to": None,
        }
    ]
    return lobby, hall, office, locations, cameras, edges


def test_person_attributes_local_yesterday_and_topology_neighbor():
    lobby, hall, office, locations, cameras, edges = _context()
    result = interpret(
        "Find a person in a red jacket near East Entrance yesterday",
        "America/New_York",
        locations,
        cameras,
        edges,
        datetime(2026, 12, 26, 15, tzinfo=UTC),
    )
    assert result["status"] == "ready"
    assert result["attributes"] == {"colors": ["red"], "clothing": ["jacket"]}
    assert result["camera_scope"]["included_camera_ids"] == sorted([lobby, hall])
    assert result["camera_scope"]["excluded_camera_ids"] == []
    assert result["topology_aware"] is True
    assert any("high-uncertainty" in warning for warning in result["warnings"])
    assert result["time_range"]["starts_at"].isoformat() == "2026-12-25T05:00:00+00:00"
    assert result["time_range"]["ends_at"].isoformat() == "2026-12-26T05:00:00+00:00"
    assert office not in result["camera_scope"]["included_camera_ids"]


def test_ambiguous_clock_and_unknown_location_require_clarification():
    _, _, _, locations, cameras, edges = _context()
    ambiguous = interpret(
        "person near East Entrance yesterday between 9 and 11",
        "UTC",
        locations,
        cameras,
        edges,
        datetime(2026, 12, 26, tzinfo=UTC),
    )
    assert ambiguous["status"] == "clarification"
    assert any("AM or PM" in item for item in ambiguous["clarifications"])
    unknown = interpret(
        "person at West Gate yesterday",
        "UTC",
        locations,
        cameras,
        edges,
        datetime(2026, 12, 26, tzinfo=UTC),
    )
    assert unknown["status"] == "clarification"
    assert any("could not match" in item for item in unknown["clarifications"])
    unknown_postposition = interpret(
        "person East Gate near yesterday",
        "UTC",
        locations,
        cameras,
        edges,
        datetime(2026, 12, 26, tzinfo=UTC),
    )
    assert unknown_postposition["status"] == "clarification"
    assert any(
        "could not match" in item for item in unknown_postposition["clarifications"]
    )
    shared_meridiem = interpret(
        "person yesterday between 9 and 11 PM",
        "UTC",
        locations,
        cameras,
        edges,
        datetime(2026, 12, 26, tzinfo=UTC),
    )
    assert shared_meridiem["status"] == "ready"
    assert shared_meridiem["time_range"]["starts_at"].hour == 21


def test_exclusion_unknown_capability_and_quantity_sort():
    lobby, hall, office, locations, cameras, edges = _context()
    result = interpret(
        "show earliest 10 people yesterday excluding East Entrance",
        "UTC",
        locations,
        cameras,
        edges,
        datetime(2026, 12, 26, tzinfo=UTC),
    )
    assert result["status"] == "ready"
    assert result["limit"] == 10
    assert result["sort"] == "earliest"
    assert result["camera_scope"]["included_camera_ids"] == sorted([hall, office])
    assert result["camera_scope"]["excluded_camera_ids"] == [lobby]
    unsupported = interpret(
        "Find a person carrying a backpack yesterday",
        "UTC",
        locations,
        cameras,
        edges,
        datetime(2026, 12, 26, tzinfo=UTC),
    )
    assert unsupported["status"] == "unsupported"
    assert unsupported["limitations"]


def test_coverage_prompt_is_structured_without_person_assumption():
    _, _, _, locations, cameras, edges = _context()
    result = interpret(
        "Which cameras were offline yesterday?",
        "UTC",
        locations,
        cameras,
        edges,
        datetime(2026, 12, 26, tzinfo=UTC),
    )
    assert result["status"] == "ready"
    assert result["intent"] == "coverage_query"
    assert not result["clarifications"]


def test_missing_time_and_overlong_window_are_safe_clarifications():
    _, _, _, locations, cameras, edges = _context()
    missing = interpret(
        "Find a person near East Entrance", "UTC", locations, cameras, edges
    )
    assert missing["status"] == "clarification"
    assert any("date or time" in item for item in missing["clarifications"])
    long = interpret(
        "Find a person in the past 6 weeks",
        "UTC",
        locations,
        cameras,
        edges,
        datetime(2026, 12, 26, tzinfo=UTC),
    )
    assert long["status"] == "clarification"
    assert any("31 days" in item for item in long["clarifications"])
    appearance = interpret(
        "Find a person in a red jacket yesterday",
        "UTC",
        locations,
        cameras,
        edges,
        datetime(2026, 12, 26, tzinfo=UTC),
    )
    assert appearance["status"] == "ready"


def test_m9_capability_examples_keep_claims_inside_validated_scope():
    _, _, _, locations, cameras, edges = _context()
    now = datetime(2026, 12, 26, tzinfo=UTC)
    examples = {
        "How many person tracklets were observed yesterday?": (
            "ready",
            "tracklet_statistics",
        ),
        "Which camera had the most person tracklets yesterday?": (
            "ready",
            "tracklet_statistics",
        ),
        "Find a person carrying a bag yesterday": ("unsupported", "object_search"),
        "Find someone running yesterday": ("unsupported", "activity_search"),
        "Find an abandoned package yesterday": ("unsupported", "event_search"),
    }
    for prompt, (status, intent) in examples.items():
        result = interpret(prompt, "UTC", locations, cameras, edges, now)
        assert result["status"] == status
        assert result["intent"] == intent
        if intent == "tracklet_statistics":
            expected_stat = (
                "observed_person_tracklet_leader"
                if "most" in prompt.lower()
                else "observed_person_tracklets_by_camera"
            )
            assert result["statistic"] == expected_stat
        if status == "unsupported":
            assert result["limitations"]
            assert result["time_range"] is not None

    ambiguous_people = interpret(
        "How many people were there yesterday?",
        "UTC",
        locations,
        cameras,
        edges,
        now,
    )
    assert ambiguous_people["status"] == "unsupported"
    assert ambiguous_people["intent"] == "unique_person_count"
    assert any(
        "Unique person counts" in item for item in ambiguous_people["limitations"]
    )


def test_m10_followup_inherits_scope_and_changes_order_and_quantity():
    lobby, hall, _, locations, cameras, edges = _context()
    now = datetime(2026, 12, 26, tzinfo=UTC)
    previous = interpret(
        "Find a person in a red jacket near East Entrance in the past 24 hours",
        "UTC",
        locations,
        cameras,
        edges,
        now,
    )
    updated = interpret("show earliest 5", "UTC", locations, cameras, edges, now)
    result = merge_followup(previous, updated, "show earliest 5")
    assert result["status"] == "ready"
    assert result["camera_scope"]["included_camera_ids"] == sorted([lobby, hall])
    assert result["time_range"]["source"] == "inherited_from_previous_plan"
    assert result["sort"] == "earliest"
    assert result["limit"] == 5
    assert result["attributes"] == {"colors": ["red"], "clothing": ["jacket"]}

    more = interpret("show 5 more", "UTC", locations, cameras, edges, now)
    expanded_results = merge_followup(previous, more, "show 5 more")
    assert expanded_results["limit"] == 25

    changed = interpret(
        "change to a blue shirt instead", "UTC", locations, cameras, edges, now
    )
    replaced_attributes = merge_followup(
        previous, changed, "change to a blue shirt instead"
    )
    assert replaced_attributes["attributes"] == {
        "colors": ["blue"],
        "clothing": ["shirt"],
    }
    negated = interpret("not red but blue", "UTC", locations, cameras, edges, now)
    negated_attributes = merge_followup(previous, negated, "not red but blue")
    assert negated_attributes["attributes"] == {
        "colors": ["blue"],
        "clothing": ["jacket"],
    }

    added = interpret("also include East Wing", "UTC", locations, cameras, edges, now)
    expanded = merge_followup(previous, added, "also include East Wing")
    assert expanded["status"] == "ready"
    assert expanded["camera_scope"]["included_camera_ids"] == sorted([lobby, hall])


def test_m10_time_replacement_and_vague_time_shift_are_explicit():
    lobby, hall, _, locations, cameras, edges = _context()
    now = datetime(2026, 12, 26, tzinfo=UTC)
    previous = interpret(
        "Find a person near East Entrance in the past 24 hours",
        "UTC",
        locations,
        cameras,
        edges,
        now,
    )
    replacement = interpret(
        "Find a person in the past 3 hours", "UTC", locations, cameras, edges, now
    )
    revised = merge_followup(previous, replacement, "Find a person in the past 3 hours")
    assert revised["status"] == "ready"
    assert revised["time_range"]["source"] == "prompt"
    assert revised["time_range"]["ends_at"] - revised["time_range"][
        "starts_at"
    ] == timedelta(hours=3)
    assert revised["camera_scope"]["included_camera_ids"] == sorted([lobby, hall])

    vague = interpret("move it earlier", "UTC", locations, cameras, edges, now)
    clarified = merge_followup(previous, vague, "move it earlier")
    assert clarified["status"] == "clarification"
    assert clarified["time_range"]["starts_at"] == previous["time_range"]["starts_at"]
    assert any(
        "Give the new start and end time" in item
        for item in clarified["clarifications"]
    )


def test_m10_followup_replaces_and_excludes_registered_locations():
    lobby, hall, _, locations, cameras, edges = _context()
    now = datetime(2026, 12, 26, tzinfo=UTC)
    previous = interpret(
        "Find a person near East Entrance in the past 24 hours",
        "UTC",
        locations,
        cameras,
        edges,
        now,
    )
    replacement = interpret("in East Wing", "UTC", locations, cameras, edges, now)
    replaced = merge_followup(previous, replacement, "in East Wing")
    assert replaced["status"] == "ready"
    assert replaced["camera_scope"]["included_camera_ids"] == [hall]

    exclusion = interpret(
        "exclude East Entrance", "UTC", locations, cameras, edges, now
    )
    excluded = merge_followup(previous, exclusion, "exclude East Entrance")
    assert excluded["status"] == "ready"
    assert excluded["camera_scope"]["included_camera_ids"] == [hall]
    assert excluded["camera_scope"]["excluded_camera_ids"] == [lobby]


def test_inline_window_and_area_resolve_missing_time_and_expand_neighbors():
    lobby, hall, _, places, cameras, edges = _context()
    prompt = "A person wearing a jacket"
    context = ("Asia/Kolkata", places, cameras, edges)
    assert interpret(prompt, *context)["status"] == "clarification"
    window = (
        datetime(2026, 1, 1, 18, 20, tzinfo=UTC),
        datetime(2026, 1, 1, 19, 20, tzinfo=UTC),
    )
    area = {"mode": "nearby", "ids": [places[0]["id"]]}
    result = interpret(prompt, *context, window=window, area=area)
    assert result["status"] == "ready"
    assert result["camera_scope"]["included_camera_ids"] == sorted([lobby, hall])
    other = interpret(
        "A person at East Wing yesterday",
        *context,
        window=window,
        area=area,
        now=datetime(2026, 1, 4, tzinfo=UTC),
    )
    assert set(other["conflicts"]) == {"location", "time"}
    assert other["status"] == "clarification"
    exact = interpret(
        "A person at East Wing and East Entrance",
        *context,
        window=window,
        area={**area, "mode": "exact"},
    )
    assert exact["status"] == "ready"
    assert exact["camera_scope"]["included_camera_ids"] == [lobby]


def test_camera_aliases_and_empty_place():
    _, _, _, locations, _, _ = _context()
    cameras = [{"name": f"Camera {n}", "id": str(n)} for n in (10, 1, 0, 7)]

    def plan(scope):
        return interpret(
            f"red jacket yesterday {scope}",
            "UTC",
            locations,
            cameras,
            [],
            datetime(2026, 12, 26, tzinfo=UTC),
        )

    for scope, ids in [
        ("at cam_0", ["0"]),
        ("Camera 1", ["1"]),
        ("cameras 0, 1 and 7 except cam 1", ["0", "7"]),
        ("excluding Camera 7", ["0", "1", "10"]),
    ]:
        result = plan(scope)
        assert result["status"] == "ready", result["clarifications"]
        assert result["camera_scope"]["included_camera_ids"] == ids
    for scope in ("Camera 99", "at East Entrance", "Camera 1 except Camera 1"):
        result = plan(scope)
        assert result["status"] == "clarification"
        assert result["camera_scope"]["included_camera_ids"] == []


def test_place_precedence_exclusions_and_followup_camera_changes():
    lobby, hall, office, locations, cameras, edges = _context()
    places = locations + [{"id": "other", "name": "Outside East Entrance"}]
    cameras[-1]["location_id"] = "other"

    def parse(text):
        return interpret(text, "UTC", places, cameras, edges)

    for phrase, ids in [
        ("outside East Entrance", [office]),
        ("outside East Wing", sorted([lobby, office])),
        ("near Camera 1 except Camera 2", [lobby]),
        ("on Camera 2 and Camera 3", sorted([hall, office])),
        ("not Camera 3", sorted([lobby, hall])),
        ("in a navy jumper from noon to 13:00", sorted([lobby, hall, office])),
    ]:
        result = parse("person yesterday " + phrase)
        assert result["status"] == "ready", result["clarifications"]
        assert result["camera_scope"]["included_camera_ids"] == ids
    prior = parse("person yesterday on cameras 1 and 2")
    for text, ids in [
        ("only cam_2", [hall]),
        ("please exclude Camera 2", [lobby]),
        ("all cameras", sorted([lobby, hall, office])),
    ]:
        assert (
            merge_followup(prior, parse(text), text)["camera_scope"][
                "included_camera_ids"
            ]
            == ids
        )
    for text in ("near West Annex", "from Camera 1 to Camera 2"):
        assert parse("person yesterday " + text)["status"] == "clarification"
    cameras.append({"id": "copy", "name": "cam_2"})
    assert parse("person yesterday on camera 2")["status"] == "clarification"


def test_review_rejects_stale_map_and_other_site_camera(monkeypatch):
    from unittest.mock import MagicMock
    import pytest
    from fastapi import HTTPException
    from app.api import search_plans

    site, plan, camera = uuid4(), uuid4(), uuid4()
    db = MagicMock()
    db.execute.return_value.mappings.return_value.one_or_none.return_value = {
        "interpretation": {"map_search_version": 1, "topology_revision": 3}
    }
    monkeypatch.setattr(search_plans, "photo_revision", lambda *args: None)
    monkeypatch.setattr(
        search_plans,
        "_site_context",
        lambda *_: ("UTC", [], [{"id": camera}], {"version": 2, "revision": 4}),
    )
    for chosen, status in [(camera, 409), (uuid4(), 422)]:
        edit = search_plans.ScopeEdit(
            camera_ids=[chosen],
            starts_at=datetime(2026, 12, 25, tzinfo=UTC),
            ends_at=datetime(2026, 12, 26, tzinfo=UTC),
        )
        with pytest.raises(HTTPException) as error:
            search_plans.revise_scope(site, plan, edit, db, MagicMock())
        assert error.value.status_code == status
    db.commit.assert_not_called()


def test_precise_local_dates_and_conflicts():
    *_, places, cameras, edges = _context()
    now = datetime(2026, 12, 26, 14, tzinfo=UTC)

    def parse(text, **kw):
        return interpret(
            "person " + text, "Asia/Kolkata", places, cameras, edges, now, **kw
        )

    start = datetime(2026, 12, 25, 7, 25, tzinfo=UTC)
    window = start, start + timedelta(seconds=10)
    for day in (
        "yesterday",
        "25 December 2026",
        "December 25, 2026",
        "25/12/2026",
        "2026-12-25",
    ):
        result = parse(day + " 12:55:00 to 12:55:10")
        assert result["status"] == "ready", result
        assert result["time_range"]["starts_at"] == start
        assert result["time_range"]["ends_at"] == window[1]
    for phrase in (
        "24 December 2026",
        "December 24, 2026",
        "24/12/2026",
        "2026-12-24",
        "today",
        "between 12:40 and 12:45",
    ):
        result = parse(phrase, window=window)
        assert result["conflicts"] == ["time"], result
        assert result["prompt_window"]
        assert parse(phrase, window=window, overrides=["time"])["status"] == "ready"
    assert parse("25 December 2026", window=window)["status"] == "ready"
    assert parse("before 12:55:06", inherited=window)["time_range"][
        "ends_at"
    ] == start + timedelta(seconds=6)
    assert parse("after 12:55:03", inherited=window)["time_range"][
        "starts_at"
    ] == start + timedelta(seconds=3)
    for invalid in (
        "12:55:70 to 12:56:10",
        "12:55:1",
        "after 12:55",
        "at midnight",
        "12:55 to 12:45",
        "around twelve",
    ):
        result = parse("yesterday " + invalid)
        assert result["status"] == "clarification" and result["time_range"] is None, (
            result
        )
    assert parse("03/04/2026")["status"] == "clarification"
    assert (
        parse("yesterday from 9 to 11", meridiem="am")["time_range"]["starts_at"].hour
        == 3
    )
    assert (
        parse("yesterday from 9 to 11", meridiem="pm")["time_range"]["starts_at"].hour
        == 15
    )


def test_clock_dst_and_rollover():
    from app.search.prompts import _time_window

    now = datetime(2026, 12, 26, tzinfo=UTC)
    for day, clocks in [
        ("2026-03-08", "02:15 to 03:15"),
        ("2026-11-01", "01:10 to 01:20"),
    ]:
        assert _time_window(day + " " + clocks, "America/New_York", now)[0] is None
    times, errors = _time_window("2026-12-24 23:50 to 00:15 next day", "UTC", now)
    assert not errors and times[1] - times[0] == timedelta(minutes=25)
