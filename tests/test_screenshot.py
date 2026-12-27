import os
from pathlib import Path

import pytest

from app.config import Settings
from ui.main_window import Window


@pytest.mark.skipif(not os.environ.get("STUDIO_SCREENSHOT"), reason="Screenshot path not set")
def test_capture_window(qtbot, tmp_path):
    settings = Settings(
        output=tmp_path, database=tmp_path / "library.db", logs=tmp_path, cache=tmp_path
    )
    window = Window(settings, tmp_path / "config.yaml")
    qtbot.addWidget(window)
    window.resize(1240, 850)
    window.show()
    qtbot.wait(100)
    output = Path(os.environ["STUDIO_SCREENSHOT"])
    output.parent.mkdir(exist_ok=True, parents=True)
    assert window.grab().save(str(output), "PNG")
    if dark := os.environ.get("STUDIO_SCREENSHOT_DARK"):
        window.theme_button.click()
        qtbot.wait(100)
        assert window.grab().save(dark, "PNG")
    if advanced := os.environ.get("STUDIO_SCREENSHOT_ADVANCED"):
        window.form.setCurrentWidget(window.form.advanced)
        qtbot.wait(100)
        assert window.grab().save(advanced, "PNG")
