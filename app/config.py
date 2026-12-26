import ipaddress
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, field_validator


class Settings(BaseModel):
    comfy: str = "http://127.0.0.1:8188"
    ollama: str = "http://127.0.0.1:11434"
    text_model: str = "qwen2.5:7b"
    vision_model: str = "qwen2.5vl:3b"
    cpu: bool = True
    output: Path
    database: Path
    logs: Path
    cache: Path
    comfy_dir: Path | None = None
    ollama_exe: Path | None = None
    ollama_models: Path | None = None
    comfy_model_paths: Path | None = None
    comfy_lora_dir: Path | None = None
    low_vram: bool = False
    auto_start: bool = False
    theme: str = "dark"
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


def load_settings(path: Path, defaults: Settings) -> Settings:
    if not path.exists():
        return defaults
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("The settings file must contain a YAML mapping.")
    for key in (
        "output",
        "database",
        "logs",
        "cache",
        "comfy_dir",
        "ollama_exe",
        "ollama_models",
        "comfy_model_paths",
        "comfy_lora_dir",
    ):
        if isinstance(data.get(key), str) and data[key]:
            data[key] = (path.resolve().parent / data[key]).resolve()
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


def save_settings(path: Path, settings: Settings) -> None:
    atomic_write(
        path, yaml.safe_dump(settings.model_dump(mode="json"), allow_unicode=True).encode("utf-8")
    )
