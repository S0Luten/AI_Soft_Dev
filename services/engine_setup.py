"""Resumable installation of the pinned Windows image engine, independent of Inno Setup."""

import hashlib
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import httpx

from app.config import packaged_comfy_dir

ARCHIVE = (
    "https://github.com/Comfy-Org/ComfyUI/releases/download/v0.50.0/ComfyUI_windows_portable_nvidia_cu126.7z",
    1861634192,
    "13708eed38230bd4da56f689d46dea0e9308dcf487381baff997553f46b5d309",
)
TOOL = (
    "https://github.com/ip7z/7zip/releases/download/26.07/7zr.exe",
    601600,
    "62eaefc9b69b9e9946438f552ba465521988c10611ed5e703e6bbb15747f2beb",
)
BASE = "https://huggingface.co/circlestone-labs/Anima/resolve/1bb9a04f43992ebb2ad28bcdb79bf14fc6ddf101/split_files/"
ANIMA = [
    (
        "text_encoders",
        (
            BASE + "text_encoders/qwen_3_06b_base.safetensors",
            1192135096,
            "cd2a512003e2f9f3cd3c32a9c3573f820bb28c940f73c57b1ddaa983d9223eba",
        ),
    ),
    (
        "vae",
        (
            BASE + "vae/qwen_image_vae.safetensors",
            253806246,
            "a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f",
        ),
    ),
]


def check(stop):
    if stop.is_set():
        raise InterruptedError("Остановлено. Для продолжения нажмите «Повторить».")


