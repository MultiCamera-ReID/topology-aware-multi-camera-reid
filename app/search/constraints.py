"""Conservative boundaries for person-appearance searches."""

import re

from app.search.appearance import COLORS, DESCRIPTORS, MODIFIERS

_SHADE = "|".join(sorted(COLORS | MODIFIERS))
_BAG = re.compile(
    rf"\b(?:carrying\s+|wearing\s+)?(?:an?\s+|the\s+)?(?:(?:{_SHADE})\s+)*"
    r"(?:duffel\s+|shoulder\s+)?(?:bag|handbag|backpack|backpak|rucksack|back pack|suitcase)s?\b",
    re.I,
)
_MOTION = re.compile(
    r"\b(?:walking|running|heading|moving|jogging)"
    r"(?:\s+(?:to the |towards the )?"
    r"(?:left|right|north|south|east|west|away|forward|backwards"
    r"|upstairs|downstairs|together|slowly|quickly)\b)*\b",
    re.I,
)
_NEGATIVE = re.compile(
    r"\b(?:not|no|without|except|excluding|exclude|remove|isn't|isnt)\s+"
    r"(?:(?:wearing|carrying|in|a|an|the|any)\s+)*"
    r"(?:people|person|someone|bag|backpack|rucksack|handbag|walking|running|"
    + "|".join(sorted(DESCRIPTORS))
    + r")\b",
    re.I,
)
_BLOCKS = [
    (
        r"vehicles?|cars?|vans?|trucks?|buses|bus|scooters?|motorcycles?|"
        r"bikes?|bicycles?|cycl(?:ing|ist)|suv|sedan|license plate",
        "Vehicle searches are unavailable.",
    ),
    (
        r"gun|guns|knife|knives|weapon|weapons|pistol|rifle|box|boxes|parcel|package|phone",
        "The search cannot verify weapons or other carried objects.",
    ),
    (
        r"predict\w*|will be|will go|will appear|forecast|future|tomorrow|next week",
        "Search recorded footage only. Future activity cannot be predicted.",
    ),
    (
        r"name|named|identity|who is|who's|identify by name|called",
        "Search by appearance or photo. Names and identities cannot be verified.",
    ),
    (
        r"loiter\w*|dwell\w*|crouch(?:ing|ed)?|kneel(?:ing)?|crawl(?:ing)?|climb(?:ing)?|"
        r"standing together|sitting together|side by side|"
        r"(?:two|three|four|five|\d+)\s+people\s+(?:standing|sitting|talking|meeting|gathering)|"
        r"enter(?:ing|ed|s)?|exit(?:ing|ed|s)?|leav(?:ing|es)|"
        r"left the (?:building|room|area)|fighting|falling|fell|fall|dropped"
        r"|theft|stealing",
        "Entry, exit, group posture and other events cannot be verified from appearance.",
    ),
]
_BLOCKS = [
    (re.compile(r"\b(?:" + pattern + r")\b", re.I), reason)
    for pattern, reason in _BLOCKS
]


def constraints(prompt):
    """Mask only secondary appearance-incompatible terms, preserving offsets."""
    blocked = [reason for pattern, reason in _BLOCKS if pattern.search(prompt)]
    name = re.search(
        r"\b(?i:find|locate|show me|search for)\s+([A-Z][a-z]+)\s+([A-Z][a-z]+)\b",
        prompt,
    )
    if name and not any(
        w.lower()
        in DESCRIPTORS
        | {
            "camera",
            "person",
            "people",
            "someone",
            "man",
            "woman",
            "the",
            "east",
            "west",
            "north",
            "south",
        }
        for w in name.groups()
    ):
        blocked.append("Search by appearance or photo. Names cannot be verified.")
    if _NEGATIVE.search(prompt) and not re.fullmatch(
        rf"not (?:{_SHADE}) but (?:{_SHADE})", prompt.strip(), re.I
    ):
        blocked.append(
            "Negative appearance filters cannot be verified. "
            "Describe what is visible instead."
        )
    omitted = []

    def mask(match):
        omitted.append(match.group())
        return " " * len(match.group())

    for pattern in (_BAG, _MOTION):
        prompt = pattern.sub(mask, prompt)
    return prompt, omitted, blocked
