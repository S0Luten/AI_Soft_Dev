import json
import os
import shutil
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from typing import Literal
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from pydantic import BaseModel, Field

from app.schema import Generation
from storage.projects import Character

MODEL_FOLDERS = {"checkpoints", "loras", "vae"}


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=18000)


class ArchivedChat(BaseModel):
    context: str = Field(max_length=1800)
    history: list[Turn] = Field(max_length=1000)


class ArchivedFrame(BaseModel):
    file: str
    created: str
    recipe: Generation


class Manifest(BaseModel):
    format: Literal[1] = 1
    adult: bool
    characters: list[Character] = Field(default_factory=list, max_length=100)
    series: list[str] = Field(default_factory=list, max_length=12)
    recipe: Generation | None = None
    chat: ArchivedChat | None = None
    frames: list[ArchivedFrame] = Field(default_factory=list, max_length=200)
    models: list[str] = Field(default_factory=list, max_length=100)
    weights: list[str] = Field(default_factory=list, max_length=100)


def model_files(recipe: Generation | None) -> set[str]:
    if not recipe or recipe.checkpoint == "upscale":
        return set()
    files = {f"checkpoints/{recipe.checkpoint}"}
    files.update(f"loras/{lora.name}" for lora in recipe.loras if lora.enabled)
    if recipe.vae:
        files.add(f"vae/{recipe.vae}")
    return {name.replace("\\", "/") for name in files}


def model_path(base: Path, name: str) -> Path:
    parts = PurePosixPath(name).parts
    if (
        len(parts) < 2
        or parts[0] not in MODEL_FOLDERS
        or ".." in parts
        or "\\" in name
        or ":" in name
        or not name.endswith(".safetensors")
    ):
        raise ValueError(f"Недопустимый путь веса: {name}")
    path = (base / name).resolve()
    if not path.is_relative_to(base.resolve()):
        raise ValueError(f"Вес находится за пределами каталога моделей: {name}")
    return path


def write_archive(target: Path, manifest: Manifest, assets: dict[str, Path]) -> None:
    with NamedTemporaryFile(dir=target.parent, suffix=".zip", delete=False) as handle:
        temp = Path(handle.name)
    try:
        with ZipFile(temp, "w", allowZip64=True) as archive:
            archive.writestr("studio.json", manifest.model_dump_json(), compress_type=ZIP_DEFLATED)
            for name, path in assets.items():
                archive.write(path, name, compress_type=ZIP_STORED)
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def read_manifest(archive: ZipFile) -> Manifest:
    if (
        "studio.json" not in archive.namelist()
        or archive.getinfo("studio.json").file_size > 32_000_000
    ):
        raise ValueError("Архив не содержит корректный файл проекта Studio.")
    manifest = Manifest.model_validate_json(archive.read("studio.json"))
    for frame in manifest.frames:
        path = PurePosixPath(frame.file)
        if path.parts != ("frames", f"{path.stem}.png") or any(
            not char.isascii() or not (char.isalnum() or char in "-_") for char in path.stem
        ):
            raise ValueError("Некорректное имя кадра в архиве.")
        if frame.file not in archive.namelist():
            raise ValueError(f"В архиве отсутствует {frame.file}.")
    return manifest


def copy_member(archive: ZipFile, name: str, destination: Path, limit: int) -> None:
    if archive.getinfo(name).file_size > limit:
        raise ValueError(f"Файл превышает лимит импорта: {name}.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            with archive.open(name) as source:
                shutil.copyfileobj(source, handle)
            handle.close()
            if not destination.exists():
                temp.rename(destination)
        finally:
            handle.close()
            temp.unlink(missing_ok=True)


def import_frames(archive: ZipFile, frames: list[ArchivedFrame], output: Path, library) -> None:
    for frame in frames:
        key = uuid4().hex
        target = output / f"{key}.png"
        copy_member(archive, frame.file, target, 400_000_000)
        try:
            library.save(
                key, frame.created, "COMPLETED", str(target), json.dumps(frame.recipe.model_dump())
            )
        except Exception:
            target.unlink(missing_ok=True)
            raise
