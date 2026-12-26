import hashlib
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx

VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


async def latest(repository: str, current: str) -> dict | None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Ожидается имя репозитория owner/repo.")
    async with httpx.AsyncClient(timeout=20, trust_env=False) as http:
        reply = await http.get(f"https://api.github.com/repos/{repository}/releases/latest")
        if reply.status_code == 404:
            return None
        release = reply.raise_for_status().json()
    new, old = VERSION.fullmatch(release["tag_name"]), VERSION.fullmatch(current)
    if new and old and tuple(map(int, new.groups())) > tuple(map(int, old.groups())):
        return release
    return None


async def prepare_update(release: dict, directory: Path) -> Path:
    version = VERSION.fullmatch(release["tag_name"])
    if not version:
        raise ValueError("Некорректная версия релиза.")
    filename = f"LocalAIStudio_Setup_v{'.'.join(version.groups())}_x64.exe"
    assets = {asset["name"]: asset["browser_download_url"] for asset in release["assets"]}

    def download_url(name: str) -> str:
        value = assets.get(name, "")
        if not value.startswith("https://github.com/"):
            raise ValueError(f"В релизе отсутствует {name}.")
        return value

    async with httpx.AsyncClient(timeout=30, follow_redirects=True, trust_env=False) as http:
        checksums = (await http.get(download_url("SHA256SUMS.txt"))).raise_for_status().text
        expected = next(
            (
                line.split()[0].lower()
                for line in checksums.splitlines()
                if re.fullmatch(r"[\da-fA-F]{64}\s+\*?" + re.escape(filename), line.strip())
            ),
            None,
        )
        if expected is None:
            raise ValueError("В релизе отсутствует SHA-256 установщика.")
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / filename
        digest = hashlib.sha256()
        with NamedTemporaryFile(dir=directory, delete=False) as handle:
            staged = Path(handle.name)
            try:
                async with http.stream("GET", download_url(filename)) as response:
                    response.raise_for_status()
                    async for chunk in response.aiter_bytes(chunk_size=256 * 1024):
                        digest.update(chunk)
                        handle.write(chunk)
                handle.close()
                if digest.hexdigest() != expected:
                    raise ValueError("Контрольная сумма установщика не совпадает.")
                os.replace(staged, target)
            finally:
                handle.close()
                staged.unlink(missing_ok=True)
        return target
