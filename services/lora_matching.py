import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PurePosixPath

from app.config import Settings
from app.prompt_profiles import is_anima, is_animagine, is_hd, is_jankun, is_pony, is_sdxl_base
from app.schema import Lora
from services.characters import normalize_names, recognized_names

FAMILIES = {
    "anima": r"anima(?:base\d+)?",
    "illustrious": r"(?:illustrious(?:[ _.-]*xl)?|ilxl|illu|il)",
    "pony": r"pdxl|pony(?:[ _.-]*v6(?:[ _.-]*xl)?)?",
    "animagine": r"animagine(?:[ _.-]*xl)?",
    "noobai": r"(?:noob(?:[ _.-]*ai)?(?:[ _.-]*xl)?|nai-xl|jankun?)",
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

# Training checkpoint identifiers from ss_new_sd_model_hash, independent of file names.
TRAINING_BASES = {
    "67ab2fd8ec439a89b3fedb15cc65f54336af163c7eb5e4f2acc98f090a29b0b3": "pony",
    "3e15ba00387db678ab4a099f75771c4f5ac67fda9e7100a01d263eaf30145aa9": "illustrious",
    "2aa7599554222ee3fb1ba8fbd981babd140b39cbae0e49e6914f286faee18f92": "illustrious",
    "2337449913e911cb3130558a9662527393afb05acea76ca6bc701a310605e6f6": "illustrious",
}


@dataclass(frozen=True)
class Rule:
    name: str
    family: str
    aliases: tuple[str, ...]
    trigger: str = ""
    checkpoints: tuple[str, ...] = ()
    source: str = "Имя файла"
    suggestions: tuple[str, ...] = ()
    topic: str = ""

    def display_name(self) -> str:
        stem = PurePosixPath(self.name.replace(chr(92), "/")).stem
        subject = next(
            (alias for alias in self.aliases if alias and words(alias) != words(stem)), stem
        )
        family = {
            "sdxl": "SDXL",
            "sd15": "SD1.5",
            "illustrious": "Illustrious",
            "noobai": "NoobAI",
            "pony": "Pony",
            "anima": "Anima",
            "animagine": "Animagine",
        }.get(self.family, self.family or "не определено")
        return f"{subject}_{family}"

    def compatible(self, checkpoint: str) -> bool:
        if not checkpoint:
            return False
        key = checkpoint.replace(chr(92), "/").casefold()
        if self.checkpoints:
            return key in self.checkpoints and (
                not self.family or self.family == checkpoint_family(checkpoint)
            )
        return bool(self.family and self.family == checkpoint_family(checkpoint))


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
    prefix = PurePosixPath(name.replace(chr(92), "/")).name.partition("_")[0].upper()
    if prefix in {"NOOB", "ILL"} and "_" in name:
        return {"NOOB": "noobai", "ILL": "illustrious"}[prefix]
    for matches, family in (
        (is_pony, "pony"),
        (is_animagine, "animagine"),
        (is_anima, "anima"),
        (is_jankun, "noobai"),
        (is_hd, "sd15"),
        (is_sdxl_base, "sdxl"),
    ):
        if matches(name):
            return family
    return filename_family(PurePosixPath(name.replace("\\", "/")).stem)


def tensor_family(header):
    if not isinstance(header, dict):
        return ""
    if any(
        key.startswith(
            (
                "first_stage_model.decoder.",
                "conditioner.embedders.",
                "net.blocks.",
                "model.diffusion_model.blocks.",
            )
        )
        and key.endswith((".weight", ".weight_scale"))
        and ".lora_" not in key
        for key in header
    ):
        return "checkpoint"
    block = "lora_unet_blocks_0_"
    if any(key.startswith("lora_unet_blocks_") and "_self_attn_v_proj." in key for key in header):

        def dims(suffix):
            value = header.get(block + suffix)
            return value.get("shape") if isinstance(value, dict) else None

        down = dims("mlp_layer1.lora_down.weight")
        up = dims("mlp_layer1.lora_up.weight")
        if (
            isinstance(down, list)
            and isinstance(up, list)
            and down[-1:] == [2048]
            and up[:1] == [8192]
        ):
            return "anima"
        if dims("cross_attn_k_proj.lokr_w1") == [8, 8] and dims("cross_attn_k_proj.lokr_w2") == [
            256,
            128,
        ]:
            return "anima"
    for key, value in header.items():
        if not isinstance(value, dict):
            continue
        shape = value.get("shape")
        if not isinstance(shape, list) or len(shape) != 2:
            continue
        if key.endswith("attn2_to_k.lora_down.weight"):
            if shape[-1] == 768:
                return "sd15"
            if shape[-1] == 2048:
                return "sdxl"
        if (
            key.endswith(("cross_attn_k_proj.lora_down.weight", "cross_attn.k_proj.lora_A.weight"))
            and shape[-1] == 1024
        ):
            return "anima"
    return ""


def suggested_tags(metadata):
    try:
        counts = Counter()
        groups = json.loads(metadata.get("ss_tag_frequency", "{}"))
        if isinstance(groups, dict):
            for values in groups.values():
                if isinstance(values, dict):
                    for tag, count in values.items():
                        if (
                            isinstance(count, int)
                            and count > 0
                            and 2 < len(tag) < 65
                            and words(tag) not in GENERIC
                        ):
                            counts[tag] += count
        return tuple(tag for tag, _ in counts.most_common(6))
    except (ValueError, TypeError, RecursionError):
        return ()


def file_signature(path):
    try:
        stat = path.stat()
        return stat.st_mtime_ns, stat.st_size
    except OSError:
        return None


@lru_cache(maxsize=1024)
def cached_metadata(model, family, fallback, signature):
    return metadata_rule(model, family, fallback)


@lru_cache(maxsize=64)
def architecture(path, signature):
    if not signature or path.suffix.lower() != ".safetensors":
        return ""
    try:
        with path.open("rb") as stream:
            size = int.from_bytes(stream.read(8), "little")
            if not 0 < size <= 16 * 1024**2:
                return ""
            header = json.loads(stream.read(size))
        for key, tensor in header.items():
            if key.endswith("blocks.0.adaln_modulation_cross_attn.1.weight"):
                return (
                    "Anima"
                    if any(
                        k.endswith("llm_adapter.blocks.0.cross_attn.k_proj.weight") for k in header
                    )
                    else "Cosmos"
                )
            if key.endswith("attn2.to_k.weight") and tensor.get("shape"):
                return {768: "SD 1.x", 1024: "SD 2.x", 2048: "SDXL", 1280: "SDXL Refiner"}.get(
                    tensor["shape"][-1], ""
                )
            if key.endswith("double_blocks.0.img_attn.qkv.weight"):
                return "FLUX"
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, KeyError):
        pass
    return ""


