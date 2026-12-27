from pathlib import Path

import pytest

from app.config import Settings
from services.processes import Processes


@pytest.mark.parametrize("standalone", [True, False])
async def test_comfy_starts_embedded_or_virtual_python_without_browser(
    tmp_path, monkeypatch, standalone
):
    root = tmp_path / "portable"
    python = root / "python_embeded" / ("python.exe" if standalone else "Scripts/python.exe")
    python.parent.mkdir(parents=True)
    python.touch()
    script = root / "ComfyUI" / "main.py"
    script.parent.mkdir()
    script.touch()
    calls = []

    def fake_process(arguments, **kwargs):
        calls.append((arguments, kwargs["cwd"]))
        return object()

    monkeypatch.setattr("services.processes.subprocess.Popen", fake_process)
    settings = Settings(
        output=tmp_path,
        database=tmp_path / "db",
        logs=tmp_path,
        cache=tmp_path,
        comfy_dir=root,
        low_vram=True,
    )
    await Processes().start("comfy", settings)
    arguments, cwd = calls[0]
    assert Path(arguments[0]) == python
    assert cwd == root
    assert "--disable-auto-launch" in arguments
    assert "--disable-all-custom-nodes" in arguments
    assert "--lowvram" in arguments
    assert ("--windows-standalone-build" in arguments) == standalone
