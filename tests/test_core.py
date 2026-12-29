import sqlite3
from shutil import copytree

import pytest
from pydantic import ValidationError

from app.config import (
    Settings,
    load_settings,
    prepare_model_dirs,
    save_settings,
    workspace_defaults,
)
from app.schema import Generation, Lora
from app.terminology import glossary
from services.workflow import Edit, workflow
from storage.library import Library


def spec(**values):
    return Generation.model_validate(
        {"checkpoint": "sdxl.safetensors", "positive": "test image"} | values
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://192.168.1.1:8188",
        "http://localhost@evil.example",
        "http://localhost:99999",
        "http://localhost/API",
        "file://localhost",
        "http://localhost?x=1",
    ],
)
def test_settings_reject_non_local_or_invalid_urls(tmp_path, url):
    with pytest.raises(ValidationError):
        Settings(
            comfy=url, output=tmp_path, database=tmp_path / "db", logs=tmp_path, cache=tmp_path
        )


def test_settings_round_trip(tmp_path):
    settings = Settings(
        output=tmp_path / "картинки", database=tmp_path / "db", logs=tmp_path, cache=tmp_path
    )
    path = tmp_path / "nested" / "config.yaml"
    save_settings(path, settings)
    assert load_settings(path, settings) == settings


def test_workflow_routes_chained_loras(nodes):
    graph = workflow(
        spec(
            loras=[
                Lora(name="a.safetensors"),
                Lora(name="ignored", enabled=False),
                Lora(name="b.safetensors", strength_clip=0.3),
            ]
        ),
        42,
        nodes,
    )
    loras = [
        (key, node["inputs"]) for key, node in graph.items() if node["class_type"] == "LoraLoader"
    ]
    assert len(loras) == 2
    assert loras[1][1]["model"] == [loras[0][0], 0]
    assert loras[1][1]["clip"] == [loras[0][0], 1]
    assert loras[1][1]["strength_clip"] == 0.3
    assert (
        next(node["inputs"]["seed"] for node in graph.values() if node["class_type"] == "KSampler")
        == 42
    )


@pytest.mark.parametrize(
    ("mode", "kind"),
    [
        ("img2img", "VAEEncode"),
        ("inpaint", "VAEEncodeForInpaint"),
        ("upscale", "ImageUpscaleWithModel"),
    ],
)
def test_editor_workflow(nodes, mode, kind):
    graph = workflow(spec(), 7, nodes, Edit(mode, "input.png", "upscale.pth"))
    assert any(node["class_type"] == kind for node in graph.values())
    assert graph[str(len(graph))]["class_type"] == "SaveImage"


def test_invalid_sampler_and_seed(nodes):
    with pytest.raises(ValueError, match="sampler_name"):
        workflow(spec(sampler="wrong"), 42, nodes)
    with pytest.raises(ValidationError):
        spec(width=103)
    assert spec(seed=2**64 - 1).effective_seed(1) == 0
    assert 0 <= spec().effective_seed(0) < 2**64


def test_database_migration_and_search(tmp_path):
    path = tmp_path / "library.db"
    with sqlite3.connect(path) as old:
        old.execute("CREATE TABLE old_data(value TEXT)")
        old.execute("INSERT INTO old_data VALUES ('preserve me')")
    library = Library(path)
    with sqlite3.connect(path.with_suffix(".before-v1.bak")) as backup:
        assert backup.execute("SELECT value FROM old_data").fetchone()[0] == "preserve me"
    library.save("first", "2026-01-01", "COMPLETED", None, '{"model":"foo"}')
    assert library.search("foo", favorite=True) == []
    library.favorite("first", True)
    assert library.search("foo", favorite=True)[0]["id"] == "first"
    assert Library(path).search("missing") == []


