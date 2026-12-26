"""Small, explicit offline phrase maps for the supported M10 prompt subset."""

import re

MALAYALAM = {
    "പകരം": "instead",
    "കൂടി ഉൾപ്പെടുത്തുക": "also include",
    "കൂടി": "also",
    "ഉൾപ്പെടുത്തുക": "include",
    "കഴിഞ്ഞ 24 മണിക്കൂറിൽ": "past 24 hours",
    "കഴിഞ്ഞ": "past",
    "മണിക്കൂറിൽ": "hours",
    "ഇന്നലെ": "yesterday",
    "ഇന്ന്": "today",
    "നീല": "blue",
    "കറുപ്പ്": "black",
    "വെളുപ്പ്": "white",
    "മഞ്ഞ": "yellow",
    "പച്ച": "green",
    "തവിട്ട്": "brown",
    "ചുവന്ന": "red",
    "ചുവപ്പ്": "red",
    "ജാക്കറ്റ്": "jacket",
    "ഷർട്ട്": "shirt",
    "കോട്ട്": "coat",
    "ജീൻസ്": "jeans",
    "യൂണിഫോം": "uniform",
    "ധരിച്ച": "wearing",
    "ബാഗ്": "bag",
    "ബാക്ക്പാക്ക്": "backpack",
    "പാക്കേജ്": "package",
    "കാർ": "car",
    "ഓടുന്ന": "running",
    "നടക്കുന്ന": "walking",
    "വീഴുന്ന": "falling",
    "വിട്ടുപോയി": "left behind",
    "വ്യക്തിയെ": "person",
    "വ്യക്തി": "person",
    "സമീപം": "near",
    "കണ്ടെത്തുക": "find",
    "കണ്ടെത്തൂ": "find",
}

HINDI = {
    "बदले में": "instead",
    "और शामिल करें": "also include",
    "साथ में जोड़ें": "also add",
    "शामिल करें": "include",
    "जोड़ें": "add",
    "पिछले 24 घंटे": "past 24 hours",
    "पिछले": "past",
    "घंटे": "hours",
    "आज": "today",
    "नीला": "blue",
    "काला": "black",
    "सफेद": "white",
    "पीला": "yellow",
    "हरा": "green",
    "भूरा": "brown",
    "लाल": "red",
    "जैकेट": "jacket",
    "शर्ट": "shirt",
    "कोट": "coat",
    "जीन्स": "jeans",
    "वर्दी": "uniform",
    "पहने": "wearing",
    "बैग": "bag",
    "बैकपैक": "backpack",
    "पैकेज": "package",
    "कार": "car",
    "दौड़ते": "running",
    "दौड़ना": "running",
    "चलते": "walking",
    "गिरते": "falling",
    "गिरा": "fell",
    "लावारिस": "abandoned",
    "सबसे व्यस्त": "busiest",
    "भीड़": "occupancy",
    "व्यक्ति को": "person",
    "व्यक्ति": "person",
    "के पास": "near",
    "खोजें": "find",
    "ढूंढें": "find",
}

MANGLISH = {
    "pakaram": "instead",
    "koode": "also",
    "ulppeduthuka": "include",
    "kazhinja": "past",
    "innale": "yesterday",
    "innu": "today",
    "chuvanna": "red",
    "chuvappu": "red",
    "jaket": "jacket",
    "itta": "wearing",
    "personine": "person",
    "vyakthiye": "person",
    "vyakthi": "person",
    "aduthu": "near",
    "aduth": "near",
    "kandupidikkuka": "find",
    "kandethuka": "find",
    "neela": "blue",
    "karuppu": "black",
    "veluppu": "white",
    "manja": "yellow",
    "pacha": "green",
    "odunna": "running",
    "nadakkunna": "walking",
    "veezhunna": "falling",
    "vittupoyi": "left behind",
}


def _replace_phrases(value: str, phrases: dict[str, str], *, word_boundaries: bool):
    for source, target in sorted(phrases.items(), key=lambda item: -len(item[0])):
        pattern = re.escape(source)
        if word_boundaries:
            pattern = rf"(?<!\w){pattern}(?!\w)"
        value = re.sub(pattern, target, value, flags=re.IGNORECASE)
    return value


def normalize_prompt(prompt: str):
    """Return normalized text, language, and safe clarification messages.

    This is a finite offline vocabulary, not general-purpose translation. Site
    location names are left intact so they can match the operator's registry.
    """
    value = " ".join(prompt.split())
    if re.search(r"[\u0d00-\u0d7f]", value):
        language, phrases, bounds = "malayalam", MALAYALAM, False
    elif re.search(r"[\u0900-\u097f]", value):
        language, phrases, bounds = "hindi", HINDI, False
    else:
        tokens = {token.lower() for token in re.findall(r"[A-Za-z]+", value)}
        if tokens.intersection(MANGLISH):
            language, phrases, bounds = "manglish", MANGLISH, True
        elif re.search(r"[^\x00-\x7f]", value):
            return (
                value,
                "unsupported",
                [
                    "This prompt language is not configured. Use English, Malayalam, "
                    "Hindi, or the supported Manglish phrases."
                ],
            )
        else:
            return value, "english", []

    ambiguous = language == "hindi" and re.search(r"कल", value) is not None
    value = _replace_phrases(value, phrases, word_boundaries=bounds)
    clarifications = []
    if ambiguous:
        clarifications.append(
            "Hindi 'कल' can mean yesterday or tomorrow. Give an exact date or "
            "a clear range such as 'past 24 hours'."
        )
        value = re.sub(r"कल", "", value)
    return " ".join(value.split()), language, clarifications
