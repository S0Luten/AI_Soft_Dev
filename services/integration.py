"""Copy selected local resources without changing existing files."""

import json
import os
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from app.config import COMFY_MODEL_DIRS, Settings

WEIGHTS = (".safetensors", ".ckpt", ".pt", ".pth", ".bin")
ENGINES = {"comfy", "ollama"}
CHUNK = 4 * 1024 * 1024


class Stopped(Exception):
    pass


def destination(settings: Settings, kind: str) -> Path:
    if kind in COMFY_MODEL_DIRS:
        path = settings.comfy_models / kind if settings.comfy_models else None
    elif kind == "comfy":
        path = settings.comfy_dir
    elif kind == "ollama":
        path = settings.ollama_exe.parent if settings.ollama_exe else None
        if settings.ollama_exe and settings.ollama_exe.name.lower() != "ollama.exe":
            raise ValueError("Укажите в основных настройках путь с именем ollama.exe.")
    elif kind == "library":
        path = settings.ollama_models
    else:
        raise ValueError("Неизвестный тип ресурса.")
    if not path:
        raise ValueError("Сначала укажите путь в основных настройках и сохраните его.")
    return path.resolve()


def check_stop(stop):
    if stop.is_set():
        raise Stopped


def linked(path):
    return path.is_symlink() or path.is_junction()


def engine_root(kind, source):
    if kind == "ollama" and source.name.lower() == "ollama.exe" and source.is_file():
        source = source.parent
    if kind == "comfy" and (source / "main.py").is_file() and source.name.lower() == "comfyui":
        source = source.parent

    def matches(folder):
        if kind == "ollama":
            return (folder / "ollama.exe").is_file() and (folder / "lib").is_dir()
        return (folder / "ComfyUI/main.py").is_file() and (
            folder / "python_embeded/python.exe"
        ).is_file()

    if matches(source):
        return source
    if source.is_dir():
        children = [p for p in source.iterdir() if p.is_dir() and not linked(p) and matches(p)]
        if len(children) == 1:
            return children[0]
    expected = (
        "ollama.exe и lib" if kind == "ollama" else "ComfyUI/main.py и python_embeded/python.exe"
    )
    raise ValueError(f"Выберите распакованную сборку с {expected}.")


def walk(root, stop, engine=False):
    def fail(error):
        raise error

    for folder, dirs, files in os.walk(root, onerror=fail):
        check_stop(stop)
        current = Path(folder)
        dirs[:] = [
            d
            for d in dirs
            if not linked(current / d) and (not engine or d.lower() not in {".git", "__pycache__"})
        ]
        if engine and current == root and root.name.lower() == "comfyui":
            dirs[:] = [
                d
                for d in dirs
                if d.lower() not in {"input", "output", "temp", "user", "models", "custom_nodes"}
            ]
        for name in files:
            path = current / name
            if not linked(path) and path.is_file():
                yield path


def library_files(root, stop):
    if not (root / "blobs").is_dir() or not (root / "manifests").is_dir():
        raise ValueError("Нужна папка моделей Ollama с каталогами blobs и manifests.")
    if linked(root / "blobs") or linked(root / "manifests"):
        raise ValueError("Выберите исходное хранилище без ссылок.")
    blobs = set()
    manifests = []
    for manifest in walk(root / "manifests", stop):
        if manifest.name.startswith("."):
            continue
        try:
            if manifest.stat().st_size > 4 * 1024 * 1024:
                raise ValueError
            info = json.loads(manifest.read_bytes())
            for entry in [info["config"], *info["layers"]]:
                digest = entry["digest"]
                if not re.fullmatch("sha256:[a-f0-9]{64}", digest):
                    raise ValueError
                path = root / "blobs" / digest.replace(":", "-")
                if (
                    linked(path)
                    or not path.is_file()
                    or entry.get("size", path.stat().st_size) != path.stat().st_size
                ):
                    raise ValueError
                blobs.add(path)
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as error:
            raise ValueError(
                f"Неполная библиотека Ollama. Проверьте манифест {manifest.name} и файлы blobs."
            ) from error
        manifests.append(manifest)
    if not manifests:
        raise ValueError("Папка manifests пуста.")
    return [*sorted(blobs), *manifests]