def fetch(client, asset, target, stop, report):
    url, total, digest = asset
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".studio-part")
    for attempt in range(4):
        check(stop)
        if target.exists():
            break
        offset = part.stat().st_size if part.exists() else 0
        if offset == total:
            break
        if offset > total:
            offset = 0
        if shutil.disk_usage(target.parent).free < total - offset:
            raise OSError("Недостаточно места для загрузки в " + str(target.parent))
        report("Подключение · " + target.name, offset * 100 // total)
        try:
            headers = {"Accept-Encoding": "identity"}
            if offset:
                headers["Range"] = f"bytes={offset}-"
            with client.stream("GET", url, headers=headers) as response:
                response.raise_for_status()
                if response.status_code == 200:
                    offset = 0
                elif response.status_code != 206 or not response.headers.get(
                    "content-range", ""
                ).startswith(f"bytes {offset}-"):
                    raise ValueError("Сервер вернул неверный диапазон файла.")
                start = time.monotonic()
                initial = offset
                with part.open("ab" if offset else "wb") as stream:
                    for chunk in response.iter_bytes(256 * 1024):
                        check(stop)
                        offset += len(chunk)
                        if offset > total:
                            raise ValueError("Размер загрузки отличается от ожидаемого.")
                        stream.write(chunk)
                        speed = (offset - initial) / max(0.1, time.monotonic() - start) / 1e6
                        report(
                            f"Загрузка · {target.name}\n{offset / 1e6:.1f} из {total / 1e6:.1f} МБ · {speed:.1f} МБ/с",
                            offset * 100 // total,
                        )
            if offset == total:
                break
        except httpx.HTTPError as error:
            status = getattr(getattr(error, "response", None), "status_code", "")
            if attempt == 3:
                raise RuntimeError(
                    f"Ошибка сети {status} · {type(error).__name__} · {target.name}. Повторите загрузку."
                ) from None
        if attempt == 3:
            raise RuntimeError("Неполная загрузка. Нажмите «Повторить» для докачки.")
        report(f"Связь прервалась · повтор {attempt + 1}/3", -1)
        stop.wait(2**attempt)
    source = target if target.exists() else part
    hasher = hashlib.sha256()
    with source.open("rb") as stream:
        while chunk := stream.read(2**20):
            check(stop)
            hasher.update(chunk)
            report("Проверка SHA-256 · " + target.name, min(100, stream.tell() * 100 // total))
    if hasher.hexdigest() != digest:
        if source == part:
            part.unlink()
            raise ValueError("Контрольная сумма неверна. Повторите загрузку " + target.name)
        raise ValueError(
            "Файл отличается от оригинала. Переместите его перед повтором: " + str(target)
        )
    if source == part:
        part.rename(target)


def unpack(tool, archive, destination, stop, report):
    report("Распаковка ComfyUI · подготовка", -1)
    with subprocess.Popen(
        [str(tool), "x", "-y", "-bsp1", "-bb1", "-sccUTF-8", str(archive), "-o" + str(destination)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as proc:
        last = time.monotonic()
        percent = -1
        tail = ""

        def read():
            nonlocal last, percent, tail
            import re

            while block := proc.stdout.read1(8192):
                last = time.monotonic()
                tail = (tail + block.decode("utf8", "replace"))[-512:]
                matches = re.findall(r"(\d{1,3})%", tail)
                if matches:
                    percent = min(100, int(matches[-1]))

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        try:
            while proc.poll() is None:
                check(stop)
                idle = int(time.monotonic() - last)
                if idle > 300:
                    raise RuntimeError(
                        "Распаковщик 5 минут не передавал прогресс. Проверьте диск и свободное место. Архив сохранён."
                    )
                report(
                    "Распаковка ComfyUI · 7-Zip\n"
                    + (
                        "Ожидание диска · " + str(idle) + " с"
                        if idle > 10
                        else tail.strip()[-106:].replace("\b", "")
                    ),
                    percent,
                )
                stop.wait(0.4)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            reader.join()
        if proc.returncode:
            raise RuntimeError(
                f"Ошибка распаковки {proc.returncode}. Архив сохранён. " + tail.strip()[-220:]
            )


def install(root: Path, engine, stop, report):
    cache = root / "studio-data" / "downloads"
    cache.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=30, follow_redirects=True, trust_env=False) as client:
        if engine:
            folder = packaged_comfy_dir(root)
            if not complete(folder) or (
                "ComfyUI-package" in folder.parts
                and not (folder / "update/update_comfyui_stable.bat").is_file()
            ):
                target = root / "engines" / "ComfyUI-verified"
                if target.exists():
                    raise ValueError(
                        "Неполная установка. Переместите папку и повторите: " + str(target)
                    )
                target.parent.mkdir(parents=True, exist_ok=True)
                tool = cache / "7zr.exe"
                archive = cache / ARCHIVE[0].split("/")[-1]
                partial = archive.with_name(archive.name + ".studio-part")
                required = 7_500_000_000
                if not archive.exists():
                    required += max(
                        0, ARCHIVE[1] - (partial.stat().st_size if partial.exists() else 0)
                    )
                if shutil.disk_usage(target.parent).free < required:
                    raise OSError(
                        f"Недостаточно места. Требуется около {required / 1e9:.2f} ГБ на диске установки."
                    )
                fetch(client, TOOL, tool, stop, report)
                fetch(client, ARCHIVE, archive, stop, report)
                check(stop)
                with tempfile.TemporaryDirectory(dir=target.parent, prefix=".comfy-") as staging:
                    unpack(tool, archive, Path(staging), stop, report)
                    folder = Path(staging) / "ComfyUI_windows_portable"
                    check(stop)
                    if not complete(folder):
                        raise RuntimeError("В архиве отсутствуют обязательные файлы ComfyUI.")
                    folder.rename(target)
                archive.unlink(missing_ok=True)
        for group, asset in ANIMA:
            fetch(client, asset, root / "models" / group / asset[0].split("/")[-1], stop, report)


def complete(folder):
    return all(
        (folder / name).is_file()
        for name in (
            "ComfyUI/main.py",
            "python_embeded/python.exe",
            "python_embeded/Lib/site-packages/torch/__init__.py",
        )
    )
