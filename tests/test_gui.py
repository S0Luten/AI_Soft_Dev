from PySide6.QtCore import Qt

from app.config import Settings
from app.schema import Lora
from ui.lora import LoraEditor
from ui.main_window import Window


def test_manual_form_and_seed(qtbot, tmp_path, nodes):
    settings = Settings(
        output=tmp_path, database=tmp_path / "library.db", logs=tmp_path, cache=tmp_path
    )
    window = Window(settings, tmp_path / "config.yaml")
    qtbot.addWidget(window)
    window.show()
    assert window.tabs.count() == 5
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
    qtbot.mouseClick(window.form.adult_mode, Qt.MouseButton.LeftButton)
    assert window.adult_art
    assert window.form.adult_mode.text() == "◆"
    assert "18+" in window.form.adult_mode.toolTip()
    window.art_shortcut.activated.emit()
    assert not window.adult_art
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
