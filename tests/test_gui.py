from unittest.mock import AsyncMock, Mock

from PySide6.QtCore import Qt

from app.config import Settings
from app.prompt_profiles import PONY_CHECKPOINT
from app.schema import Lora, Prompt
from clients.ollama import Ollama
from ui.lora import LoraEditor
from ui.main_window import Window
from ui.model_picker import fill_model_picker


def test_light_is_default_and_theme_button_persists(qtbot, tmp_path):
    from app.config import load_settings, workspace_defaults

    settings = workspace_defaults(tmp_path)
    config = tmp_path / "studio-data" / "settings.yaml"
    window = Window(settings, config, workspace=tmp_path)
    qtbot.addWidget(window)
    assert window.theme_button.text() == "Тёмная тема"
    window.theme_button.click()
    assert load_settings(config, settings).theme == "dark"
    assert window.preferences.fields["theme"].currentText() == "dark"
    window.theme_button.click()
    assert load_settings(config, settings).theme == "light"


def test_manual_form_and_seed(qtbot, tmp_path, nodes):
    settings = Settings(
        output=tmp_path, database=tmp_path / "library.db", logs=tmp_path, cache=tmp_path
    )
    window = Window(settings, tmp_path / "config.yaml")
    qtbot.addWidget(window)
    window.show()
    assert window.tabs.count() == 6
    assert window.roleplay.count() == 3
    window.form.discover(nodes)
    qtbot.keyClicks(window.form.fields["positive"], "a red apple")
    window.form.set_resolution("1024 × 1024")
    assert window.form.settings().positive == "a red apple"
    assert window.form.settings().width == 1024
    window.form.fields["width"].setValue(960)
    assert window.form.resolution.currentText() == "Своё разрешение"
    assert window.form.settings().width == 960
    window.seed = 987
    window.lock_seed()
    assert window.form.settings().seed == 987
    assert window.image.alignment() == Qt.AlignmentFlag.AlignCenter
    assert not window.adult_art
    assert window.form.adult_mode.text() == "◇"
    assert window.form.discuss.isHidden()
    qtbot.mouseClick(window.form.adult_mode, Qt.MouseButton.LeftButton)
    assert window.adult_art
    assert window.form.adult_mode.text() == "◆"
    assert not window.form.discuss.isHidden()
    assert "18+" in window.form.adult_mode.toolTip()
    window.art_shortcut.activated.emit()
    assert not window.adult_art
    assert window.form.discuss.isHidden()
    assert "SFW" in window.form.adult_mode.toolTip()


def test_lora_catalog_toggles_and_preserves_strength(qtbot):
    editor = LoraEditor(
        ["subdir/new.safetensors", "configured.safetensors", "unused.safetensors"],
        [Lora(name="configured.safetensors", strength_model=0.4)],
    )
    qtbot.addWidget(editor)
    editor.table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    editor.table.item(1, 0).setCheckState(Qt.CheckState.Checked)
    editor.accept()
    assert [(item.name, item.enabled, item.strength_model) for item in editor.settled] == [
        ("configured.safetensors", False, 0.4),
        ("subdir/new.safetensors", True, 1),
    ]


