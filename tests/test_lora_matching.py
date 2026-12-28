import asyncio
import json

from PySide6.QtWidgets import QStackedWidget

from app.config import workspace_defaults
from app.schema import Lora
from services.lora_matching import Rule, apply_matches, load_rules, match_loras
from ui.main_window import Window
from ui.react_window import StudioBridge

PONY = "ponyDiffusionV6XL.safetensors"


def test_matches_whole_aliases_for_the_selected_family():
    rules = [
        Rule("mei-pony.safetensors", "pony", ("Mei", "Мэй"), "mei_ow"),
        Rule("mei-xl.safetensors", "sdxl", ("Mei", "Мэй")),
        Rule("snow.safetensors", "", ("snow",)),
        Rule("landscape-pony.safetensors", "pony", ("snowy mountains",)),
    ]
    configured = [
        Lora(name="mei-pony.safetensors", enabled=False, strength_model=0.55),
        Lora(name="landscape-pony.safetensors"),
    ]
    assert not match_loras(rules, PONY, "Meiji", "snow", configured, set())
    assert not match_loras(rules, PONY, "Mei", "Мэй", configured, {"mei-pony.safetensors"})
    matches = match_loras(rules, PONY, "snowy mountains", "портрет Мэй", configured, set())
    assert [match.lora.name for match in matches] == ["mei-pony.safetensors"]
    assert matches[0].lora.enabled and matches[0].lora.strength_model == 0.55
    assert apply_matches("portrait", matches) == "mei_ow, portrait"
    assert apply_matches("portrait, mei_ow", matches) == "portrait, mei_ow"


def test_loads_sidecars_only_for_available_models_and_selects_one_variant_per_topic(tmp_path):
    settings = workspace_defaults(tmp_path)
    root = settings.comfy_models / "loras"
    root.mkdir(parents=True)
    names = ["Mei_Pony_v1.safetensors", "Mei_Pony_v2.safetensors", "unknown.safetensors"]
    for name in names:
        (root / name).touch()
    (root / "unknown.studio.json").write_text(
        json.dumps({"base": "pony", "aliases": ["Мэй из Overwatch"], "trigger": "mei_ow"}),
        encoding="utf-8",
    )
    rules = load_rules(settings, names)
    assert len(match_loras(rules, PONY, "Mei", "", [], set())) == 1
    matches = match_loras(rules, PONY, "", "Портрет Мэй из Overwatch", [], set())
    assert [match.lora.name for match in matches] == ["unknown.safetensors"]
    assert (
        len(match_loras(load_rules(settings, names[:2]), PONY, "", "Мэй из Overwatch", [], set()))
        == 1
    )


def test_auto_selection_reaches_generation_and_honors_manual_override(qtbot, tmp_path):
    settings = workspace_defaults(tmp_path)
    window = Window(settings, tmp_path / "settings.yaml")
    qtbot.addWidget(window)
    name = "mei_pony.safetensors"
    window.nodes = {
        "CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [[PONY]]}}},
        "LoraLoader": {"input": {"required": {"lora_name": [[name]]}}},
    }
    window.form.discover(window.nodes)
    window.apply_prompt(PONY, "portrait of Mei", "")
    assert not window.automatic_loras()
    window.react_ready = asyncio.Event()
    bridge = StudioBridge(window, QStackedWidget(window))
    bridge.dispatch("auto_lora", "true")
    assert [match.lora.name for match in window.automatic_loras()] == [name]
    bridge.lora(name, "strength_model", 0.6)

    class ActiveWorker:
        def done(self):
            return False

    window.worker = ActiveWorker()
    window.enqueue()
    recipe = window.pending[-1][1]
    assert [(lora.name, lora.enabled, lora.strength_model) for lora in recipe.loras] == [
        (name, True, 0.6)
    ]
    bridge.lora(name, "enabled", False)
    assert not window.automatic_loras()
    window.enqueue()
    assert not any(lora.enabled for lora in window.pending[-1][1].loras)
    bridge.lora(name, "enabled", True)
    bridge.dispatch("auto_lora", "false")
    assert window.form.configured_loras[0].enabled
    window.worker = None


def test_auto_three_distinct_topics():
    from services.lora_matching import topic_for

    rules = [
        Rule(name, "noobai", (name,))
        for name in ("sunlight", "light", "dress", "bedroom", "detail", "pose")
    ]
    hits = match_loras(
        rules,
        "NoobAI-XL-Vpred-v1.0.safetensors",
        "sunlight light dress bedroom detail pose",
        "",
        [],
        set(),
    )
    assert len(hits) == 3
    assert (
        len({topic_for(rule) for rule in rules if any(x.lora.name == rule.name for x in hits)}) == 3
    )