def test_portable_data_can_move_to_a_different_folder(tmp_path):
    root = tmp_path / "first"
    moved = tmp_path / "second"
    settings = workspace_defaults(root)
    config = root / "studio-data" / "settings.yaml"
    settings.output.mkdir(parents=True)
    image = settings.output / "image.png"
    image.write_bytes(b"example")
    prepare_model_dirs(settings)
    assert (root / "models" / "checkpoints").is_dir()
    save_settings(config, settings, root)
    assert "../models/ollama" in config.read_text(encoding="utf-8")
    Library(settings.database).save("local", "2026-01-01", "COMPLETED", str(image), "{}")
    copytree(root, moved)
    portable = load_settings(moved / "studio-data" / "settings.yaml", workspace_defaults(moved))
    assert portable.comfy_models == moved / "models"
    assert portable.ollama_exe == moved / "engines" / "Ollama" / "ollama.exe"
    assert Library(portable.database).search()[0]["path"] == str(portable.output / image.name)


def test_slang_glossary_uses_fixed_translation_and_whole_words():
    lookup = glossary("Как перевести «КИСКА»?")
    assert "pussy" in lookup and "kitty" not in lookup
    assert "gape" not in lookup
    assert "gape" in glossary("Гейп")
    assert glossary("некиска") == ""


def test_slang_glossary_matches_inflected_forms_and_phrases():
    assert "French kiss" in glossary("Как сказать «поцелуи взасос»?")
    assert "pussy" in glossary("Переведи «киску».")
    assert "foreplay" in glossary("Значения прелюдии") and "prelude" in glossary("прелюдии")
    assert not glossary("поцелуй, а потом взасос")


def test_prompt_defaults_are_idempotent_and_preserve_explicit_style():
    from app.prompt_defaults import apply_defaults

    positive, negative = apply_defaults("photorealistic portrait", "low_quality, blur", "sdxl")
    assert "photorealistic" in positive and "anime" not in positive
    assert "correct anatomy" in positive
    assert negative.count("low_quality") == 1 and "low quality" not in negative
    assert apply_defaults(positive, negative, "sdxl") == (positive, negative)


def test_adaptive_negative_after_clear_and_change():
    from app.prompt_defaults import apply_defaults, automatic_negative

    assert "bad feet" in automatic_negative("(full_body:1.2)", "Anima")
    assert "bad feet" not in automatic_negative("", "Anima")
    assert "bad hands" in automatic_negative("", "Anima")
    assert "score_4" in automatic_negative("", "ponyDiffusionV6XL")
    assert "blurry" not in automatic_negative("blurry", "Anima")
    _, negative = apply_defaults("portrait", "custom, distorted_face", "NoobAI")
    assert "custom" in negative and "misaligned eyes" in negative
    assert "distorted face" not in negative


def test_pair_terms_preserve_roles():
    from app.terminology import pair_terms

    assert (
        pair_terms("futa-female, FUTA_MALE, фута/фута")
        == "futa with female, futa with male, futa with futa"
    )
    assert (
        pair_terms("male on futa, female on futa, strap-on")
        == "male on futa, female on futa, strap-on"
    )


def test_adult_character_terms():
    from app.terminology import visual_archetypes

    assert visual_archetypes("Фембой и томбой") == "adult femboy и adult tomboy"
    assert visual_archetypes("с фембоем") == "с adult femboy"
    assert visual_archetypes("томбои") == "adult tomboys"


def test_checkpoint_rename_identity(tmp_path):
    from services.lora_matching import checkpoint_ids

    root = tmp_path / "checkpoints"
    root.mkdir()
    original = root / "original.safetensors"
    original.write_bytes(b"example model")
    key = checkpoint_ids(tmp_path, [original.name])[original.name]
    renamed = original.rename(root / "renamed.safetensors")
    assert checkpoint_ids(tmp_path, [renamed.name])[renamed.name] == key
    renamed.write_bytes(b"different weights")
    assert checkpoint_ids(tmp_path, [renamed.name])[renamed.name] != key
