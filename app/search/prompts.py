"""Conservative, deterministic first-pass parser for V2 search prompts."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

COLORS = {
    "black",
    "blue",
    "brown",
    "gray",
    "grey",
    "green",
    "orange",
    "pink",
    "purple",
    "red",
    "white",
    "yellow",
}
CLOTHING = {
    "coat",
    "dress",
    "hoodie",
    "jacket",
    "jeans",
    "pants",
    "shirt",
    "shorts",
    "skirt",
    "sweater",
    "top",
    "trousers",
    "uniform",
}
NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "twenty": 20,
}
LOCATION_WORDS_TO_IGNORE = (
    COLORS
    | CLOTHING
    | {
        "person",
        "people",
        "man",
        "woman",
        "someone",
        "somebody",
        "past",
        "last",
        "first",
        "front",
        "back",
        "left",
        "right",
        "wearing",
    }
)
OBJECT_TERMS = {
    "bag",
    "backpack",
    "bicycle",
    "car",
    "package",
    "phone",
    "vehicle",
}
EVENT_TERMS = {
    "abandoned",
    "busiest",
    "left behind",
    "occupancy",
    "traffic",
}
ACTIVITY_TERMS = {"running", "walking", "fighting", "fall", "fell", "falling"}


def _local_time(day: date, clock: time, zone: ZoneInfo):
    naive = datetime.combine(day, clock)
    first = naive.replace(tzinfo=zone, fold=0)
    second = naive.replace(tzinfo=zone, fold=1)
    if first.utcoffset() != second.utcoffset():
        return None, "This local time is ambiguous at a daylight-saving change."
    if first.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != naive:
        return (
            None,
            "This local time does not exist because of a daylight-saving change.",
        )
    return first, None


def _clock(hour_text, minute_text, meridiem):
    hour = int(hour_text)
    minute = int(minute_text or 0)
    if minute > 59:
        return None, "Use minutes from 00 to 59."
    if meridiem:
        if not 1 <= hour <= 12:
            return None, "Use an hour from 1 to 12 with AM or PM."
        hour = hour % 12 + (12 if meridiem.lower() == "pm" else 0)
    elif not 0 <= hour <= 23:
        return None, "Use a 24-hour time or specify AM/PM."
    elif 1 <= hour <= 12 and not (len(hour_text) == 2 and hour_text.startswith("0")):
        return None, "Is that time AM or PM?"
    return time(hour, minute), None


def _time_window(prompt, timezone, now):
    try:
        zone = ZoneInfo(timezone)
    except (ValueError, ZoneInfoNotFoundError):
        return None, [
            "The site's time zone is invalid; ask an administrator to fix it."
        ]
    now_local = now.astimezone(zone)
    lower = prompt.lower()
    day = None
    day_match = re.search(r"\b(today|yesterday)\b", lower)
    if day_match:
        day = now_local.date()
        if day_match.group(1) == "yesterday":
            day -= timedelta(days=1)

    relative = re.search(
        r"\b(?:past|last)\s+(\d+)\s+(minutes?|hours?|days?|weeks?)\b", lower
    )
    if relative:
        amount = int(relative.group(1))
        unit = relative.group(2).rstrip("s")
        delta = {
            "minute": timedelta(minutes=amount),
            "hour": timedelta(hours=amount),
            "day": timedelta(days=amount),
            "week": timedelta(weeks=amount),
        }[unit]
        end = now.astimezone(UTC)
        return (end - delta, end), []
    if re.search(r"\blast week\b", lower):
        end = now.astimezone(UTC)
        return (end - timedelta(days=7), end), []

    if re.search(
        r"\b(?:(?:yesterday|today|this)\s+)?(morning|afternoon|evening|tonight|"
        r"after lunch|before lunch|around noon)\b",
        lower,
    ):
        return None, ["Please give exact start and end times for that period."]

    explicit_date = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})\b", lower)
    if explicit_date:
        try:
            day = date(*(int(part) for part in explicit_date.groups()))
        except ValueError:
            return None, ["That calendar date is invalid."]

    range_match = re.search(
        r"\b(?:between|from)\s+(\d{1,2})(?::(\d{2}))?\s*"
        r"(am|pm)?\s+(?:and|to)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b",
        lower,
    )
    if range_match:
        if day is None:
            return None, ["Which date should I use for that time range?"]
        h1, m1, mer1, h2, m2, mer2 = range_match.groups()
        if mer1 and not mer2:
            mer2 = mer1
        elif mer2 and not mer1:
            mer1 = mer2
        first_clock, first_error = _clock(h1, m1, mer1)
        second_clock, second_error = _clock(h2, m2, mer2)
        if first_error or second_error:
            return None, [first_error or second_error]
        start, error = _local_time(day, first_clock, zone)
        if error:
            return None, [error]
        end, error = _local_time(day, second_clock, zone)
        if error:
            return None, [error]
        if end <= start:
            end, error = _local_time(day + timedelta(days=1), second_clock, zone)
            if error:
                return None, [error]
        if start.astimezone(UTC) > now.astimezone(UTC):
            return None, ["That time range is in the future."]
        end_utc = min(end.astimezone(UTC), now.astimezone(UTC))
        if end_utc <= start.astimezone(UTC):
            return None, ["That time range has not started yet."]
        return (start.astimezone(UTC), end_utc), []

    if day is not None:
        start, error = _local_time(day, time.min, zone)
        if error:
            return None, [error]
        end, error = _local_time(day + timedelta(days=1), time.min, zone)
        if error:
            return None, [error]
        end_utc = min(end.astimezone(UTC), now.astimezone(UTC))
        if start.astimezone(UTC) >= end_utc:
            return None, ["That date is in the future."]
        return (start.astimezone(UTC), end_utc), []
    return None, ["What date or time window should I search?"]


def _edge_overlaps(edge, time_range):
    if not time_range:
        return True
    start = edge.get("effective_from")
    end = edge.get("effective_to")
    if start and datetime.fromisoformat(start.replace("Z", "+00:00")) >= time_range[1]:
        return False
    if end and datetime.fromisoformat(end.replace("Z", "+00:00")) <= time_range[0]:
        return False
    return True


def _locations(prompt, locations, cameras, topology_edges, time_range, area=None, *, map_enabled=True):
    lower = prompt.lower()
    found = []
    for location in sorted(locations, key=lambda row: len(row["name"]), reverse=True):
        name = location["name"].strip()
        if name and re.search(rf"(?<!\w){re.escape(name.lower())}(?!\w)", lower):
            found.append(location)
    unique = {row["id"]: row for row in found}
    found = list(unique.values())
    clarifications = []
    warnings = []
    if area:
        found = [row for row in locations if str(row["id"]) in area["ids"]]
    elif len(found) > 1:
        clarifications.append(
            "The prompt names more than one registered place; "
            "choose which area to search."
        )

    candidates = []
    exclusions = []
    location_results = []
    children = {}
    for row in locations:
        children.setdefault(row.get("parent_id"), []).append(row["id"])

    def descendants(root_id):
        result = {root_id}
        todo = [root_id]
        while todo:
            for child in children.get(todo.pop(), []):
                if child not in result:
                    result.add(child)
                    todo.append(child)
        return result

    for location in found:
        start = lower.find(location["name"].lower())
        prefix = lower[max(0, start - 36) : start]
        suffix = lower[
            start + len(location["name"]) : start + len(location["name"]) + 20
        ]
        excluded = bool(
            re.search(r"\b(exclude|excluding|except|without)\s+(?:the\s+)?$", prefix)
        )
        near = bool(
            re.search(r"\b(near|around|by)\s+(?:the\s+)?$", prefix)
            or re.search(r"^\s*(near|around|by)\b", suffix)
        )
        if area:
            excluded = False
            near = area["mode"] == "nearby"
        area_ids = descendants(location["id"])
        local_cameras = {
            str(camera["id"])
            for camera in cameras
            if camera.get("location_id") in area_ids
        }
        if excluded:
            exclusions.extend(local_cameras)
        else:
            candidates.extend(local_cameras)
        location_results.append(
            {
                "id": location["id"],
                "name": location["name"],
                "relation": "near" if near else "in",
                "camera_ids": sorted(local_cameras),
                "excluded": excluded,
            }
        )
        if near and local_cameras and not excluded and not map_enabled:
            warnings.append(
                "The camera map is off for search. The proposed scope uses the named location only. "
                "Select more locations or cameras to widen it."
            )
        if near and local_cameras and not excluded and map_enabled:
            neighbor_ids = set()
            for edge in topology_edges:
                left = edge.get("source_camera_id")
                right = edge.get("target_camera_id")
                if not _edge_overlaps(edge, time_range):
                    continue
                if left in local_cameras:
                    neighbor_ids.add(right)
                if right in local_cameras:
                    neighbor_ids.add(left)
            neighbor_ids.difference_update(local_cameras)
            if neighbor_ids:
                candidates.extend(neighbor_ids)
                high_uncertainty = any(
                    edge.get("uncertainty") == "high"
                    and (
                        edge.get("source_camera_id") in local_cameras
                        or edge.get("target_camera_id") in local_cameras
                    )
                    and _edge_overlaps(edge, time_range)
                    for edge in topology_edges
                )
                if high_uncertainty:
                    warnings.append(
                        "Nearby cameras include high-uncertainty topology links; "
                        "review the proposed camera scope."
                    )
            else:
                warnings.append(
                    "No configured topology neighbours were found for this location."
                )

    recognized_ids = {str(camera["id"]) for camera in cameras}
    candidates = [
        camera for camera in dict.fromkeys(candidates) if camera in recognized_ids
    ]
    exclusions = [
        camera for camera in dict.fromkeys(exclusions) if camera in recognized_ids
    ]
    if found and exclusions and not candidates:
        candidates = list(recognized_ids)
    candidates = [camera for camera in candidates if camera not in set(exclusions)]
    candidates.sort()
    exclusions.sort()
    unknown_places = re.finditer(
        r"\b(near|around|inside|outside|in|at|by)\s+"
        r"(?:the\s+|a\s+|an\s+)?([a-z]+)",
        lower,
    )
    unknown_postpositions = re.finditer(r"\b([a-z]+)\s+(near|around|by)\b", lower)
    unknown_named_place = any(
        place.group(2) not in LOCATION_WORDS_TO_IGNORE for place in unknown_places
    ) or any(
        place.group(1) not in LOCATION_WORDS_TO_IGNORE
        for place in unknown_postpositions
    )
    if not area and not found and unknown_named_place:
        clarifications.append(
            "I could not match that place to a registered location. Choose a location "
            "from this site's camera setup."
        )
    if not found:
        candidates = [str(camera["id"]) for camera in cameras]
        warnings.append("No location was specified, so all site cameras are included.")
    return location_results, candidates, exclusions, clarifications, warnings


def _attributes(prompt):
    lower = re.sub(r"\bjeens\b", "jeans", prompt.lower())

    def included(term):
        return re.search(rf"\b{term}\b", lower) and not re.search(
            rf"\b(?:not|without|exclude|excluding|except|remove)\s+"
            rf"(?:the\s+|a\s+|an\s+)?{term}\b",
            lower,
        )

    colors = [color for color in COLORS if included(color)]
    clothing = [item for item in CLOTHING if included(item)]
    return {"colors": sorted(colors), "clothing": sorted(clothing)}


def _quantity(prompt):
    lower = prompt.lower()
    match = re.search(
        r"\b(?P<order>earliest|latest|first|last|top|show|next)\s+(?P<amount>\d+|"
        + "|".join(NUMBERS)
        + r")\b",
        lower,
    )
    if not match:
        return 20, "relevance"
    value = match.group("amount")
    amount = int(value) if value.isdigit() else NUMBERS[value]
    order = {
        "earliest": "earliest",
        "first": "earliest",
        "latest": "latest",
        "last": "latest",
    }.get(match.group("order"), "relevance")
    return min(amount, 100), order


def interpret(
    prompt,
    timezone,
    locations,
    cameras,
    topology_edges,
    now=None,
    *,
    window=None,
    area=None,
    overrides=(),
    inherited=None,
    map_enabled=True,
    has_photo=False,
):
    """Parse explicit supported fields; clarify instead of guessing."""
    current = now or datetime.now(UTC)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("Parser clock must be timezone aware")
    normalized = " ".join(prompt.split())
    lower = normalized.lower()
    clarifications = []
    limitations = []
    warnings = []
    if not normalized and not has_photo:
        return {"status": "clarification", "clarifications": ["Enter a search prompt."]}

    coverage = bool(
        re.search(
            r"\b(coverage|unavailable|missing footage|offline|outage|no footage|"
            r"what footage is available)\b",
            lower,
        )
    )
    object_term = next(
        (term for term in sorted(OBJECT_TERMS) if re.search(rf"\b{term}\b", lower)),
        None,
    )
    event_term = next(
        (
            term
            for term in sorted(EVENT_TERMS)
            if re.search(rf"\b{re.escape(term)}\b", lower)
        ),
        None,
    )
    if object_term:
        limitations.append(
            f"Object search for '{object_term}' is unavailable: this installation "
            "has no validated object detector or object tracking stage."
        )
    if event_term:
        limitations.append(
            f"Event/statistics request '{event_term}' is unavailable: this "
            "installation has no validated occupancy, entry-line, or event model."
        )
    activity_term = next(
        (
            term
            for term in sorted(ACTIVITY_TERMS)
            if re.search(rf"\b{re.escape(term)}\b", lower)
        ),
        None,
    )
    if activity_term and not event_term:
        limitations.append(
            f"Activity search for '{activity_term}' is unavailable: this "
            "installation has no validated temporal activity model."
        )
    tracklet_stat = bool(
        re.search(
            r"\b(how many|number of|count|most|fewest)\b.*\b(person tracklets?|"
            r"person detections?|tracked people)\b|"
            r"\b(person tracklets?|person detections?|tracked people)\b.*"
            r"\b(how many|count|most|fewest)\b",
            lower,
        )
    )
    explicit_tracklet_count = tracklet_stat
    generic_count = bool(
        re.search(
            r"\b(how many|number of|count)\b.*\b(people|persons|visitors)\b", lower
        )
    )
    if generic_count and not explicit_tracklet_count:
        limitations.append(
            "Unique person counts are unavailable: camera-local tracks cannot be "
            "deduplicated into people without a validated cross-camera counting model."
        )
    if re.search(r"\b(suspicious|something|anything|whatever)\b", lower) and not (
        object_term or event_term
    ):
        clarifications.append(
            "Describe an observable person or feature, and provide a date/time "
            "and area."
        )

    time_range, time_clarifications = _time_window(normalized, timezone, current)
    conflicts = []
    if window:
        if time_range and window != time_range and "time" not in overrides:
            conflicts.append("time")
            clarifications.append("Which time should I use, prompt or selection?")
        time_range = window
    else:
        clarifications.extend(time_clarifications)
    if time_range and time_range[1] - time_range[0] > timedelta(days=31):
        clarifications.append(
            "One on-demand plan can cover at most 31 days; narrow the time window."
        )
    locations_found, camera_ids, excluded_ids, place_clarifications, place_warnings = (
        _locations(
            normalized, locations, cameras, topology_edges, time_range or inherited,
            map_enabled=map_enabled,
        )
    )
    if area:
        if len(locations_found) == 1 and "location" not in overrides:
            named = locations_found[0]
            if (
                named["excluded"]
                or area["ids"] != [str(named["id"])]
                or (named["relation"] == "near") != (area["mode"] == "nearby")
            ):
                conflicts.append("location")
                clarifications.append(
                    "Which location should I use, prompt or selection?"
                )
        (
            locations_found,
            camera_ids,
            excluded_ids,
            place_clarifications,
            place_warnings,
        ) = _locations(
            normalized,
            locations,
            cameras,
            topology_edges,
            time_range or inherited,
            area,
            map_enabled=map_enabled,
        )
        if area["ids"] and not camera_ids:
            place_clarifications.append("No cameras here. Choose another location.")
    clarifications.extend(place_clarifications)
    warnings.extend(place_warnings)
    quantity, sort = _quantity(normalized)
    intent = (
        "coverage_query"
        if coverage
        else "tracklet_statistics"
        if tracklet_stat
        else "event_search"
        if event_term
        else "object_search"
        if object_term
        else "activity_search"
        if activity_term
        else "unique_person_count"
        if generic_count
        else "person_search"
    )
    if intent == "person_search" and not has_photo and not re.search(
        r"\b(person|people|someone|somebody|man|woman|visitor|individual)\b", lower
    ):
        if (
            not object_term
            and not event_term
            and not activity_term
            and not generic_count
            and not any(_attributes(normalized).values())
        ):
            clarifications.append("Add a photo or describe the person.")
    if not has_photo and re.search(r"\b(image|photo|picture)\b", lower):
        clarifications.append("Choose Share image and select the person in the photo.")
    if len(camera_ids) > 32:
        warnings.append(
            f"This scope includes {len(camera_ids)} cameras; narrow it if the "
            "estimate is too large."
        )
    status = (
        "unsupported" if limitations else "clarification" if clarifications else "ready"
    )
    if time_range is None:
        status = "unsupported" if limitations else "clarification"
    return {
        "status": status,
        "intent": intent,
        "subject": (
            "person"
            if intent
            in {
                "person_search",
                "tracklet_statistics",
                "activity_search",
                "unique_person_count",
            }
            else "object"
            if intent == "object_search"
            else "event"
            if intent == "event_search"
            else None
        ),
        "attributes": _attributes(normalized) if intent == "person_search" else {},
        "conflicts": conflicts,
        "area": area,
        "location": locations_found,
        "time_range": (
            {
                "starts_at": time_range[0],
                "ends_at": time_range[1],
                "timezone": timezone,
                "source": "selection" if window else "prompt",
            }
            if time_range
            else None
        ),
        "camera_scope": {
            "included_camera_ids": camera_ids,
            "excluded_camera_ids": excluded_ids,
            "basis": (
                "location_and_topology" if map_enabled else "location"
            ) if locations_found else "all_site_cameras",
        },
        "sort": sort,
        "limit": quantity,
        "topology_aware": bool(map_enabled and locations_found),
        "statistic": (
            "observed_person_tracklet_leader"
            if tracklet_stat and re.search(r"\b(most|fewest)\b", lower)
            else "observed_person_tracklets_by_camera"
            if tracklet_stat
            else None
        ),
        "clarifications": clarifications,
        "limitations": limitations,
        "warnings": warnings,
    }