def model_files(kind, source, stop):
    folder = source.is_dir()
    root = source if folder else source.parent
    for path in walk(root, stop) if folder else [source]:
        check_stop(stop)
        if path.suffix.lower() not in WEIGHTS or linked(path):
            continue
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Нет данных в файле {path.name}.")
        if kind in {"checkpoints", "loras"} and path.suffix.lower() == ".safetensors":
            with path.open("rb") as stream:
                size = int.from_bytes(stream.read(8), "little")
                if 0 < size <= 4194304:
                    try:
                        header = json.loads(stream.read(size))
                    except (ValueError, RecursionError):
                        header = {}
                    if isinstance(header, dict):
                        adapter = any(
                            key.startswith(("lora_unet_", "lora_te_"))
                            or ".lora_" in key
                            or ".lokr_" in key
                            for key in header
                        )
                        full = any(
                            key.startswith(("first_stage_model.decoder.", "conditioner.embedders."))
                            for key in header
                        )
                        if (adapter and kind == "checkpoints") or (full and kind == "loras"):
                            continue
        yield path, path.relative_to(root)
        if kind == "loras":
            for ext in (".studio.json", ".civitai.info", ".json"):
                side = path.with_suffix(ext)
                if side.is_file() and not linked(side):
                    yield side, side.relative_to(root)


def copy_resources(settings: Settings, kind: str, sources: list[Path], stop: Event, report):
    target = destination(settings, kind)
    engine = kind in ENGINES
    planned = {}
    skipped = 0
    for source in sources:
        check_stop(stop)
        source = source.resolve(strict=True)
        if engine:
            source = engine_root(kind, source)
        if source.is_dir() and (target.is_relative_to(source) or source.is_relative_to(target)):
            raise ValueError("Исходная папка и место установки должны быть раздельными.")
        if engine:
            if target.exists() and any(target.iterdir()):
                raise ValueError(
                    "Каталог движка уже занят. Выберите пустой путь в основных настройках."
                )
            parts = ("ollama.exe", "lib") if kind == "ollama" else ("ComfyUI", "python_embeded")
            if any(linked(source / part) for part in parts):
                raise ValueError("Для установки выберите папку без ссылок.")
            files = (
                (f, f.relative_to(source))
                for part in parts
                for f in (
                    walk(source / part, stop, True) if (source / part).is_dir() else [source / part]
                )
                if not linked(source / part)
            )
        elif kind == "library":
            files = ((f, f.relative_to(source)) for f in library_files(source, stop))
        else:
            files = model_files(kind, source, stop)
        for src, rel in files:
            check_stop(stop)
            dest = target / rel
            if not engine and not dest.resolve().is_relative_to(target):
                raise ValueError("В папке назначения обнаружена ссылка за её пределы.")
            if dest.exists() or rel in planned:
                skipped += 1
                continue
            planned[rel] = (src, src.stat().st_size)
    if not planned:
        if skipped:
            return 0, skipped
        raise ValueError("Подходящие файлы не найдены. Проверьте тип модели и папку.")
    base = target.parent if engine else target
    base.mkdir(parents=True, exist_ok=True)
    total = sum(size for _, size in planned.values())
    if shutil.disk_usage(base).free < total:
        raise ValueError(f"Недостаточно места. Требуется {total / 1024**3:.2f} ГБ.")
    done = copied = 0
    with TemporaryDirectory(prefix=".studio-import-", dir=base) as temp:
        stage = Path(temp) / "bundle"
        for rel, (src, size) in planned.items():
            check_stop(stop)
            dest = target / rel
            partial = stage / rel if engine else Path(temp) / "transfer.part"
            partial.parent.mkdir(parents=True, exist_ok=True)
            with src.open("rb") as reader, partial.open("xb") as writer:
                while chunk := reader.read(CHUNK):
                    check_stop(stop)
                    writer.write(chunk)
                    done += len(chunk)
                    report(src.name, done, total, copied)
                if writer.tell() != size:
                    raise ValueError(f"Размер {src.name} изменился при копировании.")
            check_stop(stop)
            if not engine:
                dest.parent.mkdir(parents=True, exist_ok=True)
                try:
                    if os.name == "nt":
                        partial.rename(dest)
                    else:
                        os.link(partial, dest)
                        partial.unlink()
                except FileExistsError:
                    partial.unlink()
                    skipped += 1
                    continue
            copied += 1
        if engine:
            if kind == "comfy":
                for name in ("input", "output", "custom_nodes", "models"):
                    (stage / "ComfyUI" / name).mkdir(parents=True, exist_ok=True)
            engine_root(kind, stage)
            check_stop(stop)
            if target.exists():
                target.rmdir()
            stage.rename(target)
    return copied, skipped
