import asyncio
import base64
import hashlib
import io
import json
from functools import partial
from pathlib import Path

import httpx
from PIL import Image
from PySide6.QtCore import QFile, QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
    QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
)

from app.config import atomic_write
from app.paths import resource
from app.prompt_defaults import PRESETS, apply_defaults, automatic_negative, without_style
from app.prompt_profiles import generation_preset, prompt_profile
from app.schema import Lora
from app.version import VERSION
from clients.downloads import CATALOG, pull
from clients.llamacpp import inventory
from services.character_cards import read_character_card
from services.chat_json import Cast, export_history, import_history
from services.disk_space import cleanup_candidates, disk_report
from services.lightweight import compatibility
from services.references import MAX_SELECTION
from services.resources import sample
from services.workflow import choices
from ui.dialog import show_dialog
from ui.generation import RESOLUTIONS
from ui.integration import Integration
from ui.mask import draw_mask


def combo_names(combobox: QComboBox) -> list[str]:
    return [combobox.itemText(index) for index in range(combobox.count())]


class AssetsOnly(QWebEngineUrlRequestInterceptor):
    def __init__(self, directory: Path, parent: QObject):
        super().__init__(parent)
        self.directory = directory.resolve()

    def interceptRequest(self, info) -> None:
        url = info.requestUrl()
        if url.scheme() in {"qrc", "data"}:
            return
        if not url.isLocalFile() or not Path(url.toLocalFile()).resolve().is_relative_to(
            self.directory
        ):
            info.block(True)


def thumbnail(path, limit=360):
    try:
        with Image.open(path) as image:
            image.thumbnail((limit, limit))
            stream = io.BytesIO()
            image.convert("RGB").save(stream, "JPEG", quality=86)
            return "data:image/jpeg;base64," + base64.b64encode(stream.getvalue()).decode("ascii")
    except (OSError, ValueError, Image.DecompressionBombError):
        return ""


class StudioView(QWebEngineView):
    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if urls and all(url.isLocalFile() for url in urls):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        elif not urls:
            super().dragEnterEvent(event)
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            self.dragEnterEvent(event)
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.bridge.window.spawn(self.bridge.drop_files(paths))
        elif not event.mimeData().hasUrls():
            super().dropEvent(event)


