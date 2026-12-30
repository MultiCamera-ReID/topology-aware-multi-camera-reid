"""Keep the reviewed English appearance tokens together through text encoding."""

import re

COLORS = set(
    (
        "black blue brown gray grey green orange pink purple red white "
        "yellow navy khaki magenta silver beige maroon turquoise violet "
        "gold teal crimson charcoal cream olive tan burgundy "
    ).split()
)
CLOTHING = set(
    (
        "coat dress hoodie jacket jeans pants shirt shorts skirt sweater "
        "top trousers uniform t-shirt hat hardhat jumper trainers boots "
        "cloak kurta tunic shoes cap vest sweatshirt scarf blazer "
        "polo cardigan pullover fleece overcoat windbreaker anorak "
        "chinos slacks leggings sweatpants blouse suit raincoat "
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
    "blak": "black",
    "jackets": "jacket",
    "shirts": "shirt",
    "hoodies": "hoodie",
    "coats": "coat",
    "sweaters": "sweater",
    "vests": "vest",
    "caps": "cap",
    "hats": "hat",
    "hardhats": "hardhat",
    "tops": "top",
    "dresses": "dress",
    "skirts": "skirt",
    "uniforms": "uniform",
    "jumpers": "jumper",
    "scarves": "scarf",
    "blazers": "blazer",
    "polos": "polo",
    "cardigans": "cardigan",
    "pullovers": "pullover",
    "overcoats": "overcoat",
    "raincoats": "raincoat",
    "jeens": "jeans",
    "jacet": "jacket",
    "tshrt": "t-shirt",
    "tshirt": "t-shirt",
    "tshirts": "t-shirt",
    "t-shirts": "t-shirt",
    "t shirt": "t-shirt",
    "t shirts": "t-shirt",
    "hard hat": "hardhat",
    "hard hats": "hardhat",
    "parka": "jacket",
    "greay": "grey",
    "hoodiee": "hoodie",
    "bleu": "blue",
    "sneekers": "trainers",
    "denims": "jeans",
}
DESCRIPTORS = COLORS | CLOTHING | MODIFIERS | ALIASES.keys()
PLURAL = set(
    "jeans pants shorts trousers trainers boots shoes ".split()
)
QUESTION = (
    "Which colour goes with each item? Describe one outfit, "
    "for example red jacket and blue jeans."
)


def parse_appearance(prompt, turn=0):
    items, pending, unknown = [], [], []
    negative = False
    last = 0
    matches = list(
        re.finditer(
            r"\bt\s+shirt\b|\bhard\s+hat\b|\b[a-z]+(?:-[a-z]+)*\b", prompt, re.I
        )
    )
    for idx, match in enumerate(matches):
        raw = " ".join(match.group().lower().split())
        word = ALIASES.get(raw, raw)
        if word == "denim":
            nxt = (
                ALIASES.get(
                    " ".join(matches[idx + 1].group().lower().split()),
                    matches[idx + 1].group().lower(),
                )
                if idx + 1 < len(matches)
                else ""
            )
            if nxt not in CLOTHING and nxt not in MODIFIERS:
                word = "jeans"
        before = prompt[last : match.start()].lower()
        last = match.end()
        # Keep an unrecognized noun after a colour visible in the review.
        follows_modifier = bool(pending and not before.strip())
        if (
            word in COLORS
            and not pending
            and items
            and not garment(items[-1])
            and all(t["word"] in COLORS for t in items[-1])
            and re.search(r"\band\s+$", prompt[: match.start()].lower())
            and re.match(
                r"^\s*(?:striped|checked|patterned)\b", prompt[match.end() :], re.I
            )
        ):
            pending = [
                *items.pop(),
                {
                    "turn": turn,
                    "word": "and",
                    "start": match.start(),
                    "end": match.start(),
                },
            ]
            before = ""
            follows_modifier = True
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
        # Handle "<garment> in <color>" or "<g1> or <g2> in <color>"
        if (
            word in COLORS
            and not pending
            and re.search(r"\bin\s+$", prompt[: match.start()].lower())
            and items
            and garment(items[-1])
            and not any(t["word"] in COLORS for t in items[-1])
        ):
            # Apply single trailing "in <color>" backwards across uncoloured linked items
            target_idx = len(items) - 1
            while target_idx > 0:
                gap = prompt[
                    items[target_idx - 1][-1]["end"] : items[target_idx][0]["start"]
                ]
                if re.search(r"^\s*or\s*$", gap, re.I) and not any(
                    t["word"] in COLORS for t in items[target_idx - 1]
                ):
                    target_idx -= 1
                else:
                    break
            for j in range(target_idx, len(items)):
                items[j] = [token, *items[j]]
            continue
        # Allow compound shade "navy blue" on one garment without splitting or ambiguity
        if word == "blue" and pending and pending[-1]["word"] == "navy" and not before.strip():
            pending[-1] = {
                "turn": turn,
                "word": "navy",
                "start": pending[-1]["start"],
                "end": match.end(),
            }
            pending.append(token)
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
    words = {
        token["word"]
        for item in appearance["items"]
        for token in item
        if token["word"] in (COLORS | CLOTHING | MODIFIERS)
    }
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
    if len(items) > 1 and any(not garment(i) for i in items):
        return True
    for item in items:
        cols = [t["word"] for t in item if t["word"] in COLORS]
        if len(cols) > 1:
            is_compound_navy = cols == ["navy", "blue"]
            is_patterned = any(t["word"] in {"striped", "checked", "patterned"} for t in item)
            if not (is_compound_navy or is_patterned):
                return True
    if appearance["alternatives"]:
        # Only clarify alternatives if conflicting colours or ambiguous un-paired modifiers remain
        for left, right in appearance["alternatives"]:
            lc = tuple(t["word"] for t in items[left] if t["word"] in COLORS)
            rc = tuple(t["word"] for t in items[right] if t["word"] in COLORS)
            if lc != rc or not lc:
                return True
    # Detect mutually contradictory colours on the same garment noun in one outfit (e.g. bright red jacket and bright blue jacket)
    garment_colors: dict[str, tuple[str, ...]] = {}
    for item in items:
        g = garment(item)
        cols = tuple(t["word"] for t in item if t["word"] in COLORS)
        if g and cols:
            if g in garment_colors and garment_colors[g] != cols:
                return True
            garment_colors[g] = cols
    return False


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
