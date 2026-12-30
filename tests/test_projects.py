import json
from unittest.mock import AsyncMock, Mock
from zipfile import ZipFile

import pytest
from PIL import Image

from app.config import workspace_defaults
from app.schema import Generation, Lora, Prompt
from clients.ollama import Ollama
from services.preflight import inspect_generation
from services.project_archive import read_manifest
from storage.projects import load_queue, save_queue
from storage.roleplay import RoleplayStore
from ui.main_window import Window


def test_workspace_isolates_legacy_data_and_keeps_separate_drafts(qtbot, tmp_path):
    settings = workspace_defaults(tmp_path)
    window = Window(settings, tmp_path / "settings.yaml")
    qtbot.addWidget(window)
    legacy = RoleplayStore(settings.database)
    legacy.append_turn(1, "Private old turn", "Private old reply")
    assert not window.adult_art
    assert not window.roleplay.store.history(1)
    window.form.fields["description"].setPlainText("SFW draft")
    window.form.adult_mode.click()
    assert window.project_mode
    assert window.roleplay.store.history(1)[0]["content"] == "Private old turn"
    assert window.project_output.name == "18-plus"
    window.form.fields["description"].setPlainText("Private draft")
    window.form.explicit_rating.setChecked(True)
    window.form.adult_mode.click()
    assert window.form.fields["description"].toPlainText() == "SFW draft"
    assert not window.explicit_art and not window.roleplay.store.history(1)
    window.form.adult_mode.click()
    assert window.form.fields["description"].toPlainText() == "Private draft"
    assert window.explicit_art
    window.close()
    restarted = Window(settings, tmp_path / "settings.yaml")
    qtbot.addWidget(restarted)
    assert not restarted.adult_art
    assert restarted.form.fields["description"].toPlainText() == "SFW draft"


def test_interrupted_job_recovers_with_seed_and_mask_path(tmp_path):
    recipe = Generation(checkpoint="sdxl.safetensors", positive="study", seed=9182)
    edit = "inpaint", tmp_path / "input.png", tmp_path / "mask.png", ""
    active = "active-id", recipe, edit
    pending = "queued-id", recipe, None
    path = tmp_path / "queue.json"
    save_queue(path, [pending], active, None)
    jobs, failed = load_queue(path)
    assert jobs == [active, pending]
    assert jobs[0][1].seed == 9182 and failed is None


def test_preflight_names_missing_dependencies(nodes):
    recipe = Generation(
        checkpoint="sdxl.safetensors",
        positive="study",
        vae="missing.safetensors",
        loras=[Lora(name="unavailable.safetensors")],
    )
    report = inspect_generation(recipe, nodes, {})
    assert "VAE: «missing.safetensors» отсутствует в каталоге ComfyUI." in report["errors"]
    assert "LoRA: «unavailable.safetensors» отсутствует в каталоге ComfyUI." in report["errors"]
    assert not report["graph"]


async def test_series_freezes_character_and_seed(qtbot, tmp_path, monkeypatch, nodes):
    window = Window(workspace_defaults(tmp_path), tmp_path / "settings.yaml")
    qtbot.addWidget(window)
    window.form.discover(nodes)
    window.save_character({"name": "Мира", "visual": "синее пальто"})
    window.save_series("У маяка\nНа площади")
    model = AsyncMock(
        return_value=Prompt(positive_prompt="blue coat", negative_prompt="blur", style="anime")
    )
    monkeypatch.setattr(Ollama, "compose", model)
    window.worker = Mock()
    window.worker.done.return_value = False
    await window.compose_series("Мира", True)
    jobs = [job[1] for job in window.pending]
    from storage.projects import load_queue

    first, second = window.pending
    window.move_job(second[0], -1)
    assert window.pending == [second, first]
    assert load_queue(window.queue_file)[0] == window.pending
    window.queue_paused = True
    await window.run_queue()
    assert window.pending == [second, first]
    assert len(jobs) == 2 and jobs[0].seed == jobs[1].seed >= 0
    assert all("синее пальто" in job.description for job in jobs)
    assert "У маяка" in model.await_args_list[0].args[0]
    assert "На площади" in model.await_args_list[1].args[0]


async def test_archive_only_exports_selected_material_and_checks_mode(qtbot, tmp_path):
    window = Window(workspace_defaults(tmp_path), tmp_path / "settings.yaml")
    qtbot.addWidget(window)
    window.form.adult_mode.click()
    window.save_character({"name": "Мира", "visual": "синее пальто"})
    window.roleplay.store.append_turn(1, "Private input", "Private reply")
    frame = tmp_path / "test.png"
    Image.new("RGB", (16, 16)).save(frame)
    recipe = Generation(checkpoint="sdxl.safetensors", positive="study", seed=42)
    window.library.save("one", "2026-12-27", "COMPLETED", str(frame), recipe.model_dump_json())
    target = tmp_path / "project.zip"
    await window.export_archive(
        target, {"characters": True, "frames": ["one"]}, window.roleplay.chats[0]
    )
    with ZipFile(target) as archive:
        manifest = read_manifest(archive)
        assert manifest.adult and manifest.frames[0].recipe.seed == 42
        assert manifest.chat is None and not manifest.weights
        assert archive.namelist() == ["studio.json", "frames/one.png"]
        assert "Private" not in archive.read("studio.json").decode()
    window.form.adult_mode.click()
    with pytest.raises(ValueError, match="другого режима"):
        await window.import_archive(target, False)
    assert not window.library.search()
    window.form.adult_mode.click()
    await window.import_archive(target, False)
    rows = window.library.search()
    assert len(rows) == 2
    assert all(json.loads(row["metadata"])["seed"] == 42 for row in rows)