class StudioBridge(QObject):
    thumbnailReady = Signal(str, str)

    def import_card(self, path, slot):
        card = read_character_card(Path(path))
        if any(c.name.casefold() == card.name.casefold() for c in self.window.project.characters):
            raise ValueError("Персонаж с таким именем уже есть. Выберите его в списке.")
        self.window.save_character(card.model_dump())
        if slot is not None:
            self.chat(slot, "character", card.name)

    async def drop_files(self, paths):
        ext = {p.suffix.lower() for p in paths}
        if not all(p.is_file() for p in paths):
            raise ValueError("Перетащите файлы. Для папок используйте стартовую интеграцию.")
        options = {}
        if len(paths) == 1:
            if ext <= {".png", ".jpg", ".jpeg", ".webp"}:
                options["Открыть в редакторе"] = "editor"
                options["Получить промпт из изображения"] = "prompt"
            if ext <= {".png", ".json"}:
                options["Импортировать карточку персонажа"] = "card"
            if ext == {".gguf"}:
                options["Установить GGUF в Ollama"] = "library"
        if ext <= {".safetensors", ".ckpt", ".pt", ".pth", ".bin"}:
            options = {
                "Основная модель · checkpoint": "checkpoints",
                "LoRA": "loras",
                "VAE": "vae",
                "Diffusion model": "diffusion_models",
                "Текстовый энкодер": "text_encoders",
                "ControlNet": "controlnet",
                "Апскейлер": "upscale_models",
                "Embedding": "embeddings",
            }
        if not options:
            raise ValueError(
                "Перетащите одно изображение, карточку PNG/JSON, GGUF или веса одного типа."
            )
        dialog = QInputDialog(self.window)
        dialog.setWindowTitle("Импорт файлов")
        dialog.setLabelText(f"Файлов — {len(paths)}. Выберите действие")
        dialog.setComboBoxItems(list(options))
        dialog.setCancelButtonText("Отмена")
        dialog.setOkButtonText("Продолжить")
        try:
            if not await show_dialog(dialog):
                return
            action = options[dialog.textValue()]
        finally:
            dialog.deleteLater()
        w = self.window
        if action == "card":
            self.import_card(paths[0], self.active_chat if self.page == "roleplay" else None)
            if self.page != "roleplay":
                self.page = "project"
        elif action == "editor":
            with Image.open(paths[0]) as image:
                image.verify()
            w.source = paths[0]
            w.mask = None
            w.editor_mask.clear()
            w.editor_source.setText(str(paths[0]))
            self.page = "editor"
        elif action == "prompt":
            w.request_image_prompt(paths[0])
        else:
            if self.integration.busy:
                raise ValueError("Дождитесь окончания копирования.")
            self.integration.choose(action, "file", paths)
            self.page = "settings"
            self.setup_revision += 1

    def cover_path(self, name):
        folder = self.window.project_path(self.window.project_mode) / (
            "model-previews" if name.startswith("checkpoint:") else "lora-previews"
        )
        return folder / (hashlib.sha256(name.encode()).hexdigest() + ".jpg")

    def valid_cover(self, name):
        if name.startswith("checkpoint:"):
            return name[11:] in combo_names(self.window.form.fields["checkpoint"])
        return any(rule.name == name for rule in self.window.lora_rules)

    def assign_cover(self, name):
        if not self.window.result or not self.valid_cover(name):
            raise ValueError("Выберите изображение и доступную LoRA.")
        image = thumbnail(self.window.result)
        if not image:
            raise ValueError("Не удалось прочитать результат.")
        path = self.cover_path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, base64.b64decode(image.split(",", 1)[1]))
        self.cover_versions[name] = self.cover_versions.get(name, 0) + 1

    @Slot(str)
    def requestThumbnail(self, identifier):
        if identifier.startswith("cover:"):
            if identifier.count(":") < 3:
                return
            _, mode, _, name = identifier.split(":", 3)
            if str(int(self.window.project_mode)) == mode and self.valid_cover(name):
                path = self.cover_path(name)
                if (
                    not path.is_file()
                    and getattr(self, "cover_library", None) is self.window.library
                ):
                    if name in self.examples:
                        candidate = Path(self.examples[name])
                        root = self.window.library.path.resolve().parent
                        if candidate.is_absolute():
                            path = candidate
                        elif (root / candidate).resolve().is_relative_to(root):
                            path = root / candidate
                self.window.spawn(self.load_thumbnail(identifier, path, self.window.library))
            return
        gallery = self.window.gallery
        for index in range(gallery.count()):
            row = gallery.item(index).data(Qt.ItemDataRole.UserRole)
            if row["id"] == identifier.removeprefix("full:") and row["path"]:
                self.window.spawn(self.load_thumbnail(identifier, row["path"], self.window.library))
                break

    async def load_thumbnail(self, identifier, path, library):
        async with self.thumbnail_limit:
            if library is self.window.library and (
                self.page in {"gallery", "home"} or identifier.startswith("cover:")
            ):
                data = await asyncio.to_thread(
                    thumbnail, path, 3072 if identifier.startswith("full:") else 360
                )
                if library is self.window.library:
                    self.thumbnailReady.emit(identifier, data)

    def __init__(self, window, stack: QStackedWidget):
        super().__init__(stack)
        self.window, self.stack = window, stack
        self.hardware = {}
        self.measuring = False
        self.restore_warning = ""
        self.previous_busy = False
        self.restarted = {}
        self.draft_timer = QTimer(self)
        self.draft_timer.setSingleShot(True)
        self.draft_timer.timeout.connect(self.save_draft)
        self.download_task = None
        self.download = {}
        self.setup_revision = 0
        self.disk_usage = None
        self.disk_busy = False
        self.cover_versions = {}
        self.thumbnail_limit = asyncio.Semaphore(2)
        self._preview_path = None
        self._preview_data = ""
        self.page = (
            "home" if window.layout_settings.value("home", False, type=bool) else "generation"
        )
        self.integration = Integration(window)
        self.active_chat = 1
        self.actions = {
            "compose": window.compose_prompt,
            "generate": window.enqueue,
            "generate_clean": window.generate_without_loras,
            "variants": lambda: window.enqueue(
                window.prepare_generation().model_copy(
                    update={"seed": -1, "batch_size": 1, "batch_count": 4}
                )
            ),
            "regenerate": window.regenerate_result,
            "same_seed_variant": window.variant_with_same_seed,
            "refine": window.refine_result,
            "upscale_result": self.upscale_result,
            "release_vram": lambda: window.spawn(self.release_vram()),
            "cancel": lambda: window.spawn(window.cancel()),
            "discover": lambda: window.spawn(window.discover()),
            "start": lambda: window.spawn(window.start_engines()),
            "loras": lambda: window.spawn(window.edit_loras()),
            "lora_folder": window.open_lora_folder,
            "models_folder": lambda: window.open_path(window.settings.comfy_models),
            "image_prompt": window.pick_prompt_image,
            "copy_image": window.copy_image,
            "open_image": lambda: window.open_path(window.result),
            "theme": window.toggle_theme,
            "mode": window.form.adult_mode.toggle,
            "discuss": window.open_discussion,
            "seed_lock": window.lock_seed,
            "retry": window.retry,
            "resume_queue": window.resume_queue,
            "preflight": lambda: window.spawn(window.check_preflight()),
            "check_frame": window.start_frame_check,
            "audit_prompt": window.start_prompt_audit,
            "catalogue": partial(self.native, 2),
            "gallery_refresh": lambda: window.spawn(window.load_gallery()),
            "pick_source": partial(window.select_file, "source"),
            "draw_mask": partial(draw_mask, window),
            "pick_mask": partial(window.select_file, "mask"),
            "img2img": partial(window.submit_edit, "img2img"),
            "inpaint": partial(window.submit_edit, "inpaint"),
            "upscale": partial(window.submit_edit, "upscale"),
            "transform": window.transform_image,
            "open_source": lambda: window.open_path(window.source),
            "compare": lambda: window.spawn(window.compare_images()),
            "source_prompt": lambda: window.request_image_prompt(window.source),
            "settings_save": window.save_preferences,
            "settings_diagnostics": lambda: window.spawn(window.show_diagnostics()),
            "settings_update": lambda: window.spawn(window.update_check()),
            "browse_loras": window.preferences.browse_lora_dir,
        }

    async def scan_disk(self, selected=None):
        self.disk_busy = True
        root = self.window.workspace
        try:
            if selected:
                paths = await asyncio.to_thread(cleanup_candidates, root)
                wanted = set(selected)
                paths = [path for path in paths if path.relative_to(root).as_posix() in wanted]
                if (
                    paths
                    and QMessageBox.question(
                        self.window, "Очистка", f"Переместить в корзину объектов: {len(paths)}?"
                    )
                    == QMessageBox.StandardButton.Yes
                ):
                    failed = sum(
                        not QFile(str(path)).moveToTrash()
                        for path in paths
                        if path.resolve() == path and not path.is_junction()
                    )
                    self.window.statusBar().showMessage(
                        f"В корзину: {len(paths) - failed}. Ошибок: {failed}."
                    )
            self.disk_usage = await asyncio.to_thread(
                disk_report, root, self.window.settings.comfy_models
            )
        finally:
            self.disk_busy = False

    async def measure(self):
        try:
            from clients.runtime import adaptive_context, commit_free

            self.hardware = await asyncio.to_thread(sample)
            free = commit_free()
            if free is not None:
                self.hardware.update(
                    commitFree=round(free, 1),
                    chatCap=adaptive_context(self.window.settings.roleplay_context, free),
                )
        finally:
            self.measuring = False

    def save_draft(self):
        w = self.window
        if w.closing.is_set() or w.project_mode != self.draft_mode:
            return
        try:
            w.save_project()
        except (ValueError, OSError) as exc:
            w.error(exc)

    async def recover_engine(self, engine):
        w = self.window
        w.statusBar().showMessage(f"{engine}: восстанавливаю остановившийся движок…")
        await w.processes.start(engine, w.settings)
        await asyncio.sleep(5)
        if not w.closing.is_set():
            await w.discover()

    async def monitor(self):
        while not self.window.closing.is_set():
            if self.window.layout_settings.value("monitor_gpu", False, type=bool):
                if not self.measuring:
                    self.measuring = True
                    await self.measure()
            w = self.window
            busy = bool(w.worker and not w.worker.done())
            if (
                self.previous_busy
                and not busy
                and not w.pending
                and not w.gpu_lock.locked()
                and w.layout_settings.value("autoFree", False, type=bool)
            ):
                await self.release_vram()
            self.previous_busy = busy
            if (
                w.layout_settings.value("recover", False, type=bool)
                and not getattr(w, "engines_starting", False)
                and not w.closing.is_set()
            ):
                for engine, proc in list(w.processes.owned.items()):
                    now = asyncio.get_running_loop().time()
                    history = [t for t in self.restarted.get(engine, []) if now - t < 600]
                    self.restarted[engine] = history
                    if (
                        proc.poll() not in (0, None)
                        and len(history) < 2
                        and (not history or now - history[-1] >= 60)
                        and not w.gpu_lock.locked()
                    ):
                        self.restarted[engine] = [*history, now]
                        w.spawn(self.recover_engine(engine))
            await asyncio.sleep(5)

    def restore_frame(self, row):
        from app.schema import Generation
        from services.workflow import checkpoints, choices

        w = self.window
        recipe = Generation.model_validate_json(row["metadata"])
        required = [(recipe.checkpoint, checkpoints(w.nodes))]
        required.append((recipe.vae, choices(w.nodes, "VAELoader", "vae_name")))
        available = choices(w.nodes, "LoraLoader", "lora_name")
        required.extend((item.name, available) for item in recipe.loras if item.enabled)
        import re

        from app.prompt_profiles import is_anima

        root = w.settings.comfy_models
        if root:
            embeds = {f.stem.casefold() for f in (root / "embeddings").glob("*.safetensors")}
            for name in re.findall(
                r"embedding:([^,():\s]+)", recipe.positive + "," + recipe.negative, flags=re.I
            ):
                if name.removesuffix(".safetensors").casefold() not in embeds:
                    required.append((name, []))
        if is_anima(recipe.checkpoint):
            required[0] = (recipe.checkpoint, choices(w.nodes, "UNETLoader", "unet_name"))
            required.extend(
                [
                    ("qwen_3_06b_base.safetensors", choices(w.nodes, "CLIPLoader", "clip_name")),
                    (
                        recipe.vae or "qwen_image_vae.safetensors",
                        choices(w.nodes, "VAELoader", "vae_name"),
                    ),
                ]
            )
        missing = list(
            dict.fromkeys(name for name, options in required if name and name not in options)
        )
        if missing:
            self.restore_warning = "Проверьте подключение ComfyUI и файлы: " + ", ".join(missing)
            return
        w.restore_generation(recipe.model_dump())
        self.restore_warning = ""
        self.page = "generation"

    def open_gguf(self):
        path = self.window.workspace / "models" / "gguf"
        path.mkdir(parents=True, exist_ok=True)
        self.window.open_path(path)

    async def download_model(self, name):
        window = self.window
        self.download = {"name": name, "status": "Подключение…"}

        def progress(status, done, total):
            self.download.update(status=status, done=done, total=total)

        try:
            process = window.processes.owned.get("ollama")
            if (
                not process
                or process.poll() is not None
                or window.processes.ollama_location
                != (window.settings.ollama, window.settings.ollama_models)
            ):
                raise ValueError(
                    "Запустите локальную Ollama через кнопку «Запустить движки» в Studio."
                )
            async with window.http(window.settings.ollama) as http:
                await pull(http, name, progress)
            progress("Установлено", 0, 0)
            await window.discover()
        except asyncio.CancelledError:
            progress("Отменено", 0, 0)
            raise
        except (ValueError, httpx.HTTPError, OSError) as exc:
            progress(str(exc)[:240], 0, 0)

    def native(self, index: int) -> None:
        self.window.tabs.setCurrentIndex(index)
        self.stack.setCurrentIndex(0)

    @Slot(result=str)
    def state(self) -> str:
        window, form = self.window, self.window.form
        if window.closing.is_set():
            return ""
        window.react_ready.set()
        if not any(chat.slot == self.active_chat for chat in window.roleplay.chats):
            self.active_chat = window.roleplay.chats[0].slot
        fields = {}
        for key, field in form.fields.items():
            if isinstance(field, QComboBox):
                fields[key] = field.currentText()
            elif isinstance(field, QPlainTextEdit):
                fields[key] = field.toPlainText()
            elif isinstance(field, QLineEdit):
                fields[key] = field.text()
            else:
                fields[key] = field.value()
        import time

        info = {}
        root = window.settings.comfy_models
        weight_gib = 0
        detected = ""
        if root and self.page == "generation":
            from services.lora_matching import architecture, file_signature

            key = (root, fields["checkpoint"], int(time.monotonic() // 6))
            if getattr(self, "checkpoint_info_key", None) != key:
                name = Path(fields["checkpoint"])
                if (
                    not name.anchor
                    and ".." not in name.parts
                    and name.suffix.lower() == ".safetensors"
                ):
                    for folder in ("checkpoints", "diffusion_models"):
                        path = root / folder / name
                        if sig := file_signature(path):
                            weight_gib = sig[1] / 1024**3
                            detected = architecture(path, sig)
                            break
                self.checkpoint_info_key = key
                self.checkpoint_info = weight_gib, detected
            weight_gib, detected = self.checkpoint_info
            if getattr(self, "embedding_key", None) != key:
                self.embedding_info = {
                    p.stem: compatibility(p, fields["checkpoint"])
                    for p in (root / "embeddings").glob("*.safetensors")
                    if p.stem not in ("ZSA_IL_POS_V2", "ZSA_IL_NEG_V2") and "," not in p.stem
                }
                self.embedding_key = key
            info = self.embedding_info
        catalog = choices(window.nodes, "LoraLoader", "lora_name")
        if catalog != [rule.name for rule in window.lora_rules]:
            window.refresh_lora_rules()
        from services.lora_matching import topic_for

        chats = [
            {
                "slot": chat.slot,
                "context": chat.context.toPlainText(),
                "character": window.layout_settings.value(chat.character_key, "", type=str),
                "cast": chat.cast().model_dump()
                if self.page == "roleplay" and chat.slot == self.active_chat
                else None,
                "variants": getattr(chat, "variants", [])
                if self.page == "roleplay" and chat.slot == self.active_chat
                else [],
                "draft": chat.message.toPlainText(),
                "busy": not chat.send.isEnabled(),
                "status": chat.status.text(),
                "partial": chat.partial,
                "title": window.layout_settings.value(chat.character_key + "_title", "", type=str),
                "recap": chat.store.recap(chat.slot)[1]
                if self.page == "roleplay" and chat.slot == self.active_chat
                else "",
                "chatCpu": window.layout_settings.value(
                    chat.character_key + "_cpu", window.settings.cpu, type=bool
                ),
                "replyLength": window.layout_settings.value(
                    chat.character_key + "_length", "detailed", type=str
                ),
                "memoryHits": getattr(chat, "memory_hits", []),
                "contextStats": getattr(chat, "context_stats", {}),
                "autoMemory": window.layout_settings.value(
                    chat.character_key + "_auto", True, type=bool
                ),
                "scene": window.layout_settings.value(chat.character_key + "_scene", "", type=str),
                "memory": window.layout_settings.value(
                    chat.character_key + "_memory", "", type=str
                ),
                "count": chat.store.count(chat.slot)
                if self.page == "roleplay" and chat.slot == self.active_chat
                else 0,
                "history": chat.store.history(chat.slot, chat.history_limit)
                if self.page == "roleplay" and chat.slot == self.active_chat
                else [],
                "model": chat.model.currentData() or "",
                "models": [
                    [chat.model.itemText(i), chat.model.itemData(i)]
                    for i in range(chat.model.count())
                ],
            }
            for chat in window.roleplay.chats
        ]
        if getattr(self, "quality_path", None) != window.result:
            self.quality_path = window.result
            self.quality_warning = ""
            if window.result:
                try:
                    with Image.open(window.result) as image:
                        self.quality_warning = json.loads(
                            image.info.get("Local AI Studio", "{}")
                        ).get("warning", "")
                except (OSError, ValueError, TypeError, AttributeError):
                    pass
        feedback_key = (
            window.library,
            fields["checkpoint"],
            window.gallery.count(),
            getattr(window, "result_revision", 0),
        )
        if getattr(self, "feedback_key", None) != feedback_key:
            self.feedback = window.library.feedback(fields["checkpoint"])
            self.feedback["performance"] = window.library.performance(fields["checkpoint"])
            self.examples = self.feedback.pop("_examples", {})
            self.cover_library = window.library
            self.feedback_key = feedback_key
        return json.dumps(
            {
                "qualityWarning": getattr(self, "quality_warning", ""),
                "feedback": self.feedback,
                "version": VERSION,
                "recentErrors": [
                    item
                    for item in getattr(window, "recent_errors", [])
                    if item["mode"] == window.project_mode
                ],
                "recoveries": {k: len(v) for k, v in self.restarted.items()},
                "page": self.page,
                "setupRevision": self.setup_revision,
                "diskUsage": self.disk_usage if self.page == "settings" else None,
                "diskBusy": self.disk_busy,
                "comfyReady": bool(window.nodes),
                "startingEngines": getattr(window, "engines_starting", False),
                "coverVersions": self.cover_versions if self.page == "models" else {},
                "completed": window.completed_frames[window.project_mode],
                "layout": window.layout_settings.value("desktop_layout", "{}", type=str),
                "stars": window.layout_settings.value(
                    f"favorites_{window.project_mode}", "[]", type=str
                ),
                "hardware": self.hardware,
                "measuring": self.measuring,
                "monitorGpu": window.layout_settings.value("monitor_gpu", False, type=bool),
                "restoreWarning": self.restore_warning,
                "notebook": window.layout_settings.value(
                    "notebook_" + str(window.project_mode), "{}", type=str
                ),
                "catalog": CATALOG if self.page == "models" else {},
                "directModels": list(inventory(window.workspace)) if self.page == "models" else [],
                "download": self.download,
                "downloading": bool(self.download_task and not self.download_task.done()),
                "theme": window.settings.theme,
                "fields": fields,
                "tagTarget": prompt_profile(fields["checkpoint"], tags=True).tag_count,
                "checkpointProfile": prompt_profile(fields["checkpoint"]).name,
                "generationPreset": generation_preset(fields["checkpoint"]),
                "creative": window.layout_settings.value("creative_prompt", False, type=bool),
                "style": form.style.text(),
                "promptModel": form.prompt_model.currentData() or "",
                "effectivePromptModel": window.prompt_model(),
                "visionMode": window.layout_settings.value("vision_mode", "detailed", type=str),
                "offline": window.settings.offline,
                "ggufEngine": bool(
                    window.workspace
                    and (window.workspace / "engines/llama.cpp/llama-server.exe").is_file()
                ),
                "imageEngine": bool(
                    window.settings.comfy_dir
                    and (window.settings.comfy_dir / "ComfyUI/main.py").is_file()
                ),
                "visionModel": window.preferences.fields["vision_model"].currentText(),
                "archives": [
                    Path(x).name
                    for x in window.layout_settings.value(
                        "archives_" + str(window.project_mode), [], type=list
                    )
                ]
                if self.page == "home"
                else [],
                "negativeAuto": ", ".join(
                    automatic_negative(
                        fields["positive"],
                        fields["checkpoint"],
                        form.style.text(),
                        fields["negative"],
                    )
                )
                if self.page == "generation"
                else "",
                "weightGiB": weight_gib,
                "architecture": detected,
                "checkpoints": combo_names(form.fields["checkpoint"]),
                "textModels": [
                    form.prompt_model.itemData(i) for i in range(1, form.prompt_model.count())
                ],
                "options": {
                    key: combo_names(form.fields[key]) for key in ("sampler", "scheduler", "vae")
                },
                "resolutions": RESOLUTIONS,
                "automatic": form.automatic.isChecked(),
                "tags": form.tags.isChecked(),
                "adult": window.adult_art,
                "explicit": window.explicit_art,
                "loras": [lora.model_dump() for lora in form.configured_loras],
                "zsa": window.zsa,
                "embeddingPos": bool(
                    window.settings.comfy_models
                    and (
                        window.settings.comfy_models / "embeddings" / "ZSA_IL_POS_V2.safetensors"
                    ).is_file()
                ),
                "embeddings": sorted(info),
                "embeddingInfo": info,
                "ipReady": "IPAdapterAdvanced" in window.nodes,
                "packs": window.layout_settings.value(
                    f"packs_{window.project_mode}", "[]", type=str
                )
                if self.page == "generation"
                else "[]",
                "personalProfile": window.personal_profile(fields["checkpoint"])
                if self.page == "generation"
                else {},
                "embeddingSelection": window.embedding_selection.get(fields["checkpoint"], {}),
                "loraScale": window.lora_scale,
                "autoLora": window.auto_lora,
                "autoMatches": [
                    {
                        "lora": match.lora.model_dump(),
                        "alias": match.alias,
                        "trigger": match.trigger,
                    }
                    for match in window.automatic_loras()
                ],
                "availableLoras": [
                    rule.name for rule in window.lora_rules if rule.compatible(fields["checkpoint"])
                ],
                "recentTags": json.loads(
                    window.layout_settings.value(
                        f"recent_tags_{window.project_mode}", "[]", type=str
                    )
                ),
                "loraCatalog": [
                    {
                        "name": rule.name,
                        "label": rule.display_name(),
                        "topic": topic_for(rule),
                        "coverVersion": self.cover_versions.get(rule.name, 0),
                        "family": rule.family,
                        "source": rule.source,
                        "trigger": rule.trigger,
                        "aliases": rule.aliases,
                        "suggestions": rule.suggestions,
                        "compatible": rule.compatible(fields["checkpoint"]),
                        "restricted": bool(rule.checkpoints),
                    }
                    for rule in window.lora_rules
                ],
                "chats": chats,
                "activeChat": self.active_chat,
                "frameReview": window.frame_review[1]
                if window.frame_review and window.frame_review[0] == window.result
                else "",
                "canCheckFrame": bool(window.result and window.result_recipe),
                "promptTransfer": window.prompt_transfer,
                "web": {
                    "enabled": window.web_enabled,
                    "auto": window.web_auto,
                    "busy": bool(window.web_task and not window.web_task.done()),
                    "status": window.web_status,
                    "count": len(window.web_selected),
                    "limit": MAX_SELECTION,
                    "results": [
                        {
                            "id": item.page_id,
                            "title": item.title,
                            "extract": item.extract,
                            "checked": item.page_id in window.web_selected,
                        }
                        for item in window.web_results
                    ]
                    if self.page == "web"
                    else [],
                },
                "promptBusy": bool(window.prompt_task and not window.prompt_task.done()),
                "generationBusy": bool(window.worker and not window.worker.done()),
                "pending": len(window.pending),
                "queuePaused": window.queue_paused,
                "inspection": window.generation_inspection() if self.page == "generation" else None,
                "namedCards": [c.name for c in window.named_cards(fields["description"])],
                "characters": [card.model_dump() for card in window.project.characters],
                "otherCards": [card.name for card in window.other_space_cards()]
                if self.page == "project"
                else [],
                "series": window.project.series,
                "seriesBusy": bool(window.series_task and not window.series_task.done()),
                "archiveBusy": bool(window.archive_task and not window.archive_task.done()),
                "archiveReport": window.archive_report,
                "queue": [
                    {
                        "id": identifier,
                        "checkpoint": settings.checkpoint,
                        "mode": edit[0] if edit else "txt2img",
                    }
                    for identifier, settings, edit in window.pending
                ],
                "canRetry": window.failed is not None,
                "status": window.statusBar().currentMessage(),
                "timing": window.timing.text(),
                "details": window.details.text(),
                "progress": [window.progress.value(), window.progress.maximum()],
                "live": window.frame_id if window.live_frame else 0,
                "preview": window.result.name if window.result else "",
                "canRefine": window.refine.isEnabled(),
                "canReuseSeed": bool(
                    window.result_recipe and not window.result_recipe[1] and window.seed >= 0
                ),
                "gallery": self.gallery() if self.page in {"gallery", "project", "home"} else [],
                "galleryQuery": window.query.text(),
                "galleryFavorites": window.favorites.isChecked(),
                "gallerySort": window.sort.currentIndex(),
                "editor": {
                    "source": window.source.name if window.source else "",
                    "mask": window.mask.name if window.mask else "",
                    "crop": window.crop.text(),
                    "upscale": window.upscale.currentText(),
                    "controls": choices(window.nodes, "ControlNetLoader", "control_net_name")
                    if "ControlNetApplyAdvanced" in window.nodes
                    else [],
                    "upscaleOptions": combo_names(window.upscale),
                },
                "openSetup": window.open_setup,
                "integration": self.integration.state() if self.page == "settings" else None,
                "preferences": self.preferences() if self.page == "settings" else [],
            },
            ensure_ascii=False,
        )

    def gallery(self) -> list[dict]:
        gallery = self.window.gallery
        rows = []
        for index in range(gallery.count()):
            row = gallery.item(index).data(Qt.ItemDataRole.UserRole)
            if self.page == "home":
                if not row["path"] or row["state"] != "COMPLETED":
                    continue
                if len(rows) >= 9:
                    break
            data = json.loads(row["metadata"])
            rows.append(
                {
                    "id": row["id"],
                    "date": row["created"][:16],
                    "favorite": bool(row["favorite"]),
                    "seed": str(data.get("seed", "")),
                    "seconds": data.get("seconds"),
                    "qualityWarning": data.get("warning", ""),
                    "checkpoint": data.get("checkpoint", ""),
                    "state": row["state"],
                    "hasImage": bool(row["path"]) and row["state"] == "COMPLETED",
                }
            )
        return rows

    def preferences(self) -> list[dict]:
        preferences = self.window.preferences
        results = []
        for key, widget in preferences.fields.items():
            label = preferences.form.labelForField(widget)
            item = {"key": key, "label": label.text() if label else "Дополнительная папка LoRA"}
            if isinstance(widget, QCheckBox):
                item.update(value=widget.isChecked(), kind="flag")
            elif isinstance(widget, QComboBox):
                item.update(value=widget.currentText(), kind="select", options=combo_names(widget))
            else:
                item.update(value=widget.text(), kind="text")
            results.append(item)
        return results

    @Slot(result=str)
    def preview(self) -> str:
        if self.window.closing.is_set():
            return ""
        if self.window.live_frame:
            return "data:image/jpeg;base64," + base64.b64encode(self.window.live_frame).decode()
        path = self.window.result
        if path is None:
            return ""
        if path != self._preview_path:
            self._preview_data = ""
            try:
                with Image.open(path) as image:
                    image.thumbnail((1200, 1200))
                    stream = io.BytesIO()
                    image.convert("RGB").save(stream, "JPEG", quality=92)
                self._preview_data = "data:image/jpeg;base64," + base64.b64encode(
                    stream.getvalue()
                ).decode("ascii")
                self._preview_path = path
            except OSError:
                return ""
        return self._preview_data

    async def release_vram(self):
        window = self.window
        if window.gpu_lock.locked():
            window.statusBar().showMessage("Дождитесь завершения текущей задачи.")
            return
        async with window.gpu_lock, window.http(window.settings.comfy) as http:
            try:
                queue = (await http.get("/queue")).raise_for_status().json()
                if queue.get("queue_running") or queue.get("queue_pending"):
                    window.statusBar().showMessage("Очередь ComfyUI занята.")
                    return
                (
                    await http.post("/free", json={"unload_models": True, "free_memory": True})
                ).raise_for_status()
                window.statusBar().showMessage("ComfyUI получил запрос на выгрузку моделей.")
            except httpx.HTTPError as error:
                window.error(error)

    def upscale_result(self):
        window = self.window
        if window.result and not window.live_frame:
            window.enqueue(edit=("upscale", window.result, None, window.upscale.currentText()))

    async def detail(self, source, mode="both", strength="auto", crop=False, part="", change=""):
        import subprocess
        from uuid import uuid4

        w = self.window
        if getattr(self, "detecting", False):
            return
        self.detecting = True
        try:
            root = w.workspace
            project = w.project_output
            if mode == "manual":
                mask = w.mask
                if not mask or not mask.is_file():
                    raise ValueError("Нарисуйте маску для коррекции.")
            else:
                mask = w.project_output / "masks" / (uuid4().hex + ".png")
                mask.parent.mkdir(exist_ok=True, parents=True)
                w.statusBar().showMessage("Ищу лица и кисти на CPU…")
                result = await asyncio.to_thread(
                    subprocess.run,
                    [
                        str(root / "engines/detail-python/python.exe"),
                        str(root / "scripts/detail_mask.py"),
                        str(source),
                        str(mask),
                        mode,
                    ],
                    timeout=60,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                if result.returncode == 2:
                    raise ValueError("Лиц и кистей не найдено. Используйте ручную маску.")
                if result.returncode:
                    raise ValueError("Проверьте установку MediaPipe в data/detail-env.")
            if w.closing.is_set() or w.source != source or project != w.project_output:
                return
            w.mask = mask
            w.editor_mask.setText(str(mask))
            parts = {
                "face": "face, detailed eyes",
                "outfit": "clothing, detailed fabric",
                "background": "background, scenery",
                "hair": "hair, detailed strands",
                "hands": "hands, natural fingers",
                "object": "object",
            }
            local = ""
            if part:
                if part not in parts or not change.strip():
                    raise ValueError("Выберите область и опишите изменение.")
                local = change.strip()[:1200] + ", " + parts[part]
            settings = w.prepare_generation(local_prompt=local)
            with Image.open(mask) as area:
                if not area.convert("L").getbbox():
                    raise ValueError("Пустая маска. Выделите область белым.")
                width, height = area.size
            scale = min(
                1.0,
                4096 / max(width, height),
                (settings.width * settings.height / (width * height)) ** 0.5,
            )
            width, height = [int(x * scale) // 8 * 8 for x in (width, height)]
            if min(width, height) < 64:
                raise ValueError("Слишком узкая область для коррекции.")
            auto = {
                "face": 0.30,
                "hands": 0.48,
                "outfit": 0.65,
                "background": 0.75,
                "hair": 0.55,
                "object": 0.65,
            }.get(part or mode, 0.40)
            settings = settings.model_copy(
                update={
                    "hires": 1,
                    "batch_size": 1,
                    "batch_count": 1,
                    "steps": min(settings.steps, 18),
                    "denoise": {"soft": 0.25, "medium": 0.4, "strong": 0.55, "replace": 0.8}.get(
                        strength, auto
                    ),
                    "width": width,
                    "height": height,
                }
            )
            method = ("part_crop" if crop else "part") if part else ("crop" if crop else "")
            w.enqueue(settings, ("detail", source, mask, method))
            self.page = "generation"
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            w.error(exc)
        finally:
            self.detecting = False

    @Slot(str, result=str)
    def avatar(self, name):
        return self.window.layout_settings.value(
            f"avatar_{self.window.project_mode}_" + name.encode().hex(), "", type=str
        )

    @Slot(str, str, result=str)
    def dispatch(self, action: str, raw: str) -> str:
        if self.window.closing.is_set():
            return ""
        try:
            if action in self.actions:
                self.actions[action]()
            elif action == "packs":
                entries = json.loads(raw)
                if len(entries) > 50 or not all(
                    isinstance(e, list)
                    and len(e) == 2
                    and all(isinstance(x, str) for x in e)
                    and 0 < len(e[0]) <= 64
                    and 0 < len(e[1]) <= 4000
                    for e in entries
                ):
                    raise ValueError("Лимит 50 наборов по 4000 символов.")
                self.window.layout_settings.setValue(f"packs_{self.window.project_mode}", raw)
            elif action == "avatar":
                name, url = json.loads(raw)
                if (
                    name
                    and len(name) <= 80
                    and (not url or url.startswith("data:image/jpeg;base64,") and len(url) < 90000)
                ):
                    self.window.layout_settings.setValue(
                        f"avatar_{self.window.project_mode}_" + name.encode().hex(), url
                    )
            elif action == "pose":
                from uuid import uuid4

                w = self.window
                payload = json.loads(raw)
                if len(payload) > 2000000:
                    raise ValueError("Слишком большая карта.")
                source = w.project_output / "poses" / (uuid4().hex + ".png")
                atomic_write(source, base64.b64decode(payload, validate=True))
                w.source = source
                w.mask = None
                w.editor_mask.clear()
                w.editor_source.setText(str(source))
            elif action == "checkpoint_folder":
                root = self.window.settings.comfy_models or self.window.workspace / "models"
                folder = root / "checkpoints"
                folder.mkdir(parents=True, exist_ok=True)
                self.window.open_path(folder)
            elif action == "gguf_folder":
                self.open_gguf()
            elif action == "vision_mode" and json.loads(raw) in ("short", "detailed", "recreate"):
                self.window.layout_settings.setValue("vision_mode", json.loads(raw))
            elif action == "download_model":
                if self.window.settings.offline:
                    raise ValueError("Включён локальный режим.")
                name = json.loads(raw)
                if name in CATALOG and (not self.download_task or self.download_task.done()):
                    self.download_task = self.window.spawn(self.download_model(name))
            elif action == "cancel_download":
                if self.download_task and not self.download_task.done():
                    self.download_task.cancel()
            elif action == "integrate":
                self.integration.choose(*json.loads(raw))
            elif action == "stop_integration":
                self.integration.stop.set()
            elif action == "field":
                self.set_field(*json.loads(raw))
            elif action == "chat":
                self.chat(*json.loads(raw))
            elif action == "chat_create":
                self.active_chat = self.window.roleplay.create_chat().slot
            elif action == "cover":
                self.assign_cover(json.loads(raw))
            elif action == "lora":
                self.lora(*json.loads(raw))
            elif action == "auto_lora":
                self.window.set_auto_lora(bool(json.loads(raw)))
            elif action == "rate_image":
                key, score, reason = json.loads(raw)
                self.window.library.rate(key, score, reason)
                self.feedback_key = None
            elif action == "detail" and self.window.source:
                args = json.loads(raw) or "both"
                self.window.spawn(
                    self.detail(self.window.source, *(args if isinstance(args, list) else [args]))
                )
            elif action == "ipadapter":
                self.window.submit_edit("ipadapter")
            elif action == "controlnet":
                control = json.loads(raw)
                power, end = 0.8, 1.0
                if isinstance(control, list):
                    control, power, end = control
                if control not in choices(
                    self.window.nodes, "ControlNetLoader", "control_net_name"
                ):
                    raise ValueError("Выберите установленную модель ControlNet.")
                w = self.window
                if not w.source or not w.source.is_file():
                    raise ValueError("Выберите карту ControlNet.")
                from services.lora_matching import checkpoint_family

                settings = w.prepare_generation()
                family = checkpoint_family(settings.checkpoint)
                if "openposexl" in control.lower() and family in {"anima", "sd15"}:
                    raise ValueError("OpenPose XL требует checkpoint семейства SDXL.")
                settings = type(settings).model_validate(
                    {
                        **settings.model_dump(),
                        "control_strength": power,
                        "control_end": end,
                        "hires": 1,
                        "batch_size": 1,
                        "batch_count": 1,
                        "denoise": 1,
                    }
                )
                w.enqueue(settings, ("controlnet", w.source, None, control))
                self.page = "generation"
            elif action == "copy_character":
                self.window.copy_character_to_current_space(json.loads(raw))
            elif action == "import_character":
                slot = json.loads(raw)
                path, _ = QFileDialog.getOpenFileName(
                    self.window, "Карточка персонажа", "", "Карточка (*.png *.json)"
                )
                if path:
                    self.import_card(path, slot)
            elif action == "save_character":
                self.window.save_character(*json.loads(raw))
            elif action == "save_series":
                self.window.save_series(json.loads(raw))
            elif action == "start_series":
                self.window.start_series(*json.loads(raw))
            elif action in {"export_project", "import_project"}:
                chat = next(
                    chat for chat in self.window.roleplay.chats if chat.slot == self.active_chat
                )
                self.window.start_archive(
                    "export" if action == "export_project" else "import",
                    json.loads(raw),
                    chat,
                )
            elif action == "web_toggle":
                self.window.set_web_enabled(json.loads(raw) is True)
            elif action == "web_auto":
                self.window.set_character_lookup(json.loads(raw) is True)
            elif action == "web_search":
                self.window.start_reference_search(*json.loads(raw))
            elif action == "web_select":
                self.window.select_reference(*json.loads(raw))
            elif action == "web_source":
                self.window.open_reference(json.loads(raw))
            elif action == "setup_page":
                self.page = "settings"
                self.setup_revision += 1
                self.window.open_setup = False
            elif action == "download_link":
                url = {
                    "comfy": "https://docs.comfy.org/installation/comfyui_portable_windows",
                    "sdxl": "https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/sd_xl_base_1.0.safetensors",
                    "ollama": "https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip",
                }[json.loads(raw)]
                if not QDesktopServices.openUrl(QUrl(url)):
                    raise ValueError("Не удалось открыть браузер.")
            elif action == "layout":
                if len(raw) < 4096 and isinstance(json.loads(raw), dict):
                    previous = self.window.layout_settings.value("desktop_layout", "{}", type=str)
                    self.window.layout_settings.setValue("desktop_layout", raw)
                    layout = json.loads(raw)
                    for option in ("home", "recover", "autoFree"):
                        self.window.layout_settings.setValue(option, layout.get(option) is True)
                    scale = layout.get("scale", 100)
                    if isinstance(scale, int) and 75 <= scale <= 140:
                        self.window.layout_settings.setValue("scale", scale)
                        view = self.window.findChild(StudioView)
                        if view:
                            view.setZoomFactor(scale / 100)
                    try:
                        old_accent = json.loads(previous).get("accent")
                    except (ValueError, AttributeError):
                        old_accent = None
                    if old_accent != json.loads(raw).get("accent"):
                        from ui.chrome import refresh

                        refresh(self.window)
            elif action == "recent_tag":
                tag = json.loads(raw)
                if isinstance(tag, str) and 0 < len(tag) < 120:
                    prefs = self.window.layout_settings
                    key = f"recent_tags_{self.window.project_mode}"
                    previous = json.loads(prefs.value(key, "[]", type=str))
                    prefs.setValue(key, json.dumps([tag, *(t for t in previous if t != tag)][:30]))
            elif action == "stars":
                if len(raw) < 200000 and isinstance(json.loads(raw), list):
                    self.window.layout_settings.setValue(
                        f"favorites_{self.window.project_mode}", raw
                    )
            elif action == "page":
                self.page = json.loads(raw)
                if self.page == "settings":
                    self.window.open_setup = False
                if self.page in {"gallery", "project", "home"}:
                    self.window.spawn(self.window.load_gallery())
            elif action in {"disk_scan", "disk_clean"}:
                if self.window.workspace and not self.disk_busy and self.page == "settings":
                    selected = json.loads(raw) if action == "disk_clean" else None
                    if selected is not None and (
                        not isinstance(selected, list)
                        or not all(isinstance(item, str) for item in selected)
                    ):
                        raise ValueError("Некорректный выбор.")
                    self.disk_busy = True
                    self.window.spawn(self.scan_disk(selected))
            elif (
                action == "notebook" and len(raw) < 2_000_000 and isinstance(json.loads(raw), dict)
            ):
                self.window.layout_settings.setValue(
                    "notebook_" + str(self.window.project_mode), raw
                )
            elif action == "clear_errors":
                self.window.recent_errors = [
                    item
                    for item in getattr(self.window, "recent_errors", [])
                    if item["mode"] != self.window.project_mode
                ]
            elif action == "measure" and not self.measuring:
                self.measuring = True
                self.window.spawn(self.measure())
            elif action == "monitor_gpu":
                self.window.layout_settings.setValue("monitor_gpu", json.loads(raw) is True)
            elif action == "lora_bundle":
                bundle = json.loads(raw)
                items = [Lora.model_validate(item) for item in bundle["items"]]
                self.window.form.set_loras(items)
                self.window.lora_scale = min(2, max(0, float(bundle["scale"])))
                self.window.set_auto_lora(False)
                self.window.excluded_loras.clear()
            elif action == "archive_folder" and self.page == "home":
                paths = self.window.layout_settings.value(
                    "archives_" + str(self.window.project_mode), [], type=list
                )
                folder = Path(paths[int(json.loads(raw))]).parent
                if folder.is_dir():
                    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
            elif action == "gallery_remove":
                self.window.remove_gallery_rows(json.loads(raw))
            elif action == "gallery_action":
                operation, identifier = json.loads(raw)
                if operation not in {"open", "favorite", "json", "repeat", "delete", "editor"}:
                    raise ValueError("Команда галереи не поддерживается.")
                gallery = self.window.gallery
                for index in range(gallery.count()):
                    if gallery.item(index).data(Qt.ItemDataRole.UserRole)["id"] == identifier:
                        gallery.setCurrentRow(index)
                        row = gallery.item(index).data(Qt.ItemDataRole.UserRole)
                        if operation == "repeat":
                            self.restore_frame(row)
                        elif operation == "editor" and row["path"] and Path(row["path"]).is_file():
                            self.window.source = Path(row["path"])
                            self.window.mask = None
                            self.window.editor_mask.clear()
                            self.window.editor_source.setText(row["path"])
                            self.page = "editor"
                        else:
                            self.window.gallery_action(operation)
                        break
            elif action == "setting":
                key, value = json.loads(raw)
                widget = self.window.preferences.fields[key]
                if isinstance(widget, QCheckBox):
                    widget.setChecked(bool(value))
                elif isinstance(widget, QComboBox):
                    widget.setCurrentText(str(value))
                else:
                    widget.setText(str(value))
            elif action == "pause_queue":
                self.window.queue_paused = True
            elif action == "move_job":
                identifier, step = json.loads(raw)
                self.window.move_job(identifier, int(step))
            elif action == "remove_pending":
                self.window.remove_job(json.loads(raw))
            else:
                raise ValueError("Команда не поддерживается.")
        except (ValueError, KeyError, TypeError, OSError) as error:
            self.window.error(error)
        return self.state()

    def set_field(self, key: str, value) -> None:
        window, form = self.window, self.window.form
        if key == "checkpoint" and form.fields[key].findText(value) >= 0:
            window.select_checkpoint(value)
        elif key == "saveRender":
            window.save_render_profile()
        elif key == "loadRender":
            window.use_render_profile()
        elif key == "promptModel":
            index = form.prompt_model.findData(value)
            if index >= 0:
                form.prompt_model.setCurrentIndex(index)
                window.layout_settings.setValue(window.prompt_model_key, value)
        elif key == "performance":
            if value not in ("eco", "balanced", "quality"):
                raise ValueError("Неизвестный профиль.")
            window.use_render_profile()
            form.fields["batch_size"].setValue(1)
            if value == "eco":
                for dimension in ("width", "height"):
                    field = form.fields[dimension]
                    field.setValue(max(64, round(field.value() * 0.75 / 8) * 8))
                form.fields["steps"].setValue(min(20, form.fields["steps"].value()))
                form.fields["hires"].setValue(1)
            elif value == "quality":
                steps = form.fields["steps"]
                baseline = steps.value()
                name = form.fields["checkpoint"].currentText().casefold()
                cap = (
                    15
                    if "turbo" in name
                    else 28
                    if "silvermoonmix-v2.3-int8" in name
                    else 35
                    if "noobai-xl-vpred" in name
                    else 40
                )
                steps.setValue(max(baseline, min(cap, round(baseline * 1.15))))
        elif key == "resolution":
            form.set_resolution(value)
        elif key == "preset":
            window.use_render_profile(reset=True)
        elif key == "presetStyle" and value in ("", *PRESETS):
            old = form.style.text()
            form.style.setText(value)
            positive = form.fields["positive"].toPlainText()
            if positive.strip():
                cleaned = (
                    without_style(positive)
                    if old in PRESETS
                    or any(t.strip().lower() in PRESETS[3:] for t in positive.split(","))
                    else positive
                )
                if not cleaned.strip():
                    form.fields["positive"].clear()
                else:
                    updated, _ = apply_defaults(
                        cleaned, "", form.fields["checkpoint"].currentText(), value
                    )
                    form.fields["positive"].setPlainText(updated)
                    if window.prompt_origin and window.prompt_origin[1] == positive.strip():
                        window.prompt_origin = (window.prompt_origin[0], updated)
        elif key == "embedding":
            name, side = value
            if side in ("positive", "negative", "off") and isinstance(name, str):
                window.embedding_selection.setdefault(form.fields["checkpoint"].currentText(), {})[
                    name
                ] = side
        elif key == "zsa":
            window.zsa = bool(value)
        elif key == "loraScale":
            window.lora_scale = max(0, min(2, float(value)))
        elif key == "creative":
            window.layout_settings.setValue("creative_prompt", bool(value))
        elif key == "style":
            form.style.setText(value)
        elif key == "galleryQuery":
            window.query.setText(value)
        elif key == "galleryFavorites":
            window.favorites.setChecked(bool(value))
        elif key == "gallerySort":
            window.sort.setCurrentIndex(int(value))
        elif key == "crop":
            window.crop.setText(value)
        elif key == "upscale":
            window.upscale.setCurrentText(value)
        elif key in {"automatic", "tags", "explicit"}:
            target = form.explicit_rating if key == "explicit" else getattr(form, key)
            target.setChecked(bool(value) and (key != "explicit" or window.adult_art))
        elif key in form.fields and key != "checkpoint":
            field = form.fields[key]
            if isinstance(field, QComboBox):
                field.setCurrentText(value)
            elif isinstance(field, QPlainTextEdit):
                if field.toPlainText() != value:
                    field.setPlainText(value)
                    self.draft_mode = window.project_mode
                    self.draft_timer.start(1400)
            elif isinstance(field, QLineEdit):
                field.setText(str(value))
            else:
                field.setValue(value)

    def choose_chat_file(self, chat, action):
        window = self.window
        if not chat.send.isEnabled() or (window.archive_task and not window.archive_task.done()):
            raise ValueError("Дождитесь завершения ответа или работы с файлом.")
        if action == "import_json":
            name, _ = QFileDialog.getOpenFileName(
                window, "Открыть историю в новом чате", "", "История чата (*.json *.jsonl)"
            )
        else:
            name, _ = QFileDialog.getSaveFileName(
                window, "Сохранить историю и память чата", f"chat-{chat.slot}.json", "JSON (*.json)"
            )
            if name and not name.lower().endswith(".json"):
                name += ".json"
                if Path(name).exists():
                    raise ValueError(
                        "Такой JSON уже существует. Выберите его в окне сохранения или задайте новое имя."
                    )
        if not name:
            return
        path = Path(name)
        if action == "import_json":
            job = self.restore_chat(path, chat.store, window.project_mode)
        else:
            prefs = window.layout_settings
            metadata = dict(
                adult=window.project_mode,
                context=chat.read_context(),
                title=prefs.value(chat.character_key + "_title", "", type=str),
                memory=prefs.value(chat.character_key + "_memory", "", type=str),
                character=prefs.value(chat.character_key, "", type=str),
                character_card=chat.active_card(),
                cast=chat.cast(),
                auto_memory=prefs.value(chat.character_key + "_auto", True, type=bool),
                model=chat.model.currentData() or "",
            )
            job = self.write_chat(path, chat.store, chat.slot, metadata)
        window.statusBar().showMessage("Обрабатываю историю чата…")
        window.archive_task = window.spawn(job)

    async def write_chat(self, path, store, slot, metadata):
        count = await asyncio.to_thread(export_history, store, slot, path, metadata)
        self.window.statusBar().showMessage(
            f"Чат {slot} · сохранено сообщений — {count} · {path.name}", 8000
        )

    async def restore_chat(self, path, store, adult):
        slot, data = await asyncio.to_thread(import_history, store, path, adult)
        window = self.window
        page = window.roleplay
        chat = page.add_chat(slot)
        prefs = window.layout_settings
        prefs.setValue(chat.character_key + "_title", data.title)
        prefs.setValue(chat.character_key + "_memory", data.memory)
        chat.save_cast(data.cast)
        prefs.setValue(chat.character_key + "_auto", data.auto_memory)
        prefs.setValue(chat.model_key, data.model)
        chat.list_models(page.models)
        if data.character_card:
            prefs.setValue(chat.character_key, data.character_card.name)
            prefs.setValue(chat.character_key + "_card", data.character_card.model_dump_json())
        elif any(c.name == data.character for c in window.project.characters):
            prefs.setValue(chat.character_key, data.character)
        page.setCurrentWidget(chat)
        self.active_chat = slot
        window.statusBar().showMessage(
            f"Открыт новый чат · загружено сообщений — {len(data.messages)}", 8000
        )

    async def delete_chat(self, chat):
        slot = await self.window.roleplay.delete_chat(chat)
        if slot is not None:
            self.active_chat = slot

    def chat(self, slot: int, action: str, value: str = "") -> None:
        chat = next((chat for chat in self.window.roleplay.chats if chat.slot == slot), None)
        if chat is None:
            raise ValueError("Выберите чат.")
        if action == "open":
            self.active_chat = slot
        elif action == "delete" and slot == self.active_chat and value == self.window.project_mode:
            self.window.spawn(self.delete_chat(chat))
        elif action in {"import_json", "export_json"}:
            self.choose_chat_file(chat, action)
        elif action == "continue" and chat.send.isEnabled():
            history = chat.store.history(slot, 2)
            if history and history[-1]["role"] == "assistant":
                chat.submit(
                    retry=(
                        chat.store.count(slot) - 1,
                        "Продолжи с места остановки. Не повторяй написанное.",
                        history[-1]["content"],
                        True,
                    )
                )
        elif action == "older":
            chat.history_limit += 100
        elif action == "length" and isinstance(value, str):
            if value in ("short", "normal", "detailed", "story") or (
                value.isdecimal() and len(value) <= 4 and 128 <= int(value) <= 6144
            ):
                self.window.layout_settings.setValue(chat.character_key + "_length", value)
        elif action == "edit_recap" and chat.send.isEnabled():
            chat.store.save_recap(slot, chat.store.recap(slot)[0], str(value)[:5000])
        elif action in {"title", "memory", "scene"}:
            self.window.layout_settings.setValue(
                chat.character_key + "_" + action, str(value)[:4000]
            )
        elif (
            action in {"edit_turn", "regenerate", "draw_turn", "variant"} and chat.send.isEnabled()
        ):
            index, replacement = value
            history = chat.store.history(slot)
            if not 0 <= index < len(history):
                raise ValueError("Реплика не найдена.")
            if action == "variant":
                if replacement not in chat.store.alternatives(slot):
                    raise ValueError("Вариант устарел.")
                chat.store.edit_turn(
                    slot, index, history[index]["content"], replacement, variant=True
                )
                chat.render(chat.store.history(slot, 80))
            elif action == "edit_turn":
                chat.store.edit_turn(slot, index, history[index]["content"], replacement)
                chat.render(chat.store.history(slot, 80))
            elif action == "draw_turn":
                chat.extract_prompt(illustrate=True, index=index)
            elif (
                index == len(history) - 1
                and index > 0
                and history[index]["role"] == "assistant"
                and history[index - 1]["role"] == "user"
            ):
                chat.submit(retry=(index, history[index - 1]["content"], history[index]["content"]))
        elif action == "context":
            chat.context.setPlainText(value)
        elif action == "draft" and chat.send.isEnabled():
            chat.message.setPlainText(value)
            self.window.layout_settings.setValue(chat.character_key + "_draft", value)
        elif action == "send" and chat.send.isEnabled():
            chat.submit()
        elif action == "save":
            chat.save_context()
        elif action == "story" and chat.send.isEnabled():
            from services.chat_json import Story

            cast = chat.cast()
            key, setting = value
            if key in Story.model_fields:
                cast.story = Story.model_validate({**cast.story.model_dump(), key: setting})
                chat.save_cast(cast)
        elif action == "group" and chat.send.isEnabled():
            cards = [c for c in self.window.project.characters if c.name in value]
            if len(cards) < 2:
                raise ValueError("Выберите хотя бы двух персонажей.")
            previous = chat.cast()
            cast = Cast(
                members=cards,
                story=previous.story,
                individual=previous.individual,
                notes={c.name: previous.notes[c.name] for c in cards if c.name in previous.notes},
                speaker=previous.speaker if previous.speaker in value else "",
            )
            chat.save_cast(cast)
            self.window.layout_settings.remove(chat.character_key)
        elif action in {"speaker", "private", "leaveGroup", "individual"} and chat.send.isEnabled():
            cast = chat.cast()
            if action == "leaveGroup":
                cast = Cast(story=cast.story)
            elif action == "individual":
                cast.individual = bool(value)
                chat.memory_hits = []
            elif action == "speaker" and value in ["", *(c.name for c in cast.members)]:
                cast.speaker = value
            elif action == "private" and cast.current():
                cast.notes[cast.speaker] = str(value)[:600]
            chat.save_cast(cast)
        elif action == "character" and chat.send.isEnabled():
            if value:
                self.window.use_character(chat, value)
            else:
                self.window.layout_settings.remove(chat.character_key)
            chat.save_cast(Cast(story=chat.cast().story))
        elif action == "series":
            self.window.series_from_chat(chat)
        elif action == "chatCpu" and chat.send.isEnabled():
            self.window.layout_settings.setValue(chat.character_key + "_cpu", bool(value))
        elif action == "autoMemory" and chat.send.isEnabled():
            self.window.layout_settings.setValue(chat.character_key + "_auto", bool(value))
        elif action == "forget" and chat.send.isEnabled():
            chat.memory_hits = []
            chat.store.save_recap(slot, 0, "")
        elif action in {"extract", "illustrate"} and chat.send.isEnabled():
            chat.extract_prompt(illustrate=action == "illustrate")
        elif action == "model":
            index = chat.model.findData(value)
            if index >= 0:
                chat.model.setCurrentIndex(index)
                self.window.layout_settings.setValue(chat.model_key, value)

    def lora(self, name: str, key: str, value) -> None:
        form = self.window.form
        models = {lora.name: lora for lora in form.configured_loras}
        available = choices(self.window.nodes, "LoraLoader", "lora_name")
        if name not in models and name not in available:
            raise ValueError("Файл LoRA отсутствует в списке ComfyUI.")
        if key not in {"enabled", "strength_model", "strength_clip", "tags", "trigger"}:
            raise ValueError("Настройка LoRA не поддерживается.")
        if key == "enabled" and value and name not in available:
            raise ValueError("Файл LoRA больше не доступен через ComfyUI.")
        model = models.get(name, Lora(name=name, enabled=False))
        models[name] = Lora.model_validate(model.model_dump() | {key: value})
        if key == "enabled":
            if models[name].enabled:
                self.window.excluded_loras.discard(name)
            else:
                self.window.excluded_loras.add(name)
        form.set_loras(list(models.values()))


def attach_react(window) -> bool:
    directory = resource("frontend/dist")
    index = directory / "index.html"
    if not index.is_file():
        return False
    window.react_ready = asyncio.Event()
    native = window.takeCentralWidget()
    stack = QStackedWidget(window)
    window.setCentralWidget(stack)
    stack.addWidget(native)
    view = StudioView(stack)
    view.setZoomFactor(
        max(75, min(140, window.layout_settings.value("scale", 100, type=int))) / 100
    )
    view.setAcceptDrops(True)
    stack.addWidget(view)
    # Keep an explicit reference to the interceptor for the life of this profile.
    profile = QWebEngineProfile(window)
    interceptor = AssetsOnly(directory, profile)
    profile.setUrlRequestInterceptor(interceptor)
    page = QWebEnginePage(profile, view)
    page.settings().setAttribute(
        QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False
    )
    view.setPage(page)
    channel = QWebChannel(page)
    view.bridge = StudioBridge(window, stack)
    window.monitor_hardware = view.bridge.monitor
    channel.registerObject("studio", view.bridge)
    page.setWebChannel(channel)
    back = QPushButton("Главная Studio", native)
    native.layout().insertWidget(0, back, alignment=Qt.AlignmentFlag.AlignLeft)
    back.clicked.connect(lambda: stack.setCurrentIndex(1))
    window.tabs.currentChanged.connect(
        lambda index: stack.setCurrentIndex(1) if index == 0 else None
    )
    stack.setCurrentIndex(1)
    window.statusBar().hide()
    stack.currentChanged.connect(lambda index: window.statusBar().setVisible(index == 0))
    view.loadFinished.connect(lambda ok: None if ok else stack.setCurrentIndex(0))
    view.load(QUrl.fromLocalFile(str(index.resolve())))
    return True
