import re
from dataclasses import dataclass

from app.schema import Prompt

PONY_CHECKPOINT = "ponyDiffusionV6XL.safetensors"
PONY_SCORES = ("score_9", "score_8_up", "score_7_up", "score_6_up", "score_5_up", "score_4_up")
ANIMAGINE_RATINGS = {"safe", "sensitive", "nsfw", "explicit"}
PONY_RATINGS = {"rating_safe", "rating_questionable", "rating_explicit"}
PONY_SOURCES = {"source_anime", "source_cartoon", "source_furry", "source_pony"}
PONY_CONTROL = re.compile(
    r"(?:score_\d(?:_up)?|rating_\w+|source_(?:anime|cartoon|furry|pony))", re.I
)
QUALITY_TAGS = {"masterpiece", "best quality", "high score", "great score"}
NUDITY_TAGS = {
    "nude",
    "naked",
    "nudity",
    "unclothed",
    "no clothing",
    "artistic nude",
    "artistic nudity",
    "fully nude",
    "fully naked",
    "completely nude",
    "completely naked",
}


@dataclass(frozen=True)
class PromptProfile:
    name: str
    instruction: str
    tag_count: int | None = None

    @property
    def positive_field(self) -> str:
        if self.tag_count is None:
            return "positive_prompt (one short English sentence)"
        return (
            f"visual_tags (a JSON array of at most {self.tag_count} short English tags, "
            "one visible feature per element, no commas inside an element)"
        )


def xl_tag_family(checkpoint: str) -> str:
    name = checkpoint.replace(chr(92), "/").rsplit("/", 1)[-1].casefold()
    if name.startswith("ill_") or "illustrious" in name:
        return "Illustrious XL"
    if "janku" in name or "noob" in name:
        return "NoobAI XL"
    return ""


def prompt_profile(checkpoint: str, tags: bool = False) -> PromptProfile:
    if is_pony(checkpoint):
        return PromptProfile(
            "Pony Diffusion V6 XL",
            "Start with the main subject, action and framing. For anime or cartoon style use "
            "source_anime or source_cartoon. Leave score and rating tags to the app.",
            20,
        )
    if is_anima(checkpoint):
        return PromptProfile(
            "Anima",
            "Describe the foreground, action and background in English. Use concise visual tags only when requested, otherwise write natural English.",
            20 if tags else None,
        )
    if is_animagine(checkpoint):
        return PromptProfile(
            "Animagine XL",
            "Use English Danbooru-style tags. "
            "Put subject and composition first. Avoid character identity guesses. "
            "For a fully unclothed adult figure study, use the separate tag nude. "
            "Leave quality and rating tags to the app.",
            20,
        )
    if is_noob_vpred(checkpoint):
        return PromptProfile(
            "JANKUN V-Pred (NoobAI XL)" if is_jankun(checkpoint) else "NoobAI XL V-Pred",
            "Use short Danbooru-style tags for subject, action, framing and visible setting. "
            "Keep artist names and embeddings out unless provided. Leave quality tags to the app.",
            20,
        )
    if is_hd(checkpoint):
        return PromptProfile(
            "Hentai Diffusion (SD 1.x)",
            "Use a compact list of direct visual tags for the subject, pose, clothing and setting. "
            "Put the most important details first. Omit checkpoint-specific score, source and rating tags.",
            12,
        )
    if xl_tag_family(checkpoint):
        return PromptProfile(
            xl_tag_family(checkpoint),
            "Use concise English Danbooru tags, subject count and names first, then visible attributes, pose, framing and setting. No Pony score or source tags.",
            24,
        )
    name = "Stable Diffusion (generic)"
    if is_sdxl_base(checkpoint):
        name = "SDXL Base"
    elif checkpoint.casefold().startswith("sdxl_"):
        name = "SDXL"
    return PromptProfile(
        name,
        "Describe the main subject and composition. Use plain visual words and omit "
        "checkpoint-specific rating, score and source tags.",
        16 if tags else None,
    )


