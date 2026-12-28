import hashlib
import json
from threading import Event

import httpx
import pytest

from app.config import workspace_defaults
from clients.gguf import register_gguf
from services.integration import Stopped, copy_resources


def put(path, data=b"weights"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def run(settings, kind, *files):
    return copy_resources(settings, kind, list(files), Event(), lambda *args: None)


def test_weights_and_sidecars(tmp_path):
    settings = workspace_defaults(tmp_path / "studio")
    folder = tmp_path / "веса"
    model = put(folder / "зима" / "s.safetensors")
    put(model.with_suffix(".studio.json"), b"{}")
    put(model.with_suffix(".civitai.info"), b"{}")
    put(folder / "run.exe")
    put(folder / "ignored.json")
    assert run(settings, "loras", folder) == (3, 0)
    target = settings.comfy_models / "loras" / "зима" / "s.safetensors"
    assert target.read_bytes() == model.read_bytes()
    target.write_bytes(b"keep")
    assert run(settings, "loras", folder) == (0, 3)
    assert target.read_bytes() == b"keep"
    assert not (settings.comfy_models / "loras" / "run.exe").exists()
    assert run(settings, "vae", model) == (1, 0)
    assert (settings.comfy_models / "vae" / model.name).is_file()
    with pytest.raises(ValueError):
        run(settings, "loras", settings.comfy_models)


def test_no_partial_file_on_cancel(tmp_path):
    settings = workspace_defaults(tmp_path / "studio")
    source = put(tmp_path / "weight.safetensors")
    stop = Event()
    with pytest.raises(Stopped):
        copy_resources(settings, "checkpoints", [source], stop, lambda *args: stop.set())
    assert not list((settings.comfy_models / "checkpoints").iterdir())
    assert source.exists()


def test_portable_engines(tmp_path):
    settings = workspace_defaults(tmp_path / "studio")
    folder = tmp_path / "bundle"
    put(folder / "portable" / "ComfyUI/main.py")
    put(folder / "portable" / "ComfyUI/output" / "private.png")
    put(folder / "portable" / "ComfyUI/models" / "private.safetensors")
    put(folder / "portable" / "python_embeded/python.exe")
    assert run(settings, "comfy", folder) == (2, 0)
    assert (settings.comfy_dir / "ComfyUI/main.py").is_file()
    assert not (settings.comfy_dir / "ComfyUI/output/private.png").exists()
    with pytest.raises(ValueError):
        run(settings, "comfy", folder)
    executable = put(folder / "ollama.exe")
    put(folder / "lib" / "runner.dll")
    put(folder / "secret.txt")
    assert run(settings, "ollama", executable) == (2, 0)
    assert settings.ollama_exe.is_file()
    assert not settings.ollama_exe.with_name("secret.txt").exists()


def test_library_requires_all_blobs(tmp_path):
    settings = workspace_defaults(tmp_path / "studio")
    folder = tmp_path / "incoming"
    key = "a" * 64
    (folder / "blobs").mkdir(parents=True)
    rel = "manifests/registry.ollama.ai/library/chat/latest"
    put(
        folder / rel,
        json.dumps({"config": {"digest": "sha256:" + key, "size": 7}, "layers": []}).encode(),
    )
    with pytest.raises(ValueError):
        run(settings, "library", folder)
    assert not (settings.ollama_models / rel).exists()
    put(folder / "blobs" / ("sha256-" + key))
    assert run(settings, "library", folder) == (2, 0)
    assert (settings.ollama_models / rel).exists()


def test_gguf_creation(tmp_path):
    data = b"GGUFtest"
    key = "sha256:" + hashlib.sha256(data).hexdigest()
    requests = []

    def handle(request):
        requests.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": []})
        if request.url.path == "/api/create":
            assert json.loads(request.content)["files"] == {"my-model.gguf": key}
            return httpx.Response(200, json={"status": "success"})
        assert request.content == data
        return httpx.Response(201)

    with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(handle)) as http:
        assert (
            register_gguf(http, put(tmp_path / "My Model.gguf", data), Event(), lambda *args: None)
            == "my-model:latest"
        )
    assert requests == ["/api/tags", "/api/blobs/" + key, "/api/create"]


def test_separate_checkpoints_and_adapters(tmp_path):
    settings = workspace_defaults(tmp_path / "studio")
    source = tmp_path / "mix"
    for filename, key in (
        ("adapter", "lora_unet_0.lora_down.weight"),
        ("base", "first_stage_model.decoder.conv_in.weight"),
    ):
        header = json.dumps({key: {}}).encode()
        put(source / (filename + ".safetensors"), len(header).to_bytes(8, "little") + header)
    assert run(settings, "checkpoints", source) == (1, 0)
    assert run(settings, "loras", source) == (1, 0)
    assert (settings.comfy_models / "checkpoints/base.safetensors").exists()
    assert (settings.comfy_models / "loras/adapter.safetensors").exists()


def test_new_destination_and_insufficient_space(tmp_path, monkeypatch):
    from types import SimpleNamespace

    settings = workspace_defaults(tmp_path / "workspace").model_copy(
        update={"comfy_models": tmp_path / "каталог моделей"}
    )
    source = put(tmp_path / "in" / "detail.pth")
    with monkeypatch.context() as patch:
        patch.setattr("services.integration.shutil.disk_usage", lambda _: SimpleNamespace(free=0))
        with pytest.raises(ValueError, match="места"):
            run(settings, "upscale_models", source)
        assert not list((settings.comfy_models / "upscale_models").iterdir())
    run(settings, "upscale_models", source)
    assert (settings.comfy_models / "upscale_models/detail.pth").read_bytes() == source.read_bytes()


@pytest.mark.asyncio
async def test_import_via_settings(qtbot, tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    from PySide6.QtWidgets import QStackedWidget

    from ui.main_window import Window
    from ui.react_window import StudioBridge

    window = Window(workspace_defaults(tmp_path / "studio"), tmp_path / "settings.yaml")
    qtbot.addWidget(window)
    bridge = StudioBridge(window, QStackedWidget(window))
    window.discover = AsyncMock()
    source = put(tmp_path / "source" / "base.safetensors")
    monkeypatch.setattr(
        "ui.integration.QFileDialog.getOpenFileNames", lambda *args: ([str(source)], "")
    )
    bridge.integration.choose("checkpoints", "file")
    assert bridge.integration.busy and window.workspace_busy()
    await window.integration_task
    assert (window.settings.comfy_models / "checkpoints/base.safetensors").exists()
    assert not bridge.integration.busy and not bridge.integration.error
    window.discover.assert_awaited_once()
    window.preferences.fields["comfy_models"].setText(str(tmp_path / "new"))
    bridge.integration.choose("checkpoints", "file")
    assert bridge.integration.error and "Сохраните" in bridge.integration.result
    assert not (tmp_path / "new").exists()


def test_direct_gguf_discovery(tmp_path):
    from clients.llamacpp import PREFIX, inventory

    folder = tmp_path / "models/gguf"
    good = put(folder / "Тест Chat.gguf", b"GGUF")
    put(folder / "mmproj-test.gguf")
    put(folder / "test-00001-of-00002.gguf")
    put(folder / "loading.gguf.part")
    assert inventory(tmp_path) == {PREFIX + good.name: good}
