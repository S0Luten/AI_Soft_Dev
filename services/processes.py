import asyncio
import os
import platform
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from app.config import Settings, atomic_write


class Processes:
    def __init__(self):
        self.owned: dict[str, subprocess.Popen] = {}

    async def start(self, engine: str, settings: Settings) -> None:
        if engine in self.owned and self.owned[engine].poll() is None:
            return
        env = os.environ.copy()
        env["OLLAMA_NO_CLOUD"] = "1"
        address = urlsplit(settings.comfy if engine == "comfy" else settings.ollama)
        cwd = None
        if engine == "comfy":
            if settings.comfy_dir is None:
                raise ValueError("Укажите каталог ComfyUI Portable.")
            cwd = settings.comfy_dir.resolve()
            script = cwd / "ComfyUI" / "main.py"
            python = cwd / "python_embeded" / "python.exe"
            if not (python.is_file() and script.is_file()):
                raise ValueError("Ожидаются python_embeded/python.exe и ComfyUI/main.py.")
            arguments = [
                str(python),
                "-s",
                str(script),
                "--windows-standalone-build",
                "--disable-all-custom-nodes",
                "--listen",
                address.hostname or "127.0.0.1",
                "--port",
                str(address.port or 8188),
            ]
            if settings.low_vram:
                arguments += ["--lowvram"]
            if settings.comfy_model_paths:
                paths = settings.comfy_model_paths.resolve()
                if not paths.is_file():
                    raise ValueError("Файл extra_model_paths.yaml не найден.")
                arguments += ["--extra-model-paths-config", str(paths)]
            if settings.comfy_lora_dir:
                arguments += ["--extra-model-paths-config", str(stage_lora_config(settings))]
        else:
            executable = settings.ollama_exe or find_ollama()
            if executable is None or not executable.is_file():
                raise ValueError("Укажите путь к ollama.exe.")
            arguments = [str(executable.resolve()), "serve"]
            env["OLLAMA_HOST"] = address.netloc
            if settings.ollama_models:
                env["OLLAMA_MODELS"] = str(settings.ollama_models.resolve())
        settings.logs.mkdir(parents=True, exist_ok=True)
        with (settings.logs / f"{engine}-process.log").open("ab") as log:
            launch = asyncio.create_task(
                asyncio.to_thread(
                    subprocess.Popen,
                    arguments,
                    cwd=cwd,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            )
            try:
                self.owned[engine] = await asyncio.shield(launch)
            except asyncio.CancelledError:
                self.owned[engine] = await launch
                raise

    async def close(self) -> None:
        def stop(process: subprocess.Popen) -> None:
            if process.poll() is not None:
                return
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

        await asyncio.gather(*(asyncio.to_thread(stop, process) for process in self.owned.values()))


def find_ollama() -> Path | None:
    executable = shutil.which("ollama")
    if executable:
        return Path(executable)
    candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"
    return candidate if candidate.is_file() else None


def stage_lora_config(settings: Settings) -> Path:
    directory = settings.comfy_lora_dir
    if directory is None or not directory.is_dir():
        raise ValueError("Указанная папка LoRA не найдена.")
    config = settings.cache.resolve() / "studio-lora-path.yaml"
    content = {"local_ai_studio_loras": {"base_path": str(directory.resolve()), "loras": "."}}
    atomic_write(config, yaml.safe_dump(content, allow_unicode=True).encode("utf-8"))
    return config


def diagnostics(path: Path) -> str:
    pieces = [
        platform.platform(),
        os.environ.get("PROCESSOR_IDENTIFIER", platform.machine()),
        f"Free space: {shutil.disk_usage(path.anchor or Path.cwd()).free / 2**30:.1f} GiB",
    ]
    for command in (
        ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv"],
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB",
        ],
    ):
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                timeout=8,
                text=True,
                errors="replace",
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode == 0:
                pieces.append(result.stdout.strip())
        except (OSError, subprocess.TimeoutExpired):
            pass
    return "\n".join(pieces)
