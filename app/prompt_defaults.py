import re

from app.prompt_profiles import PONY_SCORES, is_animagine, is_noob_vpred, is_pony, xl_tag_family

PRESETS = ("anime illustration", "photorealistic", "3D render", "colored manga", "monochrome")
STYLE_WORDS = {
    "anime",
    "anime illustration",
    "anime style",
    "source anime",
    "realistic",
    "realism",
    "photorealistic",
    "photorealism",
    "3d",
    "3d render",
    "3d rendering",
    "manga",
    "colored manga",
    "monochrome",
    "grayscale",
    "greyscale",
    "full color",
    "black and white",
}


def without_style(text):
    return ", ".join(
        tag.strip()
        for tag in text.split(",")
        if tag.strip().lower().replace("_", " ") not in STYLE_WORDS
    )


def selected_style(description, style):
    if style.strip():
        return style.strip()
    if re.search(r"\b(?:манг[аиуеой]+|manga)\b", description, re.I):
        if re.search(
            r"\b(?:ч[ /.-]?б|ч[её]рно[ -]?бел\w*|монохром\w*|monochrome|black and white)\b",
            description,
            re.I,
        ):
            return "monochrome"
        if re.search(r"\b(?:цветн\w*|colou?red|full colou?r)\b", description, re.I):
            return "colored manga"
    for pattern, value in (
        (r"\b(?:аниме|anime)\b", PRESETS[0]),
        (r"\b(?:3д|3d)\b", PRESETS[2]),
        (r"\b(?:фотореал\w*|реализм|реалистич\w*|photoreal\w*|realistic)\b", PRESETS[1]),
    ):
        if re.search(pattern, description, re.I) and not re.search(
            r"(?:не|без|no|not|without)\s+" + pattern, description, re.I
        ):
            return value
    return ""


NEGATIVE = (
    "low quality",
    "bad anatomy",
    "bad hands",
    "extra limbs",
    "extra fingers",
    "missing fingers",
    "fused fingers",
    "blurry",
    "watermark",
)
ART_STYLE = re.compile(
    r"\b(?:anime|manga|cartoon|photorealistic|photographic|photorealism|realistic|realism|photo|"
    r"watercolou?r|oil painting|pixel art|3d render|line art|concept art|ink drawing|sketch)\b",
    re.I,
)


def _merge(prompt: str, additions: tuple[str, ...]) -> str:
    parts = [part.strip() for part in prompt.split(",") if part.strip()]
    existing = {part.casefold().replace("_", " ") for part in parts}
    extra = [word for word in additions if word.casefold().replace("_", " ") not in existing]
    if extra and parts:
        parts[-1] = parts[-1].rstrip(".")
    parts.extend(extra)
    return ", ".join(parts)


def _tag_key(value: str) -> str:
    value = value.strip().casefold().replace("_", " ")
    return re.sub(r"^\((.+):[0-9.]+\)$", r"\1", value)


