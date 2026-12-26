import sqlite3

import pytest
from pydantic import ValidationError

from app.config import Settings, load_settings, save_settings
from app.schema import Generation, Lora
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