def test_basic_and_advanced_share_generation_state(qtbot, monkeypatch, tmp_path, nodes):
    settings = Settings(
        output=tmp_path,
        database=tmp_path / "library.db",
        logs=tmp_path,
        cache=tmp_path,
        comfy_models=tmp_path / "models",
    )
    window = Window(settings, tmp_path / "config.yaml")
    qtbot.addWidget(window)
    window.show()
    form = window.form
    names = nodes["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
    names.append(PONY_CHECKPOINT)
    form.discover(nodes)
    assert form.currentWidget() is form.basic
    assert form.fields["positive"].isVisible()
    assert not form.fields["steps"].isVisible()
    form.set_resolution("Своё разрешение")
    assert form.currentWidget() is form.advanced
    assert not form.fields["positive"].isVisible()
    assert form.fields["steps"].isVisible()
    assert not form.explicit_rating.isVisible()
    window.art_shortcut.activated.emit()
    assert form.explicit_rating.isVisible()
    form.explicit_rating.setChecked(True)
    form.fields["steps"].setValue(31)
    opened = []
    monkeypatch.setattr(window, "open_path", opened.append)
    form.open_loras.click()
    assert opened == [tmp_path / "models" / "loras"]
    assert opened[0].is_dir()
    form.setCurrentWidget(form.basic)
    form.fields["positive"].setPlainText("adult portrait, rating_safe")
    window.worker = Mock()
    window.worker.done.return_value = False
    window.enqueue()
    job = window.pending[0][1]
    assert job.positive.startswith("score_9,")
    assert "adult portrait, correct anatomy" in job.positive
    assert "anime" not in job.positive
    assert job.positive.endswith("rating_explicit")
    assert "low quality" in job.negative
    assert job.steps == 31
    form.adult_mode.toggle()
    assert not window.explicit_art and not form.explicit_rating.isChecked()


async def test_chat_prompt_opens_generator_for_review(qtbot, monkeypatch, tmp_path, nodes):
    settings = Settings(
        output=tmp_path, database=tmp_path / "library.db", logs=tmp_path, cache=tmp_path
    )
    window = Window(settings, tmp_path / "config.yaml")
    qtbot.addWidget(window)
    nodes["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0].append(PONY_CHECKPOINT)
    window.form.discover(nodes)
    assert window.form.fields["checkpoint"].currentText() == PONY_CHECKPOINT
    window.tabs.setCurrentWidget(window.roleplay)
    window.form.automatic.setChecked(True)
    chat = window.roleplay.chats[1]
    chat.store.append_turn(chat.slot, "Где Мира?", "На площади с зонтом.")
    chat.load(chat.store)
    chat.context.setPlainText("Мира — картографка.")
    model = AsyncMock(
        return_value=Prompt(positive_prompt="red umbrella", negative_prompt="", style="anime")
    )
    monkeypatch.setattr(Ollama, "compose", model)
    chat.extract.click()
    await window.prompt_task
    assert model.await_args.kwargs["checkpoint"] == PONY_CHECKPOINT
    assert model.await_args.kwargs["transcript"] == chat.store.history(chat.slot)
    assert window.form.fields["positive"].toPlainText() == "red umbrella"
    assert not window.pending
    assert window.tabs.currentIndex() == 0
    assert window.prompt_transfer == 1
    window.select_checkpoint("sdxl.safetensors")
    window.enqueue()
    assert not window.pending
    assert "другой модели" in window.statusBar().currentMessage()
    window.form.fields["positive"].setPlainText("an adult holding a red umbrella")
    window.worker = Mock()
    window.worker.done.return_value = False
    window.enqueue()
    assert window.pending[0][1].checkpoint == "sdxl.safetensors"


async def test_image_prompt_is_transferred_without_a_second_dialog(
    qtbot, monkeypatch, tmp_path, nodes
):
    from PIL import Image

    from app.schema import ImagePrompt

    settings = Settings(
        output=tmp_path, database=tmp_path / "library.db", logs=tmp_path, cache=tmp_path
    )
    window = Window(settings, tmp_path / "config.yaml")
    qtbot.addWidget(window)
    window.form.discover(nodes)
    window.form.setCurrentWidget(window.form.advanced)
    photo = tmp_path / "photo.png"
    Image.new("RGB", (64, 64), "blue").save(photo)
    describe = AsyncMock(
        return_value=ImagePrompt(
            positive_prompt="blue background",
            negative_prompt="blur",
            style="anime",
            description="Синий фон.",
        )
    )
    monkeypatch.setattr(Ollama, "describe_image", describe)
    await window.image_prompt(photo)
    assert window.form.currentWidget() is window.form.basic
    assert window.form.fields["positive"].toPlainText() == "blue background"
    assert window.form.fields["negative"].toPlainText() == "blur"
    assert window.prompt_transfer == 1 and not window.pending


def test_model_selections_persist_independently(qtbot, tmp_path, nodes):
    settings = Settings(
        output=tmp_path, database=tmp_path / "library.db", logs=tmp_path, cache=tmp_path
    )
    config = tmp_path / "config.yaml"
    window = Window(settings, config)
    qtbot.addWidget(window)
    mythomax = "nollama/mythomax-l2-13b:Q4_K_M"
    hd = "Hentai-Diffusion-HD-19.safetensors"
    nodes["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0] += [PONY_CHECKPOINT, hd]
    window.form.discover(nodes)
    window.select_checkpoint(hd)
    window.form.model_preset.click()
    assert window.form.fields["width"].value() == 512
    assert window.form.fields["height"].value() == 512
    fill_model_picker(window.form.prompt_model, [mythomax], mythomax, "По умолчанию")
    window.form.prompt_model.activated.emit(1)
    assert window.prompt_model() == mythomax
    window.roleplay.list_models([mythomax])
    chat = window.roleplay.chats[1]
    chat.model.setCurrentIndex(chat.model.findData(mythomax))
    chat.model.activated.emit(chat.model.currentIndex())
    window.layout_settings.sync()
    reopened = Window(settings, config)
    qtbot.addWidget(reopened)
    reopened.form.discover(nodes, reopened.layout_settings.value("checkpoint"))
    reopened.roleplay.list_models([mythomax])
    assert reopened.form.fields["checkpoint"].currentText() == hd
    assert reopened.prompt_model() == mythomax
    assert [chat.model.currentData() for chat in reopened.roleplay.chats] == ["", mythomax, ""]


def test_result_actions_enqueue_one_image_with_original_parameters(qtbot, monkeypatch, tmp_path):
    from app.schema import Generation

    settings = Settings(
        output=tmp_path, database=tmp_path / "library.db", logs=tmp_path, cache=tmp_path
    )
    window = Window(settings, tmp_path / "config.yaml")
    qtbot.addWidget(window)
    result = tmp_path / "result.png"
    original = Generation(
        checkpoint="anime.safetensors",
        positive="illustration",
        width=1024,
        height=1024,
        seed=13,
        batch_count=5,
        batch_size=2,
    )
    queued = []
    monkeypatch.setattr(window, "enqueue", lambda params, edit: queued.append((params, edit)))
    assert not window.regenerate.isEnabled()
    window.display_generated(result, 17, original, None)
    window.regenerate.click()
    window.refine.click()
    regenerated, edit = queued[0]
    assert edit is None and regenerated.seed == -1
    assert regenerated.batch_count == regenerated.batch_size == 1
    assert regenerated.checkpoint == original.checkpoint
    refined, edit = queued[1]
    assert edit == ("img2img", result, None, "")
    assert refined.positive == original.positive and refined.width == original.width
    assert refined.denoise == 0.28 and refined.steps > original.steps


def test_checkpoint_profiles_are_isolated(qtbot, tmp_path, nodes):
    from app.config import workspace_defaults

    first = "Anima_Иллюстрации_SilvermoonMix-V2.3-INT8.safetensors"
    second = "NOOB_Аниме персонажи_JANKU v7.777.safetensors"
    nodes["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0] += [first, second]
    window = Window(workspace_defaults(tmp_path), tmp_path / "settings.yaml", workspace=tmp_path)
    qtbot.addWidget(window)
    window.form.discover(nodes)
    fields = window.form.fields
    fields["positive"].setPlainText("landscape")
    fields["seed"].setText("12345678901234567")
    window.select_checkpoint(first)
    assert fields["steps"].value() == 24 and fields["cfg"].value() == 3
    fields["steps"].setValue(26)
    window.save_render_profile()
    window.select_checkpoint(second)
    assert fields["steps"].value() == 28 and fields["cfg"].value() == 4
    fields["steps"].setValue(25)
    window.save_render_profile()
    window.select_checkpoint(first)
    assert fields["steps"].value() == 26
    window.use_render_profile(reset=True)
    assert fields["steps"].value() == 24
    window.select_checkpoint(second)
    assert fields["steps"].value() == 25
    assert fields["positive"].toPlainText() == "landscape"
    assert fields["seed"].text() == "12345678901234567"