def is_pony(checkpoint: str) -> bool:
    name = checkpoint.replace("\\", "/").rsplit("/", 1)[-1].casefold()
    return re.sub(r"[^a-z0-9]", "", name).startswith("ponydiffusionv6xl")


_local_families: dict[str, str] = {}


def set_local_families(families: dict[str, str]):
    global _local_families
    _local_families = dict(families)


def is_anima(checkpoint: str) -> bool:
    if family := _local_families.get(checkpoint):
        return family == "Anima"
    name = checkpoint.replace(chr(92), "/").rsplit("/", 1)[-1].casefold()
    return bool(re.search(r"(?:^|[^a-z])anima(?:$|[^a-z0-9]|(?:base)?(?:2|29)b)", name))


def is_animagine(checkpoint: str) -> bool:
    return "animagine" in checkpoint.replace("\\", "/").rsplit("/", 1)[-1].casefold()


def is_jankun(checkpoint: str) -> bool:
    return bool(
        re.search(r"jankun.*v[ _-]?pred", checkpoint.replace("\\", "/").rsplit("/", 1)[-1], re.I)
    )


def is_noob_vpred(checkpoint: str) -> bool:
    name = checkpoint.replace(chr(92), "/").rsplit("/", 1)[-1]
    return is_jankun(name) or bool(re.search(r"noob[ _.-]*ai.*v[ _.-]*pred", name, re.I))


def is_hd(checkpoint: str) -> bool:
    name = checkpoint.replace("\\", "/").rsplit("/", 1)[-1].casefold()
    return name.startswith("hentai-diffusion") or bool(
        re.fullmatch(r"hd-(16|17|18|19)\.(ckpt|safetensors)", name)
    )


def is_sdxl_base(checkpoint: str) -> bool:
    name = checkpoint.replace("\\", "/").rsplit("/", 1)[-1].casefold()
    return bool(re.match(r"^(sd[_ -]?xl|stable[_ -]?diffusion[_ -]?xl)[_ -]+base", name))


# Match distinctive release names even when the owner adds a local prefix.
# Values: steps, guidance, sampler, noise schedule, orientation.
RENDER_DEFAULTS = {
    "animagine-xl-4.0-opt": (28, 5.0, "euler_ancestral", "normal", "portrait"),
    "pornmaster-base-v1-bf16": (32, 4.0, "er_sde", "simple", "portrait"),
    "truehentai-v2": (32, 4.5, "euler_ancestral", "simple", "portrait"),
    "rinfanime7030": (30, 4.0, "er_sde", "simple", "portrait"),
    "fn-moment-v5": (34, 4.0, "er_sde", "simple", "landscape"),
    "silvermoonmix-v2.3-int8": (24, 3.0, "euler_ancestral", "simple", "portrait"),
    "terra rising unity 3.0 turbo": (12, 2.5, "euler_ancestral", "normal", "landscape"),
    "novafurryamv7029b": (32, 4.0, "er_sde", "simple", "square"),
    "pornmaster-v5-vae": (28, 5.0, "euler_ancestral", "normal", "portrait"),
    "unholydesiremix-v9": (30, 5.0, "dpmpp_2m", "karras", "portrait"),
    "novafurryilv18a": (28, 5.5, "euler_ancestral", "normal", "square"),
    "noobai-xl-vpred-v1.0": (30, 4.5, "euler", "sgm_uniform", "portrait"),
    "perfectrsbmixnaiv2.1.1": (28, 5.0, "euler_ancestral", "normal", "portrait"),
    "janku v7.777": (28, 4.0, "euler", "normal", "portrait"),
    "jankun v-pred fixed": (30, 4.5, "euler", "sgm_uniform", "portrait"),
    "furrydreamsv4": (28, 5.5, "dpmpp_2m", "karras", "square"),
}


def release_profile(checkpoint: str):
    filename = checkpoint.replace(chr(92), "/").rsplit("/", 1)[-1].casefold()
    return next((preset for key, preset in RENDER_DEFAULTS.items() if key in filename), None)


