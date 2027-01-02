"""Compare same-colour upper garments for simple text-only requests."""

from app.search.clothing_color import SUPPORTED

FAMILIES = (("shirt", "t-shirt"), ("jacket", "coat"), ("hoodie",))
GARMENTS = tuple(word for family in FAMILIES for word in family)


def simple_garment(parsed):
    color = parsed.get("upper_color")
    if color not in SUPPORTED or parsed.get("input_mode", "text") != "text":
        return None
    words = (parsed.get("appearance_phrase") or "").lower().split()
    if words[:1] == ["a"]:
        words = words[1:]
    if len(words) == 2 and words[0] == color and words[1] in GARMENTS:
        return words[1]
    return None


def comparison_prompts(color, garment):
    if color not in SUPPORTED or garment not in GARMENTS:
        return []
    return [f"a person wearing a {color} {item}" for item in GARMENTS]
