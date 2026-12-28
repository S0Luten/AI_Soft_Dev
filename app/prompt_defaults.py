import re

from app.prompt_profiles import PONY_SCORES, is_animagine, is_noob_vpred, is_pony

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
    return _merge(positive, additions), _merge(negative, NEGATIVE)