@lru_cache(maxsize=256)
def sampled_id(path, signature):
    from hashlib import sha256

    size = signature[1]
    digest = sha256(str(size).encode())
    with path.open("rb") as stream:
        for offset in sorted({0, size // 4, size // 2, 3 * size // 4, max(0, size - 65536)}):
            stream.seek(offset)
            digest.update(stream.read(65536))
    return digest.hexdigest()


def checkpoint_ids(root, names):
    ids = {}
    if root:
        for name in dict.fromkeys(names):
            path = Path(name)
            if path.anchor or ".." in path.parts:
                continue
            for folder in ("checkpoints", "diffusion_models"):
                model = root / folder / path
                if signature := file_signature(model):
                    try:
                        ids[name] = sampled_id(model, signature)
                    except OSError:
                        pass
                    break
    return ids


def checkpoint_families(root, names):
    families = {}
    if root:
        for name in dict.fromkeys(names):
            path = Path(name)
            if path.anchor or ".." in path.parts or path.suffix.lower() != ".safetensors":
                continue
            for folder in ("checkpoints", "diffusion_models"):
                model = root / folder / path
                if signature := file_signature(model):
                    family = architecture(model, signature)
                    if family:
                        families[name] = family
                    break
    return families


def metadata_rule(model: Path, family: str, fallback: str) -> Rule:
    metadata = {}
    tensor = ""
    if model.suffix.lower() == ".safetensors":
        try:
            with model.open("rb") as stream:
                size = int.from_bytes(stream.read(8), "little")
                if 0 < size <= 4_194_304:
                    header = json.loads(stream.read(size))
                    tensor = tensor_family(header)
                    if isinstance(header, dict) and isinstance(header.get("__metadata__"), dict):
                        metadata = header["__metadata__"]
        except (OSError, ValueError, RecursionError):
            pass
    info = {}
    for suffix in (".civitai.info", ".json"):
        try:
            with model.with_suffix(suffix).open("rb") as stream:
                item = json.loads(stream.read(262144))
            if isinstance(item, dict) and ("trainedWords" in item or "baseModel" in item):
                info = item
                break
        except (OSError, ValueError, RecursionError):
            continue
    base = str(info.get("baseModel") or metadata.get("ss_sd_model_name") or "")
    architecture = str(
        metadata.get("ss_base_model_version") or metadata.get("modelspec.architecture") or ""
    ).lower()
    if tensor == "checkpoint":
        return Rule(model.name, "checkpoint", (), source="Полная модель")
    digest = str(metadata.get("ss_new_sd_model_hash", "")).lower()
    detected = TRAINING_BASES.get(digest) or checkpoint_family(base)
    if base.casefold().endswith("/67ab2f"):
        detected = "pony"
    if "illustrious" in base.casefold():
        detected = "illustrious"
    if "anima" in architecture and "animagine" not in architecture:
        detected = "anima"
    if "krea" in architecture:
        detected = "unsupported"
    if re.search(
        r"flux|sd3|sd 3|stable-diffusion-v[23]|sd_v2|sd 2\.", base.lower() + " " + architecture
    ):
        detected = "unsupported"
    elif "pony" in base.casefold():
        detected = "pony"
    if "sdxl" in architecture or "stable-diffusion-xl" in architecture:
        detected = detected or "sdxl"
    if "sd_v1" in architecture or "stable-diffusion-v1" in architecture:
        detected = "sd15"
    if tensor in {"sd15", "anima"}:
        detected = tensor
    if not detected:
        detected = tensor
    if detected and (
        detected != "sdxl" or family not in {"pony", "animagine", "noobai", "illustrious"}
    ):
        family = detected
    triggers = (
        info.get("trainedWords")
        or metadata.get("modelspec.trigger_phrase")
        or metadata.get("activation text")
        or metadata.get("ss_trigger_words")
        or []
    )
    if isinstance(triggers, str):
        triggers = triggers.split(",")
    if not isinstance(triggers, list):
        triggers = []
    tags = tuple(
        t.strip() for t in triggers[:24] if isinstance(t, str) and 0 < len(t.strip()) <= 120
    )
    source = "Метаданные" if detected or tags else "Имя файла"
    if digest in TRAINING_BASES:
        source = "Хеш базы обучения"
    elif tensor and tensor == detected:
        source = "Структура весов"
    output = metadata.get("ss_output_name")
    aliases = (fallback, *tags)
    if isinstance(output, str) and 2 < len(output) < 100 and not output.isnumeric():
        aliases = (*aliases, output)
    return Rule(
        model.name,
        family,
        aliases,
        tags[0] if tags else "",
        source=source,
        suggestions=suggested_tags(metadata),
    )


WARCRAFT_RACES = {
    "draenei-wc-richy-v1_ixl": (
        "drnei",
        ("draenei", "дренеи", "дреней", "дренейка", "дренеев", "дренейку"),
    ),
    "nightelf-wc-richy-v1_ixl": (
        "nghtelf",
        (
            "night elf",
            "ночные эльфы",
            "ночной эльф",
            "ночная эльфийка",
            "ночную эльфийку",
            "ночных эльфов",
            "кальдорай",
            "night elves",
        ),
    ),
    "bloodelf-wc-richy-v1_ixl": (
        "bldelf",
        (
            "blood elf",
            "кровавые эльфы",
            "кровавый эльф",
            "кровавая эльфийка",
            "кровавую эльфийку",
            "кровавых эльфов",
            "эльф крови",
            "эльфийка крови",
            "эльфы крови",
            "синдорай",
            "blood elves",
        ),
    ),
}


def read_rule(name: str, roots: tuple[Path, ...]) -> Rule:
    relative = PurePosixPath(name.replace("\\", "/"))
    stem = relative.stem
    family = filename_family(stem)
    remainder = FAMILY_MARKER.sub(" ", stem)
    remainder = re.sub(
        r"(?<![^\W_])(?:step|v)?\d+(?:[._-]\d+)*(?![^\W_])", " ", remainder, flags=re.I
    )
    fallback = " ".join(
        word for word in words(remainder).split() if word not in GENERIC and not word.isdecimal()
    )
    if relative.is_absolute() or ".." in relative.parts or ":" in name:
        return Rule(name, "", ())
    rule = Rule(name, family, (fallback,))
    for root in roots:
        model = root.joinpath(*relative.parts)
        if not model.is_file():
            continue
        from dataclasses import replace

        rule = replace(
            cached_metadata(
                model,
                family,
                fallback,
                tuple(
                    file_signature(f)
                    for f in (model, model.with_suffix(".json"), model.with_suffix(".civitai.info"))
                ),
            ),
            name=name,
        )
        if rule.family == "checkpoint":
            return rule
        if stem.casefold() in WARCRAFT_RACES and rule.family == "illustrious":
            trigger, aliases = WARCRAFT_RACES[stem.casefold()]
            rule = replace(rule, aliases=aliases + rule.aliases, trigger=trigger, topic="race")
        try:
            with model.with_suffix(".studio.json").open("rb") as stream:
                raw = stream.read(8193)
            if len(raw) > 8192:
                break
            data = json.loads(raw)
        except (OSError, ValueError, RecursionError):
            break
        if not isinstance(data, dict):
            break
        configured = data.get("base", rule.family)
        family = configured if isinstance(configured, str) and configured in FAMILIES else ""
        aliases = data.get("aliases", [])
        if not isinstance(aliases, list):
            aliases = []
        aliases = tuple(
            value.strip()
            for value in aliases[:24]
            if isinstance(value, str) and 0 < len(value) <= 120
        )
        trigger = data.get("trigger", rule.trigger)
        trigger = trigger.strip() if isinstance(trigger, str) and len(trigger) <= 120 else ""
        allowed = data.get("checkpoints", [])
        if (
            not isinstance(allowed, list)
            or any(not isinstance(x, str) or not x.strip() for x in allowed)
            or (configured and not family)
        ):
            return Rule(name, "invalid", ())
        checkpoints = tuple(
            value.replace(chr(92), "/").casefold() for value in allowed if isinstance(value, str)
        )
        topic = data.get("topic", "")
        return Rule(
            name,
            family,
            aliases or rule.aliases,
            trigger,
            checkpoints,
            "Правило Studio",
            topic=words(topic)[:60] if isinstance(topic, str) else "",
        )
    return rule


def load_rules(settings: Settings, names: list[str]) -> list[Rule]:
    roots = (
        settings.comfy_models / "loras" if settings.comfy_models else None,
        settings.comfy_lora_dir,
        settings.comfy_dir / "ComfyUI" / "models" / "loras" if settings.comfy_dir else None,
    )
    directories = tuple(dict.fromkeys(root for root in roots if root is not None))
    return [read_rule(name, directories) for name in dict.fromkeys(names)]


AUTO_LIMIT = 3
TOPICS = {
    "character": "character персонаж cosplay",
    "clothing": "outfit dress clothes clothing lingerie costume uniform hoodie одежда платье белье",
    "lighting": "lighting sunlight sunset shadows light flash neon свет освещение закат",
    "background": "background room interior bedroom scenery environment city landscape фон комната спальня",
    "detail": "detail detailer slider enhance anatomy eyes hands детализация руки глаза",
    "style": "style artist watercolor sketch manga realistic illustration rendering стиль манга",
    "pose": "pose position sitting squatting kneeling allfours standing doggystyle cowgirl sex поза",
}


@lru_cache(maxsize=2048)
@lru_cache(maxsize=2048)
def topic_for(rule):
    if rule.topic:
        return rule.topic
    if recognized_names(rule.name) or any(recognized_names(a) for a in rule.aliases):
        return "character"
    tokens = set(words(rule.name).split())
    return next(
        (topic for topic, keys in TOPICS.items() if tokens.intersection(keys.split())), "other"
    )


def match_loras(
    rules: list[Rule],
    checkpoint: str,
    positive: str,
    description: str,
    configured: list[Lora],
    excluded: set[str],
) -> list[Match]:
    if not checkpoint:
        return []
    manual = {lora.name: lora for lora in configured}
    topics = {r.name: topic_for(r) for r in rules if r.compatible(checkpoint)}
    occupied = {topics[item.name] for item in configured if item.enabled and item.name in topics}
    sources = tuple(words(t) + " " + words(normalize_names(t)) for t in (positive, description))
    candidates = []
    for rule in rules:
        if not rule.compatible(checkpoint) or rule.name in excluded:
            continue
        lora = manual.get(rule.name, Lora(name=rule.name, enabled=False))
        if lora.enabled:
            continue
        names = recognized_names(rule.name)
        phrases = (
            alias.strip()
            for alias in (
                *names,
                *rule.aliases,
                *lora.tags.split(","),
                lora.trigger or rule.trigger,
            )
        )
        hits = []
        for alias in phrases:
            phrase = words(alias)
            if len(phrase) < 3 or phrase in GENERIC or phrase.isdecimal():
                continue
            for index, source in enumerate(sources):
                if contains(source, phrase) and not any(
                    contains(source, prefix + phrase)
                    for prefix in ("без ", "не ", "no ", "without ")
                ):
                    hits.append(((len(phrase.split()), 1 - index, len(phrase)), phrase, alias))
                    break
        if hits:
            score, phrase, alias = max(hits)
            candidates.append(
                (
                    score,
                    phrase,
                    Match(
                        lora.model_copy(update={"enabled": True}),
                        alias,
                        lora.trigger or rule.trigger,
                    ),
                )
            )
    candidates.sort(key=lambda item: item[0], reverse=True)
    chosen = []
    for _, phrase, match in candidates:
        topic = topics[match.lora.name]
        if topic in occupied or any(
            contains(previous, phrase) or contains(phrase, previous) for previous, _ in chosen
        ):
            continue
        occupied.add(topic)
        strength = {
            "character": 0.8,
            "style": 0.55,
            "lighting": 0.45,
            "detail": 0.4,
            "background": 0.45,
            "pose": 0.65,
            "clothing": 0.60,
        }.get(topic, 0.7)
        changes = {
            key: strength
            for key in ("strength_model", "strength_clip")
            if getattr(match.lora, key) == 1
        }
        chosen.append(
            (phrase, Match(match.lora.model_copy(update=changes), match.alias, match.trigger))
        )
        if len(chosen) >= AUTO_LIMIT:
            break
    factor = {1: 1, 2: 0.9, 3: 0.8}.get(len(chosen), 1)
    # Reserve room for manual adapters without changing their user-set weights.
    for attr in ("strength_model", "strength_clip"):
        manual_load = sum(abs(getattr(adapter, attr)) for adapter in configured if adapter.enabled)
        auto_load = sum(abs(getattr(m.lora, attr)) for _, m in chosen)
        if auto_load:
            factor = min(factor, max(0.35, (1.8 - manual_load) / auto_load))
    return [
        Match(
            m.lora.model_copy(
                update={
                    "strength_model": round(m.lora.strength_model * factor, 3),
                    "strength_clip": round(m.lora.strength_clip * factor, 3),
                }
            ),
            m.alias,
            m.trigger,
        )
        for _, m in chosen
    ]


def apply_matches(positive: str, matches: list[Match]) -> str:
    for match in matches:
        if (
            match.trigger
            and words(match.trigger)
            and not contains(words(positive), words(match.trigger))
        ):
            positive = f"{match.trigger}, {positive}"
    return positive
