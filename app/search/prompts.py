"""Conservative, deterministic first-pass parser for V2 search prompts."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.search.appearance import (
    DESCRIPTORS,
    QUESTION,
    ambiguous,
    parse_appearance,
    phrase,
    summarize,
)
from app.search.constraints import VEHICLE_LIMIT, constraints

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
    DESCRIPTORS
    | {"t"}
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
        "dark",
        "light",
        "navy",
        "blak",
        "midnight",
        "noon",
        "jumper",
        "jeens",
        "jacet",
        "tshrt",
        "all",
        "that",
        "this",
        "same",
        "previous",
        "prior",
        "earlier",
        "area",
        "place",
        "location",
        "spot",
        "zone",
        "camera",
        "cameras",
        "time",
        "text",
        "photo",
        "image",
        "picture",
        "appearance",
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
    if first.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != naive:
        return (
            None,
            "This local time does not exist because of a daylight-saving change.",
        )
    if first.utcoffset() != second.utcoffset():
        return None, "This local time is ambiguous at a daylight-saving change."
    return first, None


_MONTHS = "january february march april may june july august september october november december".split()
_MONTH = "|".join(name[:3] + "(?:" + name[3:] + ")?" for name in _MONTHS)
_DATE = re.compile(
    rf"\b(?:today|yesterday|tomorrow|\d{{4}}-\d{{1,2}}-\d{{1,2}}|"
    rf"\d{{1,2}}[./-]\d{{1,2}}[./-]\d{{4}}|"
    rf"\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{_MONTH})(?:,?\s+\d{{4}})?|"
    rf"(?:{_MONTH})\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?)\b"
)
_CLOCK = r"(?:noon|midnight|\d{1,2}(?::\d{2}(?::\d{2})?)?(?:\s*[ap]m)?)"
_RANGE = re.compile(
    rf"(?<![\w:])({_CLOCK})\s*(?:to|until|through|[-\u2013\u2014]|and)\s*({_CLOCK})(?![\w:])"
)
_BOUND = re.compile(rf"\b(before|after)\s+({_CLOCK})(?![\w:])")
_MISSING_TIME = "What date or time window should I search?"
_INCOMPLETE_TIME = (
    "Give a complete start and end time. Check the date and clock format."
)
CONFIRM_WHITE = "Did you mean white? Edit the description to confirm the colour."
LOCK_REFERENCE = "Choose a sighting and select Lock person to compare other cameras."
_OTHER_CAMERA = re.compile(r"\b(?:another|a different|other)\s+cameras?\b")


def _day(token, today):
    if token in {"today", "yesterday", "tomorrow"}:
        return today + timedelta(
            days={"today": 0, "yesterday": -1, "tomorrow": 1}[token]
        )
    parts = list(map(int, re.findall(r"\d+", token)))
    month = re.search(rf"\b({_MONTH})\b", token)
    if month:
        number = next(
            i for i, name in enumerate(_MONTHS, 1) if name.startswith(month[0])
        )
        return date(parts[1] if len(parts) > 1 else today.year, number, parts[0])
    if len(token.split("-")[0]) == 4:
        return date(*parts)
    first, second, year = parts
    if first <= 12 and second <= 12 and first != second:
        return None
    return date(year, first, second) if second > 12 else date(year, second, first)


def _clock(token, shared=None):
    if token in {"noon", "midnight"}:
        return time(12 if token == "noon" else 0), None
    clock = re.fullmatch(r"(\d+)(?::(\d+)(?::(\d+))?)?\s*(am|pm)?", token)
    h, m, sec, meridiem = clock.groups()
    hour = int(h)
    meridiem = meridiem or shared
    if meridiem:
        if not 1 <= hour <= 12:
            return None, "Use an hour from 1 to 12 with AM or PM."
        hour = hour % 12 + (12 if meridiem == "pm" else 0)
    elif 1 <= hour <= 12 and (len(h) == 1 or not m and not h.startswith("0")):
        return None, "Is that time AM or PM?"
    try:
        return time(hour, int(m or 0), int(sec or 0)), None
    except ValueError:
        return None, "Enter a valid time with minutes and seconds from 00 to 59."


def _suggest_window(prompt, timezone, now, meridiem):
    """Offer an editable minute around one dated instant. Never execute it."""
    lower = prompt.lower()
    dates = _DATE.findall(lower)
    if len(dates) != 1:
        return None
    text = _DATE.sub(" ", lower)
    match = re.search(rf"\b(?:at|around)\s+({_CLOCK})(?![\w:])", text)
    if not match or re.search(
        r"\d:|\b(?:am|pm|noon|midnight|before|after|until|to|at|around)\b",
        text[:match.start()] + " " + text[match.end():],
    ):
        return None
    clock, error = _clock(match[1], meridiem)
    if error:
        return None
    zone = ZoneInfo(timezone)
    day = _day(dates[0], now.astimezone(zone).date())
    if not day or day.year == 9999:
        return None
    instant, error = _local_time(day, clock, zone)
    if error or instant >= now:
        return None
    center = instant.astimezone(UTC)
    delta = timedelta(seconds=30)
    return {"starts_at": center - delta, "ends_at": min(center + delta, now)}


def _time_window(prompt, timezone, now, context=None, meridiem=None):
    try:
        zone = ZoneInfo(timezone)
    except (ValueError, ZoneInfoNotFoundError):
        return None, [
            "The site's time zone is invalid. Ask an administrator to fix it."
        ]
    now = now.astimezone(UTC)
    lower = re.sub(r"(?<=\d)t(?=\d{2}:)", " ", prompt.lower())
    dates = list(_DATE.finditer(lower))
    try:
        days = [_day(match[0], now.astimezone(zone).date()) for match in dates]
    except (ValueError, OverflowError):
        return None, ["That calendar date is invalid."]
    if any(day and day.year < 1000 for day in days):
        return None, ["Check the calendar year."]
    if None in days:
        return None, ["Which date did you mean? Use YYYY-MM-DD or spell out the month."]
    if len(days) > 2:
        return None, ["Choose one date range."]
    text = _DATE.sub(" ", lower)
    if re.search(
        r"\b(morning|afternoon|evening|tonight|lunch|around noon|half past|around twelve)\b",
        text,
    ):
        return None, [
            "Please give exact start and end times with AM or PM for that period."
        ]
    relative = re.search(
        r"\b(?:past|last)\s+(\d+)\s+(minutes?|hours?|days?|weeks?)\b|\blast week\b",
        text,
    )
    if relative:
        if days or re.search(
            r"\d:|\b(?:am|pm|before|after|past|last)\b",
            text[: relative.start()] + text[relative.end() :],
        ):
            return None, ["Choose one date and time range."]
        amount = int(relative[1] or 1)
        if not 0 < amount <= 44640:
            return None, ["Choose a positive time window of at most 31 days."]
        delta = timedelta(**{(relative[2] or "week").rstrip("s") + "s": amount})
        return (now - delta, now), []

    # Ignore camera lists and result counts when looking for a clock interval.
    match = next(
        (
            m
            for m in _RANGE.finditer(text)
            if ":" in m[0]
            or re.search(r"[a-z]m|noon|midnight", m[0])
            or re.search(r"\b(?:between|from)\s*$", text[: m.start()])
        ),
        None,
    )
    bound = _BOUND.search(text)
    consumed = match or bound
    rest = (
        text
        if not consumed
        else text[: consumed.start()] + " " + text[consumed.end() :]
    )
    if re.search(
        r"\d\s*:|\b\d+\s*(?:am|pm)\b|\b(?:noon|midnight|before|after)\b|\b(?:at|around|between|from)\s+\d|\d[./-]\d",
        rest,
    ):
        return None, [_INCOMPLETE_TIME]
    if len(days) == 2 and not match:
        return None, ["Specify a time range for these dates."]
    if (
        days
        and not consumed
        and re.search(
            r"\b(?:between|from)\s+(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b|\b\d{1,2}\s*(?:to|until)\s*\d{1,2}\b",
            text,
        )
    ):
        return None, ["Specify the start and end times with AM or PM."]
    if not days and not consumed:
        return None, [_MISSING_TIME]
    if (
        not days
        and context
        and context[0].astimezone(zone).date()
        != (context[1] - timedelta(microseconds=1)).astimezone(zone).date()
    ):
        return None, ["Which date in the selected range should I use?"]
    if not days and not context:
        return None, ["Which date should I use for that time range?"]
    day = days[0] if days else context[0].astimezone(zone).date()
    end_day = days[-1] if days else day
    if day.year == 9999 or end_day.year == 9999:
        return None, ["That date is in the future."]
    if match:
        if len(days) == 2 and end_day < day:
            return None, ["Check the order of the dates."]
        if re.search(r"\b(?:next|following) day\b", text) and len(days) < 2:
            end_day += timedelta(days=1)
        suffixes = re.findall(r"[ap]m\b", match[0])
        shared = suffixes[0] if len(suffixes) == 1 else meridiem
        first, error = _clock(match[1], shared)
        last, other_error = _clock(match[2], shared)
        if error or other_error:
            return None, [error or other_error]
    elif bound:
        if not context:
            return None, ["Choose the other time boundary for this search."]
        clock, error = _clock(bound[2], meridiem)
        if error:
            return None, [error]
        instant, error = _local_time(day, clock, zone)
        if error:
            return None, [error]
        start, end = context
        if not start <= instant.astimezone(UTC) <= end:
            return None, [
                "That time is outside the reviewed interval. Choose new bounds."
            ]
        if bound[1] == "before":
            end = min(end, instant.astimezone(UTC))
        else:
            start = max(start, instant.astimezone(UTC))
        if end <= start:
            return None, [
                "That time is outside the reviewed interval. Choose new bounds."
            ]
        return (start, end), []
    else:
        if (
            context
            and context[0].astimezone(zone).date() == day
            and (context[1] - timedelta(microseconds=1)).astimezone(zone).date() == day
        ):
            return context, []
        first = last = time.min
        end_day += timedelta(days=1)
    start, error = _local_time(day, first, zone)
    end, other_error = _local_time(end_day, last, zone)
    if error or other_error:
        return None, [error or other_error]
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    if (
        end <= start
        and len(days) < 2
        and day == end_day
        and first.hour >= 18
        and last.hour < 6
    ):
        next_end, error = _local_time(day + timedelta(days=1), last, zone)
        if error:
            return None, [error]
        end = next_end.astimezone(UTC)
    if end <= start:
        return None, [
            "Check the time order. For overnight footage specify the next day."
        ]
    if start >= now:
        return None, ["That date or time is in the future."]
    return (start, min(end, now)), []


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


_EXCLUSION = re.compile(
    r"\b(?:exclude|excluding|except|without|outside|not(?:\s+(?:on|in|at))?)\s+(?:the\s+)?$"
)


_WORD_NUMBERS = {
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
}


def _camera_scope(prompt, cameras):
    numbers = {}
    names = {}
    for camera in cameras:
        name = camera["name"].strip().lower()
        match = re.fullmatch(r"cam(?:era)?[ _-]*(\d+)", name)
        if match:
            numbers.setdefault(match[1], set()).add(str(camera["id"]))
        elif name and not name.isdigit():
            names.setdefault(name, set()).add(str(camera["id"]))

    included, excluded, nearby, questions = set(), set(), set(), []
    marker = r"cam(?:era)?s?[ _-]*"
    # A list ends before a clock, even in "Camera 1, 12:45". Accept both digits and spelled-out numbers zero..ten.
    word_num = "|".join(_WORD_NUMBERS)
    number = rf"(?:\d+|{word_num})\b(?!:)"
    group = rf"{marker}{number}(?:(?:\s*,\s*(?:and\s+)?|\s+(?:and|or)\s+)(?:{marker})?{number})*"
    alternatives = [re.escape(name) for name in sorted(names, key=len, reverse=True)]
    alternatives.append(group)
    pattern = r"(?<!\w)(?:" + "|".join(alternatives) + r")(?!\w)"

    def resolve(match):
        prefix = prompt[: match.start()]
        target = excluded if _EXCLUSION.search(prefix) else included
        label = match[0]
        if label in names:
            references = [(label, names[label])]
        else:
            tokens = re.findall(rf"\d+|\b(?:{word_num})\b", label)
            references = [
                (f"Camera {_WORD_NUMBERS.get(n, n)}", numbers.get(_WORD_NUMBERS.get(n, n), set()))
                for n in tokens
            ]
        for name, ids in references:
            if len(ids) != 1:
                questions.append(f"Choose a registered camera to clarify {name}.")
            else:
                target.update(ids)
                if target is included and re.search(
                    r"\b(?:near|around|by)\s+(?:the\s+)?$", prefix
                ):
                    nearby.update(ids)
        return "@" * len(label)

    masked = re.sub(pattern, resolve, prompt)
    if re.search(
        r"\b(?:on|in|at|near|except|excluding)\s+(?:the\s+)?cam(?:era)?\s+[a-z]", masked
    ):
        questions.append("Choose a registered camera from this site.")
    return masked, included, excluded, nearby, questions


def _locations(
    prompt,
    locations,
    cameras,
    topology_edges,
    time_range,
    area=None,
    *,
    map_enabled=True,
):
    lower, selected, omitted, nearby, questions = _camera_scope(prompt.lower(), cameras)
    found = []
    spans = {}
    clarifications = []
    occupied = set()
    for location in sorted(locations, key=lambda row: len(row["name"]), reverse=True):
        name = location["name"].strip().lower()
        if not name:
            continue
        for hit in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", lower):
            if name in LOCATION_WORDS_TO_IGNORE and not re.search(
                r"\b(?:at|near|outside|inside|excluding)\s+$", lower[: hit.start()]
            ):
                continue
            if hit.span() in occupied:
                clarifications.append(
                    f"Several locations match {name}. Choose one in Set location."
                )
            if any(
                left < hit.end() and right > hit.start() for left, right in occupied
            ):
                continue
            occupied.add(hit.span())
            spans[location["id"]] = hit.start()
            found.append(location)
            break
    warnings = []
    if area:
        clarifications.clear()
        found = [row for row in locations if str(row["id"]) in area["ids"]]
    endpoints = selected | {
        str(camera["id"])
        for camera in cameras
        if camera.get("location_id") in spans
    }
    route_from_to = re.search(
        r"\bfrom\s+(?:@+|[a-z][\w -]*?)\s+to\s+(?:@+|[a-z])", lower
    )
    route_between = len(endpoints) >= 2 and (
        re.search(r"\bbetween\s+(?:the\s+)?@+", lower)
        or (
            re.search(
                r"\bbetween\s+(?:the\s+)?[a-z][\w -]*?\s+and\s+(?:the\s+)?(?:@+|[a-z])",
                lower,
            )
            and not re.search(r"\bbetween\s+\d", lower)
        )
    )
    if (route_from_to and not re.search(r"\b(noon|midnight)\b", route_from_to[0])) or route_between:
        active = False
        if map_enabled and len(endpoints) >= 2:
            # Check if overlapping edges connect the distinct referenced endpoints
            adj: dict[str, set[str]] = {}
            for edge in topology_edges:
                if not _edge_overlaps(edge, time_range):
                    continue
                s = str(edge.get("source_camera_id"))
                t = str(edge.get("target_camera_id"))
                if s in endpoints and t in endpoints:
                    adj.setdefault(s, set()).add(t)
                    adj.setdefault(t, set()).add(s)
            active = bool(adj and endpoints <= adj.keys())
        if not map_enabled:
            clarifications.append(
                "This route needs an active camera map with connections. "
                "Enable a published map in Camera map or choose exact cameras instead."
            )
        elif active:
            clarifications.append(
                "A camera search cannot verify travel order. Replace the route "
                "with exact cameras, then click Lock person in results to review the journey."
            )
        else:
            clarifications.append(
                "No active camera map connection links these cameras. Connect them "
                "in Camera map or select exact cameras directly instead."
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
        start = spans.get(location["id"], 0)
        prefix = lower[max(0, start - 36) : start]
        suffix = lower[
            start + len(location["name"]) : start + len(location["name"]) + 20
        ]
        excluded = bool(_EXCLUSION.search(prefix))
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
    if not found or all(row["excluded"] for row in location_results):
        candidates = recognized_ids
    for left, right in occupied:
        lower = lower[:left] + "@" * (right - left) + lower[right:]
    lower = _OTHER_CAMERA.sub("@", lower)
    unknown_places = re.finditer(
        r"\b(near|around|inside|outside|in|at|by)\s+"
        r"(?:the\s+|a\s+|an\s+)?([a-z]+)",
        lower,
    )
    unknown_postpositions = re.finditer(r"\b([a-z]+)\s+(near|around|by)\s*$", lower)
    unknown_named_place = any(
        place.group(2) not in LOCATION_WORDS_TO_IGNORE for place in unknown_places
    ) or any(
        place.group(1) not in LOCATION_WORDS_TO_IGNORE
        for place in unknown_postpositions
    )
    if not area and unknown_named_place:
        clarifications.append(
            "I could not match that place to a registered location. Choose a location "
            "from this site's camera setup."
        )
    unassigned_requested = bool(re.search(r"\bunassigned\s+cameras?\b", lower))
    if not area and unassigned_requested:
        clarifications.append(
            "Choose specific cameras under Set location, or remove 'unassigned cameras' to search all cameras."
        )
    all_requested = bool(re.search(r"\ball cameras\b", lower))
    if not (
        found
        or selected
        or omitted
        or questions
        or area
        or clarifications
        or all_requested
    ):
        warnings.append("No location was specified, so all site cameras are included.")
    clarifications.extend(questions)
    if nearby:
        adjacent = set()
        if map_enabled:
            for edge in topology_edges:
                pair = {
                    str(edge.get(key))
                    for key in ("source_camera_id", "target_camera_id")
                }
                if (
                    pair & nearby
                    and pair <= recognized_ids
                    and _edge_overlaps(edge, time_range)
                ):
                    adjacent.update(pair)
        if adjacent:
            selected.update(adjacent)
        else:
            warnings.append(
                "No active map connections are available. Review the named cameras only."
            )
    exclusions = sorted((set(exclusions) | omitted) & recognized_ids)
    candidates = sorted(
        (set(candidates) & (selected or recognized_ids)) - set(exclusions)
    )
    if questions or (not area and (unknown_named_place or unassigned_requested)):
        candidates = []
    elif not candidates and (found or selected or omitted):
        if (
            len(found) == 1
            and not location_results[0]["camera_ids"]
            and not location_results[0]["excluded"]
        ):
            clarifications.append(
                f"No cameras are assigned to {found[0]['name']}. Choose another location or assign cameras in Setup."
            )
        else:
            clarifications.append(
                "No cameras match these restrictions. Review the camera selection."
            )
    explicit = (
        "near_camera"
        if nearby
        else "explicit_cameras"
        if selected or questions or area or all_requested
        else "exclusions"
        if omitted
        else "all_site_cameras"
    )
    return location_results, candidates, exclusions, clarifications, warnings, explicit


def quantity_fields(prompt):
    """Parse count and ordering independently, excluding relative time amounts."""
    lower = re.sub(
        r"\blast\s+\d+\s+(?:minutes?|hours?|days?|weeks?)\b", "", prompt.lower()
    )
    match = re.search(
        r"\b(?:only|earliest|latest|first|last|top|show|next|limit to)\s+(\d+|"
        + "|".join(NUMBERS)
        + r")\b(?!:|\s*(?:am|pm|minutes?|hours?|days?|weeks?)\b)",
        lower,
    )
    amount = None
    if match:
        value = match[1]
        amount = max(1, min(100, int(value) if value.isdigit() else NUMBERS[value]))
    order = re.search(
        r"\b(earliest|latest)\b|\b(first|last)\b(?!\s+(?:week|month|night|year))", lower
    )
    sort = None
    if order:
        sort = "earliest" if order[0] in {"first", "earliest"} else "latest"
    elif re.search(
        r"\b(top|relevance|best matches)\b(?!\s*(?:and|with|underneath))", lower
    ):
        sort = "relevance"
    return amount, sort


def _quantity(prompt):
    amount, sort = quantity_fields(prompt)
    return amount or 20, sort or "relevance"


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
    meridiem=None,
    inherited=None,
    appearance_turn=0,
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

    supported, omitted, blocked = constraints(prompt)
    appearance = parse_appearance(supported, appearance_turn)
    attributes = summarize(appearance)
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
    limitations.extend(blocked)
    if re.search(r"\b(?:then|followed by|before|after|subsequently|within)\b", lower):
        masked, selected, *_ = _camera_scope(lower, cameras)
        ordered = re.search(
            r"(?:@[^.!?@]*|^)\b(?:then|followed by|subsequently)\b[^.!?@]*@"
            r"|@\s+(?:before|after)\s+(?:the\s+)?@",
            masked,
        )
        timed = re.search(
            r"\bwithin\s+[\w.]+\s*(?:s|secs?|seconds?|mins?|minutes?|hours?)\b",
            lower,
        )
        if ordered or (timed and (len(selected) > 1 or (appearance_turn and selected))):
            limitations.append(
                "Search cannot verify camera order or travel time. List the cameras "
                "without an order, then use Lock person to review the journey."
            )
    if _OTHER_CAMERA.search(lower):
        clarifications.append(LOCK_REFERENCE)
    if re.search(r"\bwite\b", lower):
        clarifications.append(CONFIRM_WHITE)
    route_or_follow_guidance = bool(
        re.search(
            r"\bwhere\s+(?:did|does|will|were|was)\b.*\b(?:go next|before this|next|earlier|come from|spotted earlier)\b"
            r"|\bwhich\s+camera\s+(?:did|does)\s+(?:this|that|the)\s+(?:person|individual)\s+(?:come from|go to|head to)\b"
            r"|\b(?:follow|trace|track)\s+(?:this\s+|the\s+|that\s+)?(?:person|individual)\b",
            lower,
        )
    )
    if route_or_follow_guidance:
        limitations = [
            item
            for item in limitations
            if not item.startswith("Entry, exit, group posture")
        ]
    limitations.extend([])
    may_reduce = bool(
        omitted and (has_photo or appearance["items"] or appearance_turn)
    )
    if may_reduce and object_term in {"bag", "backpack"}:
        object_term = None
    if object_term and not may_reduce:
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
    if may_reduce and activity_term in {"walking", "running"}:
        activity_term = None
    is_camera_route = bool(
        re.search(r"\b(?:between|from)\s+cam(?:era)?s?[ _-]?\d+", lower)
        and re.search(r"\bmoving\b", lower)
    )
    if (
        omitted
        and not may_reduce
        and not activity_term
        and not object_term
        and not is_camera_route
        and not route_or_follow_guidance
    ):
        limitations.append(
            "Describe the person's clothing or add a photo. Accessories, multi-person counts, bags and motion cannot be verified."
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
    crowded = bool(re.search(r"\bmost crowded\b", lower))
    tracklet_stat |= crowded or bool(re.search(r"\btracklets?\b", lower))
    if (
        re.search(
            r"\b(?:deduplicat\w*|remove duplicates|per camera|for each camera|total visits|unique people)\b",
            lower,
        )
        and not tracklet_stat
    ):
        limitations.append(
            "Results show one observation per local track. Per-camera sightings, distinct visitors and visits cannot be verified."
        )
    if route_or_follow_guidance and not (appearance["items"] or has_photo):
        clarifications.append(
            "Run a person search with a photo or clothing description (or open a saved search in History), then select Lock person on a sighting to review a possible journey."
        )
    if tracklet_stat and (appearance["items"] or has_photo):
        limitations.append(
            "Tracklet counts cover all appearances. Remove the photo or clothing filter to count tracks."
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
    if re.search(
        r"\b(suspicious|something|anything|whatever)\b", supported.lower()
    ) and not (object_term or event_term):
        clarifications.append(
            "Describe an observable person or feature, and provide a date/time "
            "and area."
        )

    time_range, time_clarifications = _time_window(
        normalized, timezone, current, window or inherited, meridiem
    )
    suggested = None
    if time_clarifications == [_INCOMPLETE_TIME] and not (
        window and "time" in overrides
    ):
        suggested = _suggest_window(normalized, timezone, current, meridiem)
        if suggested:
            time_clarifications = ["Choose a time window around this timestamp."]
    conflicts = []
    prompt_range = time_range
    if window:
        if (
            time_clarifications
            and time_clarifications != [_MISSING_TIME]
            and "time" not in overrides
        ):
            clarifications.extend(time_clarifications)
            conflicts.append("time")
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
    (
        locations_found,
        camera_ids,
        excluded_ids,
        place_clarifications,
        place_warnings,
        explicit,
    ) = _locations(
        normalized,
        locations,
        cameras,
        topology_edges,
        time_range or inherited,
        map_enabled=map_enabled,
    )
    if area:
        if (
            area["mode"] == "all"
            and "location" not in overrides
            and (
                locations_found
                or explicit in {"explicit_cameras", "near_camera", "exclusions"}
            )
        ):
            conflicts.append("location")
            clarifications.append("Which location should I use, prompt or selection?")
        elif (
            len(locations_found) > 1
            and "location" not in overrides
            and any(row["excluded"] for row in locations_found)
        ):
            conflicts.append("location")
            clarifications.append("Which location should I use, prompt or selection?")
        elif len(locations_found) == 1 and "location" not in overrides:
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
            explicit,
        ) = _locations(
            normalized,
            locations,
            cameras,
            topology_edges,
            time_range or inherited,
            area,
            map_enabled=map_enabled,
        )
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
    if (
        intent == "person_search"
        and not has_photo
        and not re.search(
            r"\b(person|people|someone|somebody|man|woman|visitor|"
            r"individual|sightings?)\b",
            lower,
        )
    ):
        if (
            not object_term
            and not event_term
            and not activity_term
            and not generic_count
            and not any(attributes.values())
        ):
            clarifications.append("Add a photo or describe the person.")
    if (
        not has_photo
        and re.search(r"\b(image|photo|picture)\b", lower)
        and not re.search(
            r"\b(?:remove|drop|clear|without|no)\s+(?:(?:this|the)\s+)?(?:image|photo|picture)\b",
            lower,
        )
    ):
        clarifications.append("Choose Share image and select the person in the photo.")
    if omitted and intent != "person_search":
        limitations.append("Bags and movement cannot be verified.")
    if intent == "person_search":
        if ambiguous(appearance):
            clarifications.append(QUESTION)
        if appearance["unknown"]:
            warnings.append(
                "Unrecognized appearance terms omitted: "
                + ", ".join(t["word"] for t in appearance["unknown"])
            )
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
    if VEHICLE_LIMIT in limitations:
        camera_ids, excluded_ids, locations_found = [], [], []
        explicit = "unavailable"
        warnings = []
    return {
        **({"suggested_window": suggested} if suggested else {}),
        "status": status,
        "intent": intent,
        "omitted": omitted,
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
        "appearance": appearance if intent == "person_search" else None,
        "appearance_phrase": phrase(appearance) if intent == "person_search" else "",
        "attributes": attributes if intent == "person_search" else {},
        "conflicts": conflicts,
        "area": area,
        "location": locations_found,
        "prompt_window": {"starts_at": prompt_range[0], "ends_at": prompt_range[1]}
        if prompt_range and "time" in conflicts
        else None,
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
            "basis": ("location_and_topology" if map_enabled else "location")
            if locations_found
            else explicit,
        },
        "sort": sort,
        "limit": quantity,
        "topology_aware": bool(
            map_enabled and (locations_found or explicit == "near_camera")
        ),
        "fewest": bool(tracklet_stat and "fewest" in lower),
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
