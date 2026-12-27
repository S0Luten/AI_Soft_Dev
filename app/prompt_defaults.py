import re

from app.prompt_profiles import PONY_SCORES, is_animagine, is_jankun, is_pony

DEFAULT_STYLE = "anime illustration"
NEGATIVE = (
    "worst quality",
    "low quality",
    "bad anatomy",
    "bad hands",
    "extra fingers",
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
    style_tag = (
        (style.strip() or DEFAULT_STYLE,)
        if not ART_STYLE.search(positive.replace("_", " "))
        else ()
    )
    anatomy = ("correct anatomy", "natural proportions")
    if is_pony(checkpoint):
        # Preserve the trained score prefix on manual prompts as well as generated ones.
        score_part = ", ".join(PONY_SCORES)
        remaining = ", ".join(
            tag.strip() for tag in positive.split(",") if tag.strip().casefold() not in PONY_SCORES
        )
        positive = f"{score_part}, {remaining}"
        quality = anatomy
    elif is_animagine(checkpoint):
        quality = ("masterpiece", "high score", "great score", *anatomy)
    elif is_jankun(checkpoint):
        quality = ("masterpiece", "best quality", *anatomy)
    else:
        quality = ("high quality", *anatomy)
    return _merge(positive, (*style_tag, *quality)), _merge(negative, NEGATIVE)
