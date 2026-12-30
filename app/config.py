import ipaddress
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, Field, field_validator


class Settings(BaseModel):
    comfy: str = "http://127.0.0.1:8188"
    ollama: str = "http://127.0.0.1:11434"
    text_model: str = "qwen2.5:7b"
    vision_model: str = "qwen2.5vl:3b"
    roleplay_context: int = Field(8192, ge=2048, le=32768)
    cpu: bool = True
    output: Path
    database: Path
    logs: Path
    cache: Path
    comfy_dir: Path | None = None
    ollama_exe: Path | None = None
    ollama_models: Path | None = None
    comfy_models: Path | None = None
    comfy_model_paths: Path | None = None
    comfy_lora_dir: Path | None = None
    live_preview: bool = False
    ip_adapter: bool = False
    offline: bool = False
    low_vram: bool = False
    comfy_cpu: bool = False
    auto_start: bool = False
    theme: str = "light"
    language: str = "ru"
    first_run: bool = True
    releases: str = ""

    @field_validator("comfy", "ollama")
    @classmethod
    def local_url(cls, value: str) -> str:
        url = urlsplit(value)
        try:
            loopback = ipaddress.ip_address(url.hostname or "").is_loopback
        except ValueError:
            loopback = url.hostname == "localhost"
        if (
            not loopback
            or url.scheme not in {"http", "https"}
            or url.username
            or url.password
            or url.query
            or url.fragment
            or url.path.rstrip("/")
        ):
            raise ValueError("Use a loopback HTTP(S) address, e.g. http://127.0.0.1:8188")
        _ = url.port
        return value.rstrip("/")


PATH_SETTINGS = (
    "output",
    "database",
    "logs",
    "cache",
    "comfy_dir",
    "ollama_exe",
    "ollama_models",
    "comfy_models",
    "comfy_model_paths",
    "comfy_lora_dir",
)

COMFY_MODEL_DIRS = (
    "checkpoints",
    "diffusion_models",
    "text_encoders",
    "loras",
    "vae",
    "controlnet",
    "embeddings",
    "upscale_models",
)


def packaged_comfy_dir(root: Path) -> Path:
    engines = root / "engines"
    original = engines / "ComfyUI"
    for folder in (
        engines / "ComfyUI-verified",
        original,
        engines / "ComfyUI_windows_portable",
        engines / "ComfyUI-package" / "ComfyUI_windows_portable",
        engines / "ComfyUI-package",
    ):
        if (folder / "ComfyUI" / "main.py").is_file() and (
            folder / "python_embeded" / "python.exe"
        ).is_file():
            return folder
    return original


def workspace_defaults(root: Path) -> Settings:
    data = root / "studio-data"
    return Settings(
        output=data / "outputs",
        database=data / "library.sqlite3",
        logs=data / "logs",
        cache=data / "cache",
        comfy_dir=packaged_comfy_dir(root),
        ollama_exe=root / "engines" / "Ollama" / "ollama.exe",
        comfy_models=root / "models",
        ollama_models=root / "models" / "ollama",
        auto_start=True,
    )


def prepare_model_dirs(settings: Settings) -> None:
    if settings.comfy_models is not None:
        for folder in COMFY_MODEL_DIRS:
            (settings.comfy_models / folder).mkdir(parents=True, exist_ok=True)
    if settings.ollama_models is not None:
        settings.ollama_models.mkdir(parents=True, exist_ok=True)


def load_settings(path: Path, defaults: Settings) -> Settings:
    if not path.exists():
        return defaults
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("The settings file must contain a YAML mapping.")
    for key in PATH_SETTINGS:
        if isinstance(data.get(key), str) and data[key]:
            data[key] = (path.resolve().parent / data[key]).resolve()
    if (
        defaults.comfy_dir
        and data.get("comfy_dir")
        == (
            defaults.comfy_dir.parents[1] / "ComfyUI"
            if defaults.comfy_dir.name == "ComfyUI_windows_portable"
            else defaults.comfy_dir.parent / "ComfyUI"
        )
        and not (data["comfy_dir"] / "ComfyUI" / "main.py").is_file()
    ):
        data["comfy_dir"] = defaults.comfy_dir
    if defaults.comfy_dir and defaults.comfy_dir.name == "ComfyUI-verified":
        engines = defaults.comfy_dir.parent
        if data.get("comfy_dir") in {
            engines / "ComfyUI",
            engines / "ComfyUI-package",
            engines / "ComfyUI_windows_portable",
            engines / "ComfyUI-package" / "ComfyUI_windows_portable",
        }:
            data["comfy_dir"] = defaults.comfy_dir
    return Settings.model_validate(defaults.model_dump() | data)


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(data)
            handle.close()
            os.replace(temp, path)
        finally:
            handle.close()
            temp.unlink(missing_ok=True)


def save_settings(path: Path, settings: Settings, workspace: Path | None = None) -> None:
    data = settings.model_dump(mode="json")
    if workspace is not None:
        root = workspace.resolve()
        directory = path.resolve().parent
        if directory.is_relative_to(root):
            for key in PATH_SETTINGS:
                value = getattr(settings, key)
                if value is not None and value.resolve().is_relative_to(root):
                    data[key] = Path(os.path.relpath(value.resolve(), directory)).as_posix()
    atomic_write(path, yaml.safe_dump(data, allow_unicode=True).encode("utf-8"))
