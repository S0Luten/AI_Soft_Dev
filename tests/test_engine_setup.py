import hashlib
import threading

import httpx
import pytest

from app.config import load_settings, workspace_defaults
from services.engine_setup import fetch


@pytest.mark.parametrize("resume", [True, False])
def test_component_resume(tmp_path, resume):
    contents = b"archive data"
    asset = ("https://example.invalid/a", len(contents), hashlib.sha256(contents).hexdigest())
    target = tmp_path / "a"
    (tmp_path / "a.studio-part").write_bytes(contents[:4])

    def respond(request):
        assert request.headers["Range"] == "bytes=4-"
        if resume:
            return httpx.Response(
                206, content=contents[4:], headers={"content-range": "bytes 4-11/12"}
            )
        return httpx.Response(200, content=contents)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        fetch(client, asset, target, threading.Event(), lambda *_: None)
    assert target.read_bytes() == contents


def test_reject_invalid_component(tmp_path):
    asset = ("https://example.invalid/a", 4, "0" * 64)
    target = tmp_path / "a"
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=b"test"))
    ) as client:
        with pytest.raises(ValueError):
            fetch(client, asset, target, threading.Event(), lambda *_: None)
        assert not target.exists()
        target.write_bytes(b"mine")
        with pytest.raises(ValueError):
            fetch(client, asset, target, threading.Event(), lambda *_: None)
        assert target.read_bytes() == b"mine"


def test_recover_partial_engine(tmp_path):
    for folder in ["ComfyUI-package/ComfyUI_windows_portable", "ComfyUI-verified"]:
        for name in ["ComfyUI/main.py", "python_embeded/python.exe"]:
            file = tmp_path / "engines" / folder / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
    config = tmp_path / "settings.yaml"
    config.write_text("comfy_dir: engines/ComfyUI-package/ComfyUI_windows_portable")
    assert load_settings(config, workspace_defaults(tmp_path)).comfy_dir.name == "ComfyUI-verified"
    config.write_text("comfy_dir: custom")
    assert load_settings(config, workspace_defaults(tmp_path)).comfy_dir == tmp_path / "custom"
