"""Workspace disk usage and candidates for manual cleanup."""

import os
import re
import shutil
from pathlib import Path

INSTALLER = re.compile(r"LocalAIStudio_Setup_v(\d+)\.(\d+)\.(\d+)_x64\.exe")
TEST_DIR = re.compile(
    r"install-verification-[0-9a-f]{32}|base-smoke-[0-9a-f]{32}|"
    r"portable-[a-z0-9-]+-smoke|QA (?:first|первый запуск) \d+|Проверка с нуля \d+"
)
BACKUP_DIR = re.compile(r"app-before-[a-z0-9-]+|(?:gallery|mode|preview)-backup-\d{14}")


def cleanup_candidates(root):
    root = root.resolve()
    data, release = root / "data", root / "release"
    tests, backups, installers = [], [], []
    if data.is_dir() and data.resolve() == data:
        for path in data.iterdir():
            if path.resolve() != path or path.is_junction() or not path.is_dir():
                continue
            if TEST_DIR.fullmatch(path.name):
                tests.append(path)
            elif BACKUP_DIR.fullmatch(path.name):
                backups.append(path)
    if release.is_dir() and release.resolve() == release:
        for path in release.iterdir():
            match = INSTALLER.fullmatch(path.name)
            if match and path.resolve() == path and path.is_file():
                installers.append((tuple(map(int, match.groups())), path))
    backups.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    installers.sort(reverse=True)
    return sorted(tests + backups[1:] + [path for _, path in installers[1:]])


def size_bytes(path, seen=None):
    seen = set() if seen is None else seen

    def measure(file):
        try:
            if file.is_symlink() or file.is_junction():
                return 0
            info = file.stat()
        except OSError:
            return 0
        key = (info.st_dev, info.st_ino)
        if info.st_nlink > 1:
            if key in seen:
                return 0
            seen.add(key)
        return info.st_size

    if path.is_file():
        return measure(path)
    total = 0
    if path.is_symlink() or path.is_junction():
        return total
    for directory, folders, files in os.walk(path):
        base = Path(directory)
        folders[:] = [name for name in folders if not (base / name).is_junction()]
        total += sum(measure(base / name) for name in files)
    return total


def disk_report(root, models=None):
    seen = set()
    groups = []
    for name in ("models", "engines", "studio-data", "release", "data", "dist", "_internal"):
        groups.append({"name": name, "bytes": size_bytes(root / name, seen)})
    external = None
    if models and models.resolve() != (root / "models").resolve():
        external = {"path": str(models)}
        try:
            external["free"] = shutil.disk_usage(models).free
            for folder in ("checkpoints", "loras"):
                external[folder] = size_bytes(models / folder, seen)
        except OSError:
            external["error"] = "Диск моделей недоступен. Проверьте подключение и путь."
    return {
        "external": external,
        "free": shutil.disk_usage(root).free,
        "groups": groups,
        "candidates": [
            {"name": path.relative_to(root).as_posix(), "bytes": size_bytes(path)}
            for path in cleanup_candidates(root)
        ],
    }
