"""Keep the reviewed English appearance tokens together through text encoding."""

import re

COLORS = set(
    (
        "black blue brown gray grey green orange pink purple red white "
        "yellow navy khaki magenta silver beige maroon turquoise violet "
        "gold teal "
    ).split()
)
CLOTHING = set(
    (
        "coat dress hoodie jacket jeans pants shirt shorts skirt sweater "
        "top trousers uniform t-shirt hat glasses jumper trainers boots "
        "cloak kurta tunic shoes cap vest sweatshirt scarf sunglasses "
        "blazer "
    ).split()
)
MODIFIERS = set(
    (
        "light dark bright pale deep neon denim puffer safety striped checked "
        "plain patterned long short coloured colored long-sleeved short-sleeved "
        "leather hooded "
    ).split()
)
ALIASES = {
    "jackets": "jacket",
    "jeens": "jeans",
    "jacet": "jacket",
    "tshrt": "t-shirt",
    "tshirt": "t-shirt",
    "t shirt": "t-shirt",
    "parka": "jacket",
    "greay": "grey",
    "hoodiee": "hoodie",
    "bleu": "blue",
    "sneekers": "trainers",
    "denims": "jeans",
}
DESCRIPTORS = COLORS | CLOTHING | MODIFIERS | ALIASES.keys()
PLURAL = set(
    "jeans pants shorts trousers trainers boots shoes glasses sunglasses".split()
)
QUESTION = (
    "Which colour goes with each item? Describe one outfit, "
    "for example red jacket and blue jeans."
)


def parse_appearance(prompt, turn=0):
    items, pending, unknown = [], [], []
    negative = False
    last = 0
    for match in re.finditer(r"\bt\s+shirt\b|\b[a-z]+(?:-[a-z]+)*\b", prompt, re.I):
        raw = " ".join(match.group().lower().split())
        word = ALIASES.get(raw, raw)
        before = prompt[last : match.start()].lower()
        last = match.end()
        # Keep an unrecognized noun after a colour visible in the review.
        follows_modifier = bool(pending and not before.strip())
        if before.strip() or word not in DESCRIPTORS:
            if pending:
                items.append(pending)
                pending = []
            if before.strip():
                negative = False
        if word in {"not", "without", "no", "exclude", "excluding", "except", "remove"}:
            negative = True
            continue
        if word in {"a", "an", "the", "wearing"}:
            continue
        token = {"turn": turn, "word": word, "start": match.start(), "end": match.end()}
        if word not in DESCRIPTORS:
            boundary = word in {
                "or",
                "and",
                "but",
                "with",
                "in",
                "on",
                "by",
                "from",
                "to",
                "at",
                "near",
                "today",
                "yesterday",
                "last",
                "instead",
                "only",
                "between",
                "before",
                "after",
                "around",
                "outside",
                "inside",
            }
            if (
                (follows_modifier and not boundary)
                or re.search(
                    r"\b(?:wearing|dressed in)\s+(?:an?\s+)?$",
                    prompt[: match.start()],
                    re.I,
                )
                or word in {"rucksack", "backpak", "backpack"}
            ):
                unknown.append(token)
            negative = False
            continue
        if word == "top" and re.match(
            r"\s+(?:\d|one|two|three|five|ten|twenty)\b", prompt[last:], re.I
        ):
            continue
        if negative:
            if word in CLOTHING:
                negative = False
            continue
        pending.append(token)
        if word in CLOTHING:
            items.append(pending)
            pending = []
    if pending:
        items.append(pending)
    alternatives = []
    for i in range(1, len(items)):
        gap = prompt[items[i - 1][-1]["end"] : items[i][0]["start"]]
        if re.search(r"\bor\b|/", gap, re.I):
            alternatives.append([i - 1, i])
    return dict(
        version=1, turn=turn, items=items, alternatives=alternatives, unknown=unknown
    )


def garment(item):
    return item[-1]["word"] if item[-1]["word"] in CLOTHING else None


def summarize(appearance):
    words = {token["word"] for item in appearance["items"] for token in item}
    return dict(colors=sorted(words & COLORS), clothing=sorted(words & CLOTHING))