def generation_preset(checkpoint: str) -> dict[str, int | float | str]:
    if profile := release_profile(checkpoint):
        steps, cfg, sampler, scheduler, orientation = profile
        width, height = {"portrait": (832, 1216), "landscape": (1216, 832), "square": (1024, 1024)}[
            orientation
        ]
        return dict(
            width=width,
            height=height,
            steps=steps,
            cfg=cfg,
            sampler=sampler,
            scheduler=scheduler,
            vae="",
        )
    if is_noob_vpred(checkpoint):
        return {
            "width": 832,
            "height": 1216,
            "steps": 30,
            "cfg": 5 if is_jankun(checkpoint) else 4.5,
            "sampler": "euler",
            "scheduler": "sgm_uniform",
            "vae": "",
        }
    if is_hd(checkpoint):
        return {
            "width": 512,
            "height": 512,
            "steps": 24,
            "cfg": 7,
            "sampler": "euler",
            "scheduler": "normal",
            "vae": "",
        }
    if is_anima(checkpoint):
        turbo = "turbo" in checkpoint.casefold()
        return dict(
            width=832,
            height=1216,
            steps=12 if turbo else 30,
            cfg=2.0 if turbo else 4.0,
            sampler="euler" if turbo else "er_sde",
            scheduler="simple",
            vae="",
        )
    if xl_tag_family(checkpoint):
        return dict(
            width=832,
            height=1216,
            steps=28,
            cfg=5.5,
            sampler="euler_ancestral",
            scheduler="normal",
            vae="",
        )
    if is_pony(checkpoint) or is_animagine(checkpoint) or is_sdxl_base(checkpoint):
        return {
            "width": 832,
            "height": 1216,
            "steps": 28,
            "cfg": 5.5,
            "sampler": "dpmpp_2m",
            "scheduler": "karras",
            "vae": "",
        }
    return {}


def explicit_rating(prompt: str, checkpoint: str) -> str:
    if is_pony(checkpoint):
        ratings = PONY_RATINGS
        rating = "rating_explicit"
    elif is_animagine(checkpoint):
        ratings = ANIMAGINE_RATINGS
        rating = "explicit"
    else:
        return prompt
    tags = [
        tag.strip()
        for tag in prompt.split(",")
        if tag.strip() and tag.strip().casefold() not in ratings
    ]
    return ", ".join([*tags, rating])


def format_prompt[T: Prompt](prompt: T, checkpoint: str, adult_art: bool) -> T:
    original = [part.strip() for part in prompt.positive_prompt.split(",") if part.strip()]
    tags = [tag for tag in original if not PONY_CONTROL.fullmatch(tag)]
    if is_pony(checkpoint):
        tags = [tag for tag in tags if tag.casefold() not in ANIMAGINE_RATINGS | QUALITY_TAGS]
        source = [tag for tag in original if tag.casefold() in PONY_SOURCES]
        if not source and "anime" in prompt.style.casefold():
            source = ["source_anime"]
        if tags:
            rating = () if adult_art else ("rating_safe",)
            tags[:0] = [*PONY_SCORES, *rating, *dict.fromkeys(source)]
    if is_animagine(checkpoint):
        nude = adult_art and any(tag.casefold() in NUDITY_TAGS for tag in tags)
        tags = [
            tag
            for tag in tags
            if tag.casefold() not in ANIMAGINE_RATINGS | NUDITY_TAGS | QUALITY_TAGS
        ]
        if nude:
            tags[:1] = [*tags[:1], "nsfw", "nude"]
        elif tags and not adult_art:
            tags[:1] = [*tags[:1], "safe"]
        if tags:
            tags.extend(("masterpiece", "high score", "great score"))
    if is_noob_vpred(checkpoint) or is_hd(checkpoint):
        tags = [tag for tag in tags if tag.casefold() not in QUALITY_TAGS | ANIMAGINE_RATINGS]
        if tags and is_noob_vpred(checkpoint):
            tags[:0] = ["masterpiece", "best quality"]
            if not adult_art:
                tags.insert(2, "safe")
    if not tags:
        raise ValueError("Модель вернула только служебные теги. Добавьте описание сцены.")
    if tags == original:
        return prompt
    return prompt.model_copy(update={"positive_prompt": ", ".join(tags)})
