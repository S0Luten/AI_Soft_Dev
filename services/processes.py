import asyncio
import os
import platform
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from app.config import COMFY_MODEL_DIRS, Settings, atomic_write, prepare_model_dirs


class Processes:
    def __init__(self):
        self.owned: dict[str, subprocess.Popen] = {}
        self.ollama_location = None

    async def start(self, engine: str, settings: Settings) -> None:
        if engine in self.owned and self.owned[engine].poll() is None:
            return
        env = os.environ.copy()
        env["OLLAMA_NO_CLOUD"] = "1"
        cache = settings.cache.resolve()
        temporary = cache / "temp"
        temporary.mkdir(parents=True, exist_ok=True)
        env["TEMP"] = env["TMP"] = str(temporary)
        env["HF_HOME"] = str(cache / "huggingface")
        env["TORCH_HOME"] = str(cache / "torch")
        address = urlsplit(settings.comfy if engine == "comfy" else settings.ollama)
        cwd = None
        if engine == "comfy":
            if settings.comfy_dir is None:
                raise ValueError("Укажите каталог ComfyUI Portable.")
            cwd = settings.comfy_dir.resolve()
            script = cwd / "ComfyUI" / "main.py"
            python = cwd / "python_embeded" / "python.exe"
            standalone = python.is_file()
            if not standalone:
                python = cwd / "python_embeded" / "Scripts" / "python.exe"
            if not (python.is_file() and script.is_file()):
                raise ValueError("В папке ComfyUI не найдены окружение Python или ComfyUI/main.py.")
            arguments = [
                str(python),
                "-s",
                str(script),
                "--disable-auto-launch",
                "--disable-all-custom-nodes",
                "--listen",
                address.hostname or "127.0.0.1",
                "--port",
                str(address.port or 8188),
            ]
            if settings.live_preview:
                arguments += ["--preview-method", "latent2rgb", "--preview-size", "256"]
            if settings.ip_adapter:
                arguments += ["--whitelist-custom-nodes", "ComfyUI_IPAdapter_plus"]
            if standalone:
                arguments += ["--windows-standalone-build"]
            if settings.comfy_cpu:
                arguments += ["--cpu"]
            elif settings.low_vram:
                arguments += ["--lowvram"]
            if settings.comfy_models is not None:
                prepare_model_dirs(settings)
                arguments += ["--extra-model-paths-config", str(stage_model_config(settings))]
                for flag, folder in (
                    ("--input-directory", "comfy-input"),
                    ("--output-directory", "comfy-output"),
                    ("--user-directory", "comfy-user"),
                ):
                    managed = cache / folder
                    managed.mkdir(parents=True, exist_ok=True)
                    arguments += [flag, str(managed)]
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
            cwd = executable.resolve().parent
            if settings.offline:
                env["OLLAMA_NO_CLOUD"] = "1"
            env["OLLAMA_HOST"] = address.netloc
            if settings.ollama_models:
                settings.ollama_models.mkdir(parents=True, exist_ok=True)
                env["OLLAMA_MODELS"] = str(settings.ollama_models.resolve())
                if os.name == "nt":
                    profile = cache / "ollama-profile"
                    profile.mkdir(parents=True, exist_ok=True)
                    env["USERPROFILE"] = str(profile)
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
                if engine == "ollama":
                    self.ollama_location = (settings.ollama, settings.ollama_models)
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


def stage_model_config(settings: Settings) -> Path:
    directory = settings.comfy_models
    if directory is None:
        raise ValueError("Укажите общий каталог моделей.")
    config = settings.cache.resolve() / "studio-model-paths.yaml"
    content = {
        "local_ai_studio": {
            "base_path": str(directory.resolve()),
            "is_default": True,
            **{folder: folder for folder in COMFY_MODEL_DIRS},
            "diffusion_models": "diffusion_models\ncheckpoints",
        }
    }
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