def automatic_negative(
    positive: str, checkpoint: str, style: str = "", manual: str = ""
) -> tuple[str, ...]:
    """Keep automatic exclusions separate from user text so edits never accumulate."""
    tags = {_tag_key(part) for part in positive.split(",")}
    if style in PRESETS:
        tags.difference_update(STYLE_WORDS)
        tags.add(style)
    existing = tags | {_tag_key(part) for part in manual.split(",")}
    result = list(NEGATIVE)
    if is_pony(checkpoint):
        result.extend(("score_4", "score_3", "score_2", "score_1"))
    elif is_animagine(checkpoint) or xl_tag_family(checkpoint):
        result.extend(("worst quality", "jpeg artifacts"))
    groups = (
        (
            {"portrait", "close up", "close-up", "face focus", "looking at viewer", "headshot"},
            ("distorted face", "misaligned eyes"),
        ),
        (
            {
                "full body",
                "standing",
                "walking",
                "running",
                "squatting",
                "jumping",
                "kneeling",
                "feet focus",
            },
            ("bad feet", "extra toes"),
        ),
        (
            {"hand focus", "hands up", "holding hands", "peace sign", "v sign", "open palm"},
            ("deformed hands", "extra hands"),
        ),
        (
            {
                "from behind",
                "from above",
                "from below",
                "foreshortening",
                "dynamic pose",
                "dutch angle",
            },
            ("broken perspective", "twisted limbs"),
        ),
        (
            {
                "2girls",
                "2boys",
                "couple",
                "group",
                "multiple girls",
                "multiple boys",
                "group photo",
                "group portrait",
                "two people",
                "three people",
                "four people",
                "five people",
                "six people",
                "threesome",
                "foursome",
                "group sex",
                "three women",
                "three men",
                "two women and one man",
                "two men and one woman",
                "two women and two men",
                "four women",
                "four men",
            },
            ("fused bodies", "merged faces"),
        ),
        (
            {"hand focus", "hands on hips", "open palms", "peace sign", "pointing"},
            ("fused fingers", "extra digits", "broken wrists"),
        ),
        (
            {"running", "jumping", "walking", "dynamic pose"},
            ("dislocated joints", "twisted ankles"),
        ),
        (
            {"portrait", "face focus", "close-up", "eye focus"},
            ("misaligned eyes", "deformed pupils"),
        ),
        ({"squatting", "kneeling", "sitting", "legs crossed"}, ("twisted knees", "fused legs")),
        (
            {"on all fours", "all fours", "doggystyle", "bent over"},
            ("broken spine", "disconnected limbs"),
        ),
        (
            {"arms up", "arms behind head", "holding hands", "interlocked fingers"},
            ("fused arms", "merged fingers"),
        ),
        (
            {
                "two people",
                "three people",
                "four people",
                "five people",
                "six people",
                "group sex",
                "threesome",
                "couple",
            },
            ("shared torso", "merged faces"),
        ),
        ({"wings", "angel wings", "demon wings", "bat wings"}, ("malformed wings",)),
        (
            {"landscape", "scenery", "cityscape", "architecture", "interior"},
            ("warped geometry", "distorted horizon"),
        ),
        ({"monochrome", "grayscale", "greyscale", "black and white"}, ("color bleed",)),
        ({"colored manga", "full color"}, ("unintentional grayscale",)),
    )
    if {"1girl", "1boy"} <= tags or any(
        re.fullmatch(r"[2-9]\d*(?:girls|boys|people)", t) for t in tags
    ):
        result.extend(("fused bodies", "merged faces", "shared torso"))
    if tags & {"hug", "hugging", "embrace", "holding hands", "dancing together"}:
        result.extend(("fused arms", "disconnected hands"))
    if tags & {"crossed arms", "arms behind back", "hands behind head", "arms up"}:
        result.extend(("dislocated shoulders", "extra elbows"))
    if tags & {"lying on side", "lying on back", "lying on stomach", "reclining"}:
        result.extend(("twisted torso", "disconnected limbs"))
    for triggers, exclusions in groups:
        if tags & triggers:
            result.extend(exclusions)
    return tuple(word for word in dict.fromkeys(result) if _tag_key(word) not in existing)


def apply_defaults(
    positive: str, negative: str, checkpoint: str, style: str = ""
) -> tuple[str, str]:
    style = style.strip()
    if style in PRESETS:
        positive = without_style(positive)
    style_tag = (
        (style,)
        if style and (style in PRESETS or not ART_STYLE.search(positive.replace("_", " ")))
        else ()
    )
    if style == "monochrome":
        style_tag = ("manga", "monochrome", "grayscale")
    elif style == "colored manga":
        style_tag = ("colored manga", "full color")
    if style == PRESETS[0] and is_pony(checkpoint):
        style_tag = ("source_anime",)
    anatomy = ("correct anatomy", "natural proportions")
    if is_pony(checkpoint):
        # Preserve the trained score prefix on manual prompts as well as generated ones.
        score_part = ", ".join(PONY_SCORES)
        remaining = ", ".join(
            tag.strip() for tag in positive.split(",") if tag.strip().casefold() not in PONY_SCORES
        )
        positive = f"{score_part}, {remaining}"
        quality = (*anatomy, "high quality")
    elif is_animagine(checkpoint):
        quality = ("masterpiece", "high score", "great score", *anatomy)
    elif is_noob_vpred(checkpoint):
        quality = ("masterpiece", "best quality", *anatomy)
    else:
        quality = ("high quality", *anatomy)
    additions = (*quality, *style_tag) if style in PRESETS[3:] else (*style_tag, *quality)
    return _merge(positive, additions), _merge(
        negative, automatic_negative(positive, checkpoint, style, negative)
    )
