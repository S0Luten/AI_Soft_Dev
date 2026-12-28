"""Only public catalog names may be sent by automated lookups."""

import re
from functools import lru_cache

CHARACTERS = {
    "Makima": (
        r"маким(?:а|у|ы|е|ой)?|makima",
        "Chainsaw Man",
        "pale red hair, single long braid, bangs, golden eyes with concentric rings",
    ),
    "Power": (r"пауэр", "Chainsaw Man", "pink-blonde hair, red horns, yellow eyes"),
    "Yor Forger": (
        r"йор форджер|yor forger",
        "Spy x Family",
        "long black hair, red eyes, golden hairband",
    ),
    "Mei": (
        r"м[еэ]й из (?:овервотч|overwatch)|mei overwatch",
        "Overwatch",
        "brown hair in a bun, round glasses",
    ),
    "Yennefer": (r"йеннифэр|йеннифер|yennefer", "The Witcher", "wavy black hair, violet eyes"),
    "Geralt": (r"геральт(?:а)?|geralt", "The Witcher", "white hair, facial scar, amber eyes"),
}


@lru_cache(maxsize=1024)
def normalize_names(text):
    for name, (pattern, _, _) in CHARACTERS.items():
        text = re.sub(r"(?<![^\W_])(?:" + pattern + r")(?![^\W_])", name, text, flags=re.I)
    return text


@lru_cache(maxsize=512)
def recognized_names(text):
    text = normalize_names(text).replace("_", " ")
    return [
        name
        for name in CHARACTERS
        if re.search(r"\b" + name + r"\b", text, re.I)
        and not re.search(r"(?:не|без|no|without)\s+" + name + r"\b", text, re.I)
    ]
