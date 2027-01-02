"""Merge a follow-up prompt with its explicitly saved search-plan context."""

import re

from app.search.appearance import QUESTION, phrase, refine_appearance, summarize
from app.search.prompts import CONFIRM_WHITE, LOCK_REFERENCE, quantity_fields

MISSING_TIME = "What date or time window should I search?"
PERSON_CLARIFICATION = "Add a photo or describe the person."
_ANAPHORIC_PLACE = re.compile(
    r"\b(?:there|same\s+(?:place|location|area|camera)|"
    r"(?:that|this|previous|prior)\s+(?:camera|place|location|area|spot))\b",
    re.I,
)


_PHOTO = r"(?:(?:this|the|my|same)\s+)*(?:photo|image|picture)"
_MODE_COMMAND = re.compile(
    rf"\b(?P<text>(?:remove|drop|clear|without)\s+{_PHOTO}|text[- ]only)\b"
    rf"|\b(?P<image>(?:remove|drop|clear)\s+(?:(?:the|this)\s+)?(?:description|text)"
    rf"|{_PHOTO}[- ]only|only\s+(?:use\s+)?{_PHOTO})\b"
    rf"|\b(?P<keep>(?:keep|retain|without changing)\s+{_PHOTO})\b",
    re.I,
)
_NEGATED = re.compile(
    r"\b(?:not|no|never|don['\u2019]?t|without)\b[^,.;!?]*$", re.I
)


def followup_mode(prompt: str) -> str | None:
    """Only explicit, unopposed requests may discard part of a search."""
    choices = set()
    for match in _MODE_COMMAND.finditer(prompt):
        prefix = prompt[:match.start()]
        if _NEGATED.search(prefix):
            choices.add("keep")
        elif match.lastgroup:
            choices.add(match.lastgroup)
    # Keeping a photo is compatible with asking for image-only retrieval.
    if "text" in choices and len(choices) > 1:
        return "conflict"
    if "image" in choices:
        return "image"
    return "text" if "text" in choices else None


