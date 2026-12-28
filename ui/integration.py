import asyncio
from pathlib import Path
from threading import Event

import httpx
from PySide6.QtWidgets import QFileDialog

from app.config import COMFY_MODEL_DIRS
from clients.gguf import register_gguf
from services.integration import ENGINES, WEIGHTS, Stopped, copy_resources, destination

KINDS = (
    "checkpoints",
    "diffusion_models",
    "text_encoders",
    "loras",
    "comfy",
    "ollama",
    "library",
    "vae",
    "controlnet",
    "upscale_models",
    "embeddings",
)


class Integration:
    def __init__(self, window):
        self.window = window
        self.stop = Event()
        self.progress = {}
        self.result = ""
        self.error = False
        self.kind = ""
        self.last_settings = None
        self.paths = {}

    def state(self):
        if self.last_settings is not self.window.settings:
            self.last_settings = self.window.settings
            for kind in KINDS:
                try:
                    self.paths[kind] = str(destination(self.window.settings, kind))
                except ValueError:
                    self.paths[kind] = ""
        return dict(
            paths=self.paths,
            kind=self.kind,
            busy=self.busy,
            progress=self.progress,
            result=self.result,
            error=self.error,
            first=self.window.settings.first_run,
        )

    @property
    def busy(self):
        task = self.window.integration_task
        return bool(task and not task.done())

    def report(self, name, done, total, count):
        self.progress = dict(name=name, done=done, total=total, count=count)

    def choose(self, kind, mode, dropped=None):
        if self.busy or kind not in KINDS or mode not in {"folder", "file", "open"}:
            return
        window = self.window
        try:
            target = destination(window.settings, kind)
            if mode == "open":
                target.mkdir(parents=True, exist_ok=True)
                window.open_path(target)
                return
            field = {"comfy": "comfy_dir", "ollama": "ollama_exe", "library": "ollama_models"}.get(
                kind, "comfy_models"
            )
            if window.preferences.fields[field].text().strip() != str(
                getattr(window.settings, field)
            ):
                raise ValueError("Путь изменён. Сохраните основные настройки перед копированием.")
            if window.archive_task and not window.archive_task.done():
                raise ValueError("Дождитесь завершения работы с архивом.")
            if dropped:
                names = dropped
            elif mode == "folder":
                folder = QFileDialog.getExistingDirectory(window, "Выберите исходную папку")
                names = [folder] if folder else []
            elif kind in COMFY_MODEL_DIRS:
                pattern = " ".join("*" + ext for ext in WEIGHTS)
                names, _ = QFileDialog.getOpenFileNames(
                    window, "Выберите файлы моделей", "", f"Веса ({pattern})"
                )
            elif kind in {"library", "ollama"}:
                pattern = "GGUF (*.gguf)" if kind == "library" else "Ollama (ollama.exe)"
                name, _ = QFileDialog.getOpenFileName(window, "Выберите файл", "", pattern)
                names = [name] if name else []
            else:
                return
            if not names:
                return
            self.stop.clear()
            self.kind = kind
            self.error = False
            self.result = ""
            self.progress = {"name": "Проверка файлов и места на диске"}
            window.integration_task = window.spawn(
                self.install(kind, [Path(n) for n in names], mode)
            )
        except (ValueError, OSError) as exc:
            self.error = True
            self.result = str(exc)

    def transfer(self, kind, paths, mode, settings, managed):
        if kind == "library" and mode == "file":
            if not managed:
                raise ValueError(
                    "Запустите Ollama кнопкой «Запустить движки» в Studio. Закройте сторонний сервер на этом порту."
                )
            with httpx.Client(base_url=settings.ollama, trust_env=False, timeout=300) as http:
                tag = register_gguf(http, paths[0], self.stop, self.report)
            return f"Добавлена модель {tag}. Выберите её в основных настройках."
        copied, skipped = copy_resources(settings, kind, paths, self.stop, self.report)
        message = f"Скопировано файлов — {copied}. Пропущено совпадений по имени — {skipped}."
        if kind == "checkpoints" and copied:
            message += " Выберите модель в списке ниже после запуска ComfyUI."
        if kind in ENGINES:
            message += " Нажмите «Запустить движки»."
        return message

    async def install(self, kind, paths, mode):
        window = self.window
        process = window.processes.owned.get("ollama")
        managed = (
            process is not None
            and process.poll() is None
            and window.processes.ollama_location
            == (window.settings.ollama, window.settings.ollama_models)
        )
        worker = asyncio.create_task(
            asyncio.to_thread(self.transfer, kind, paths, mode, window.settings, managed)
        )
        try:
            self.result = await asyncio.shield(worker)
        except asyncio.CancelledError:
            self.stop.set()
            await asyncio.gather(worker, return_exceptions=True)
            raise
        except Stopped:
            self.result = "Остановлено. Полностью скопированные файлы сохранены."
        except httpx.HTTPError as error:
            self.error = True
            self.result = "Не удалось добавить GGUF. Проверьте Ollama и совместимость файла."
            if isinstance(error, httpx.HTTPStatusError):
                self.result += " " + error.response.text[:220]
        except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
            self.error = True
            self.result = str(error)
        if kind not in ENGINES and not self.error and not window.closing.is_set():
            self.progress = {"name": "Обновление списков моделей"}
            await window.discover()
        self.progress = {}
        window.statusBar().showMessage(self.result, 8000)