def phrase(appearance):
    parts = []
    for item in appearance["items"]:
        name = " ".join(t["word"] for t in item)
        if garment(item) and garment(item) not in PLURAL:
            name = ("an " if name[0] in "aeiou" else "a ") + name
        parts.append(name)
    choices = {right for _, right in appearance["alternatives"]}
    return "".join(
        ("" if i == 0 else " or " if i in choices else " and ") + part
        for i, part in enumerate(parts)
    )


def ambiguous(appearance):
    items = appearance["items"]
    return bool(
        appearance["alternatives"]
        or (len(items) > 1 and any(not garment(i) for i in items))
        or any(sum(t["word"] in COLORS for t in i) > 1 for i in items)
    )


def refine_appearance(previous, current, prompt):
    """Resolve replacements only if there is one possible target."""
    old = previous["items"]
    new = current["items"]
    if not new:
        return {**previous, "turn": current["turn"]}, ambiguous(previous) or bool(
            re.search(
                r"\b(remove|not|without|exclude)\s+(?:the\s+)?(?:"
                + "|".join(DESCRIPTORS)
                + r")\b",
                prompt,
                re.I,
            )
        )
    # A fresh outfit on a named camera replaces the previous description.
    # Explicit additions and targeted corrections still use the merge below.
    scoped_outfit = (
        re.search(r"\b(?:on|at|in)\s+cam(?:era)?[_ -]?\d+\b", prompt, re.I)
        and all(garment(item) for item in new)
        and not re.search(
            r"\b(also|add|include|with|change|replace|make)\b", prompt, re.I
        )
    )
    if (
        not old
        or scoped_outfit
        or ambiguous(previous)
        or (
            re.match(r"\s*instead look for\b", prompt, re.I)
            and all(garment(item) for item in new)
        )
        or (
            re.search(r"\b(instead|actually)\b", prompt, re.I)
            and all(garment(item) for item in new)
            and not any(garment(item) == garment(row) for row in old for item in new)
        )
    ):
        return current, ambiguous(current)
    items = list(old)
    correction = bool(
        re.search(
            r"\b(change|instead|replace|switch|actually|make|not)\b", prompt, re.I
        )
    )
    target = None
    if (
        correction
        and len(new) == 2
        and (
            not garment(new[0])
            or not garment(new[1])
            or re.search(r"\b(?:change|replace|switch)\b", prompt, re.I)
        )
        and re.search(
            r"\b(to|with)\b", prompt[new[0][-1]["end"] : new[1][0]["start"]], re.I
        )
    ):
        target, new = new[0], new[1:]
    elif correction and len(new) == 2 and garment(new[0]) and not garment(new[1]):
        target, new = new[0], new[1:]
    if ambiguous({**current, "items": new}):
        return current, True
    for item in new:
        name = garment(target or item)
        matches = [i for i, row in enumerate(items) if name and garment(row) == name]
        if not name:
            removed = re.search(r"\bnot\s+([a-z]+)", prompt, re.I)
            old_color = (
                target[0]["word"] if target else removed[1].lower() if removed else None
            )
            matches = [
                i
                for i, row in enumerate(items)
                if not old_color or any(t["word"] == old_color for t in row)
            ]
        if not matches and correction and len(old) == 1 and not target:
            matches = [0]
        if len(matches) > 1 or (not matches and (correction or not name)):
            return previous, True
        if matches:
            idx = matches[0]
            if garment(item) or not garment(items[idx]):
                items[idx] = item
            else:
                # Recolour the specified item without losing material or pattern.
                retained = [
                    t
                    for t in items[idx][:-1]
                    if t["word"]
                    in {"denim", "leather", "striped", "checked", "hooded", "patterned"}
                    and t["word"] not in {n["word"] for n in item}
                ]
                items[idx] = [*item, *retained, items[idx][-1]]
        else:
            items.append(item)
    return {
        **current,
        "items": items,
        "unknown": previous["unknown"] + current["unknown"],
    }, False
