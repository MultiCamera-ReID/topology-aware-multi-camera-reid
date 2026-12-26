"""Deterministic first-pass prompt parsing for V2."""

from datetime import UTC, datetime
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


def test_m10_supported_languages_normalize_to_same_structured_plan():
    _, _, _, locations, cameras, edges = _context()
    now = datetime(2026, 12, 26, tzinfo=UTC)
    prompts = [
        "Find a person in a red jacket near East Entrance in the past 24 hours",
        "കഴിഞ്ഞ 24 മണിക്കൂറിൽ East Entrance സമീപം ചുവന്ന ജാക്കറ്റ് ധരിച്ച വ്യക്തിയെ കണ്ടെത്തുക",
        "पिछले 24 घंटे East Entrance के पास लाल जैकेट पहने व्यक्ति खोजें",
        "kazhinja 24 hours East Entrance aduthu chuvanna jacket itta "
        "personine kandupidikkuka",
    ]
    results = [
        interpret(prompt, "UTC", locations, cameras, edges, now) for prompt in prompts
    ]
    assert [result["language"] for result in results] == [
        "english",
        "malayalam",
        "hindi",
        "manglish",
    ]
    fields = (
        "status",
        "intent",
        "attributes",
        "location",
        "camera_scope",
        "time_range",
    )
    baseline = {field: results[0][field] for field in fields}
    for result in results[1:]:
        assert {field: result[field] for field in fields} == baseline


def test_m10_ambiguous_hindi_relative_day_is_not_guessed():
    _, _, _, locations, cameras, edges = _context()
    result = interpret(
        "व्यक्ति कल खोजें",
        "UTC",
        locations,
        cameras,
        edges,
        datetime(2026, 12, 26, tzinfo=UTC),
    )
    assert result["language"] == "hindi"
    assert result["status"] == "clarification"
    assert any(
        "can mean yesterday or tomorrow" in item for item in result["clarifications"]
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

    added = interpret("also include East Wing", "UTC", locations, cameras, edges, now)
    expanded = merge_followup(previous, added, "also include East Wing")
    assert expanded["status"] == "ready"
    assert expanded["camera_scope"]["included_camera_ids"] == sorted([lobby, hall])


def test_m10_unavailable_capabilities_keep_the_same_intent_multilingually():
    _, _, _, locations, cameras, edges = _context()
    now = datetime(2026, 12, 26, tzinfo=UTC)
    object_prompts = [
        "Find a person carrying a backpack in the past 24 hours",
        "पिछले 24 घंटे व्यक्ति बैग",
        "കഴിഞ്ഞ 24 മണിക്കൂറിൽ വ്യക്തിയെ ബാഗ്",
        "kazhinja 24 hours personine backpack",
    ]
    activity_prompts = [
        "Find someone running in the past 24 hours",
        "पिछले 24 घंटे व्यक्ति दौड़ते",
        "കഴിഞ്ഞ 24 മണിക്കൂറിൽ വ്യക്തി ഓടുന്ന",
        "kazhinja 24 hours vyakthi odunna",
    ]
    for prompts, intent in (
        (object_prompts, "object_search"),
        (activity_prompts, "activity_search"),
    ):
        results = [
            interpret(prompt, "UTC", locations, cameras, edges, now)
            for prompt in prompts
        ]
        assert {result["intent"] for result in results} == {intent}
        assert {result["status"] for result in results} == {"unsupported"}
        assert all(result["limitations"] for result in results)


def test_m10_malayalam_followup_addition_expands_the_camera_scope():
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
    updated = interpret(
        "കൂടി ഉൾപ്പെടുത്തുക East Wing", "UTC", locations, cameras, edges, now
    )
    result = merge_followup(previous, updated, "കൂടി ഉൾപ്പെടുത്തുക East Wing")
    assert result["language"] == "malayalam"
    assert result["status"] == "ready"
    assert result["camera_scope"]["included_camera_ids"] == sorted([lobby, hall])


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
