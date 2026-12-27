import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.config import Settings
from app.prompt_profiles import is_animagine, is_hd, is_jankun, is_pony, is_sdxl_base
from app.schema import Lora

FAMILIES = {
    "pony": r"pony(?:[ _.-]*v6(?:[ _.-]*xl)?)?",
    "animagine": r"animagine(?:[ _.-]*xl)?",
    "noobai": r"noob[ _.-]*ai(?:[ _.-]*xl)?",
    "sd15": r"sd[ _.-]*1[ _.-]*5",
    "sdxl": r"sd[ _.-]*xl",
}
FAMILY_MARKER = re.compile(
    r"(?<![^\W_])(?:"
    + "|".join(f"(?P<{key}>{pattern})" for key, pattern in FAMILIES.items())
    + r")(?![^\W_])",
    re.IGNORECASE,
)
GENERIC = {"anime", "art", "lora", "model", "style", "character", "xl", "v"}
MAX_AUTO = 2


@dataclass(frozen=True)
class Rule:
    name: str
    family: str
    aliases: tuple[str, ...]
    trigger: str = ""


@dataclass(frozen=True)
class Match:
    lora: Lora
    alias: str
    trigger: str


def words(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold().replace("ё", "е")
    return " ".join(re.findall(r"[^\W_]+", text))


def contains(text: str, phrase: str) -> bool:
    return f" {phrase} " in f" {text} "


def filename_family(stem: str) -> str:
    markers = {match.lastgroup for match in FAMILY_MARKER.finditer(stem) if match.lastgroup}
    families = markers - {"sdxl"} or markers
    return next(iter(families)) if len(families) == 1 else ""


def checkpoint_family(name: str) -> str:
    for matches, family in (
        (is_pony, "pony"),
        (is_animagine, "animagine"),
        (is_jankun, "noobai"),
        (is_hd, "sd15"),
        (is_sdxl_base, "sdxl"),
    ):
        if matches(name):
            return family
    return filename_family(PurePosixPath(name.replace("\\", "/")).stem)


def read_rule(name: str, roots: tuple[Path, ...]) -> Rule:
    relative = PurePosixPath(name.replace("\\", "/"))
    stem = relative.stem
    family = filename_family(stem)
    remainder = FAMILY_MARKER.sub(" ", stem)
    remainder = re.sub(r"(?<![^\W_])v\d+(?:[._-]\d+)*(?![^\W_])", " ", remainder, flags=re.I)
    fallback = " ".join(
        word for word in words(remainder).split() if word not in GENERIC and not word.isdecimal()
    )
    if relative.is_absolute() or ".." in relative.parts or ":" in name:
        return Rule(name, "", ())
    # Read only a small optional text file beside the model, never deserialize model weights.
    for root in roots:
        model = root.joinpath(*relative.parts)
        if not model.is_file():
            continue
        try:
            with model.with_suffix(".studio.json").open("rb") as stream:
                raw = stream.read(8193)
            if len(raw) > 8192:
                break
            data = json.loads(raw)
        except (OSError, ValueError):
            break
        if not isinstance(data, dict):
            break
        configured = data.get("base", family)
        family = configured if isinstance(configured, str) and configured in FAMILIES else ""
        aliases = data.get("aliases", [])
        if not isinstance(aliases, list):
            aliases = []
        aliases = tuple(
            value.strip()
            for value in aliases[:24]
            if isinstance(value, str) and 0 < len(value) <= 120
        )
        trigger = data.get("trigger", "")
        trigger = trigger.strip() if isinstance(trigger, str) and len(trigger) <= 120 else ""
        return Rule(name, family, aliases or (fallback,), trigger)
    return Rule(name, family, (fallback,))


def load_rules(settings: Settings, names: list[str]) -> list[Rule]:
    roots = (
        settings.comfy_models / "loras" if settings.comfy_models else None,
        settings.comfy_lora_dir,
        settings.comfy_dir / "ComfyUI" / "models" / "loras" if settings.comfy_dir else None,
    )
    directories = tuple(dict.fromkeys(root for root in roots if root is not None))
    return [read_rule(name, directories) for name in dict.fromkeys(names)]


def match_loras(
    rules: list[Rule],
    checkpoint: str,
    positive: str,
    description: str,
    configured: list[Lora],
    excluded: set[str],
) -> list[Match]:
    family = checkpoint_family(checkpoint)
    if not family:
        return []
    manual = {lora.name: lora for lora in configured}
    sources = words(positive), words(description)
    candidates = []
    for rule in rules:
        if rule.family != family or rule.name in excluded:
            continue
        lora = manual.get(rule.name, Lora(name=rule.name, enabled=False))
        if lora.enabled:
            continue
        phrases = (alias.strip() for alias in (*rule.aliases, *lora.tags.split(","), rule.trigger))
        hits = []
        for alias in phrases:
            phrase = words(alias)
            if len(phrase) < 3 or phrase in GENERIC or phrase.isdecimal():
                continue
            for index, source in enumerate(sources):
                if contains(source, phrase):
                    hits.append(((len(phrase.split()), 1 - index, len(phrase)), phrase, alias))
                    break
        if hits:
            score, phrase, alias = max(hits)
            candidates.append(
                (
                    score,
                    phrase,
                    Match(lora.model_copy(update={"enabled": True}), alias, rule.trigger),
                )
            )
    # Skip ambiguous variants that match the same phrase with the same confidence.
    duplicates = Counter((score, phrase) for score, phrase, _ in candidates)
    candidates.sort(key=lambda item: item[0], reverse=True)
    selected = []
    for score, phrase, match in candidates:
        if duplicates[score, phrase] != 1:
            continue
        if any(
            contains(previous, phrase) or contains(phrase, previous) for previous, _ in selected
        ):
            continue
        selected.append((phrase, match))
        if len(selected) == MAX_AUTO:
            break
    return [match for _, match in selected]


def apply_matches(positive: str, matches: list[Match]) -> str:
    for match in matches:
        if (
            match.trigger
            and words(match.trigger)
            and not contains(words(positive), words(match.trigger))
        ):
            positive = f"{match.trigger}, {positive}"
    return positive