def merge_followup(previous: dict, updated: dict, prompt: str) -> dict:
    """Merge only fields the follow-up actually changes; leave uncertainty visible."""
    result = dict(updated)
    prior_scope = previous.get("camera_scope") or {}
    prior_camera_ids = set(prior_scope.get("included_camera_ids", []))
    updated_locations = updated.get("location") or []
    included_locations = [
        item for item in updated_locations if not item.get("excluded")
    ]
    excluded_ids = set(
        (updated.get("camera_scope") or {}).get("excluded_camera_ids", [])
    )
    lower = prompt.lower()

    scope = updated.get("camera_scope") or {}
    explicit = scope.get("basis") in {"explicit_cameras", "near_camera"}
    ambiguous_place_ref = False
    if (
        re.search(r"\b(?:remove (?:the )?camera restriction|all cameras)\b", lower)
        and not excluded_ids
    ):
        camera_ids = set(scope["included_camera_ids"])
    elif updated.get("area") or included_locations or explicit:
        camera_ids = set(scope["included_camera_ids"])
        if re.search(r"\b(also|add|include|including)\b", lower):
            camera_ids.update(prior_camera_ids)
    else:
        if _ANAPHORIC_PLACE.search(lower) and prior_scope.get("basis") == "all_site_cameras" and len(prior_camera_ids) > 1:
            ambiguous_place_ref = True
        result["area"] = previous.get("area")
        camera_ids = prior_camera_ids
        excluded_ids.update(prior_scope.get("excluded_camera_ids", []))
        result["location"] = [
            row
            for row in previous.get("location", [])
            if not set(row.get("camera_ids", [])).intersection(excluded_ids)
        ]
        result["topology_aware"] = previous.get("topology_aware", False)

    camera_ids.difference_update(excluded_ids)
    result["camera_scope"] = {
        "included_camera_ids": sorted(camera_ids),
        "excluded_camera_ids": sorted(excluded_ids),
        "basis": "conversation_refinement",
    }
    if scope.get("basis") == "unavailable":
        result["camera_scope"] = scope
        result["location"] = []
        result["topology_aware"] = False

    if not updated.get("time_range") and previous.get("time_range"):
        result["time_range"] = dict(previous["time_range"])
        result["time_range"]["source"] = "inherited_from_previous_plan"

    old_attributes = previous.get("attributes") or {}
    new_attributes = updated.get("attributes") or {}
    removed_attributes = set(
        re.findall(
            r"\b(?:not|without|exclude|excluding|except|remove)\s+"
            r"(?:the\s+|a\s+|an\s+)?([a-z]+)\b",
            lower,
        )
    )
    if previous.get("subject") == "person" and updated.get("intent") == "person_search":
        replaces_attributes = bool(
            re.search(r"\b(instead|replace|change|switch)\b", lower)
        )
        result["attributes"] = {
            key: sorted(
                set(new_attributes.get(key, []))
                if replaces_attributes and new_attributes.get(key)
                else set(old_attributes.get(key, [])) - removed_attributes
                | set(new_attributes.get(key, []))
            )
            for key in {"colors", "clothing"}
        }
        result["subject"] = "person"

    amount, order = quantity_fields(prompt)
    has_quantity = amount is not None
    result["sort"] = order or previous.get("sort", "relevance")
    result["limit"] = amount or previous.get("limit", 20)

    clarifications = [
        item
        for item in updated.get("clarifications", [])
        if item != MISSING_TIME
        and not (item == PERSON_CLARIFICATION and previous.get("subject") == "person")
    ]
    # A time or camera edit does not resolve a missing reference or colour.
    unresolved = previous.get("clarifications", [])
    if not re.match(r"^(actually|instead|replace)\b", lower):
        if CONFIRM_WHITE in unresolved and not new_attributes.get("colors"):
            clarifications.append(CONFIRM_WHITE)
        if LOCK_REFERENCE in unresolved:
            clarifications.append(LOCK_REFERENCE)
        clarifications = list(dict.fromkeys(clarifications))
    if ambiguous_place_ref:
        clarifications.append(
            "Choose which camera or location you mean instead of using all cameras."
        )
    if (
        re.search(r"\bthat\s+person\b", lower)
        and not updated.get("appearance_phrase")
        and not previous.get("appearance_phrase")
        and not previous.get("photo_revision")
    ):
        clarifications.append(
            "Add a photo, lock a person from results, or describe what they are wearing."
        )
    if updated.get("appearance") and previous.get("appearance"):
        merged, unclear = refine_appearance(
            previous["appearance"], updated["appearance"], prompt
        )
        result.update(
            appearance=merged,
            appearance_phrase=phrase(merged),
            attributes=summarize(merged),
        )
        clarifications = [q for q in clarifications if q != QUESTION]
        if unclear:
            clarifications.append(QUESTION)
    elif any(old_attributes.values()) and not previous.get("appearance"):
        # Legacy plans have no trustworthy pairings.
        result.pop("appearance", None)
        result.pop("appearance_phrase", None)
    moves_time_without_range = bool(
        re.search(
            r"\b(move|shift|extend|shorten|make)\b.{0,32}\b(earlier|later|longer|shorter)\b",
            lower,
        )
    ) and not updated.get("time_range")
    if moves_time_without_range:
        clarifications.append(
            "Give the new start and end time; I will not change the saved time "
            "range based on 'earlier' or 'later' alone."
        )
    result["clarifications"] = clarifications
    result["warnings"] = [
        w for w in updated.get("warnings", []) if "all site cameras" not in w
    ]
    result["status"] = (
        "unsupported"
        if result.get("limitations")
        else "clarification"
        if clarifications
        else "ready"
    )
    if not result.get("time_range"):
        result["status"] = (
            "unsupported" if result.get("limitations") else "clarification"
        )
        if MISSING_TIME not in result["clarifications"]:
            result["clarifications"].append(MISSING_TIME)
    if re.search(r"\bmore\b", lower) and has_quantity:
        result["limit"] = min(
            100,
            previous.get("limit", 20) + updated.get("limit", 20),
        )
    return result
