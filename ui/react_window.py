import asyncio
import base64
import io
import json
from functools import partial
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QObject, Qt, QUrl, Signal, Slot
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
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
)

from app.paths import resource
from app.prompt_profiles import generation_preset, prompt_profile
from app.schema import Lora
from app.version import VERSION
from services.chat_json import export_history, import_history
from services.references import MAX_SELECTION
from services.workflow import choices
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


def thumbnail(path):
    try:
        with Image.open(path) as image:
            image.thumbnail((360, 360))
            stream = io.BytesIO()
            image.convert("RGB").save(stream, "JPEG", quality=86)
            return "data:image/jpeg;base64," + base64.b64encode(stream.getvalue()).decode("ascii")
    except (OSError, ValueError, Image.DecompressionBombError):
        return ""


class StudioBridge(QObject):
    thumbnailReady = Signal(str, str)

    @Slot(str)
    def requestThumbnail(self, identifier):
        gallery = self.window.gallery
        for index in range(gallery.count()):
            row = gallery.item(index).data(Qt.ItemDataRole.UserRole)
            if row["id"] == identifier and row["path"]:
                self.window.spawn(self.load_thumbnail(identifier, row["path"], self.window.library))
                break

    async def load_thumbnail(self, identifier, path, library):
        async with self.thumbnail_limit:
            if library is self.window.library and self.page == "gallery":
                data = await asyncio.to_thread(thumbnail, path)
                if library is self.window.library:
                    self.thumbnailReady.emit(identifier, data)

    def __init__(self, window, stack: QStackedWidget):
        super().__init__(stack)
        self.window, self.stack = window, stack
        self.thumbnail_limit = asyncio.Semaphore(2)
        self._preview_path = None
        self._preview_data = ""
        self.page = "generation"
        self.integration = Integration(window)
        self.active_chat = 1
        self.actions = {
            "compose": window.compose_prompt,
            "generate": window.enqueue,
            "variants": lambda: window.enqueue(
                window.prepare_generation().model_copy(
                    update={"seed": -1, "batch_size": 1, "batch_count": 4}
                )
            ),
            "regenerate": window.regenerate_result,
            "same_seed_variant": window.variant_with_same_seed,
            "refine": window.refine_result,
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
        catalog = choices(window.nodes, "LoraLoader", "lora_name")
        if catalog != [rule.name for rule in window.lora_rules]:
            window.refresh_lora_rules()
        chats = [
            {
                "slot": chat.slot,
                "context": chat.context.toPlainText(),
                "character": window.layout_settings.value(chat.character_key, "", type=str),
                "draft": chat.message.toPlainText(),
                "busy": not chat.send.isEnabled(),
                "status": chat.status.text(),
                "partial": chat.partial,
                "title": window.layout_settings.value(chat.character_key + "_title", "", type=str),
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
        return json.dumps(
            {
                "version": VERSION,
                "theme": window.settings.theme,
                "fields": fields,
                "checkpointProfile": prompt_profile(fields["checkpoint"]).name,
                "generationPreset": generation_preset(fields["checkpoint"]),
                "style": form.style.text(),
                "promptModel": form.prompt_model.currentData() or "",
                "effectivePromptModel": window.prompt_model(),
                "visionModel": window.preferences.fields["vision_model"].currentText(),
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
                "loraCatalog": [
                    {
                        "name": rule.name,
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
                "characters": [card.model_dump() for card in window.project.characters],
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
                "preview": window.result.name if window.result else "",
                "canRefine": window.refine.isEnabled(),
                "canReuseSeed": bool(
                    window.result_recipe and not window.result_recipe[1] and window.seed >= 0
                ),
                "gallery": self.gallery() if self.page in {"gallery", "project"} else [],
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
            data = json.loads(row["metadata"])
            rows.append(
                {
                    "id": row["id"],
                    "date": row["created"][:16],
                    "favorite": bool(row["favorite"]),
                    "seed": str(data.get("seed", "")),
                    "seconds": data.get("seconds"),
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

    @Slot(str, str, result=str)
    def dispatch(self, action: str, raw: str) -> str:
        if self.window.closing.is_set():
            return ""
        try:
            if action in self.actions:
                self.actions[action]()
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
            elif action == "lora":
                self.lora(*json.loads(raw))
            elif action == "auto_lora":
                self.window.set_auto_lora(bool(json.loads(raw)))
            elif action == "controlnet":
                control = json.loads(raw)
                if control not in choices(
                    self.window.nodes, "ControlNetLoader", "control_net_name"
                ):
                    raise ValueError("Выберите установленную модель ControlNet.")
                self.window.submit_edit("controlnet", control)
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
                self.window.set_web_enabled(bool(json.loads(raw)))
            elif action == "web_search":
                self.window.start_reference_search(*json.loads(raw))
            elif action == "web_select":
                self.window.select_reference(*json.loads(raw))
            elif action == "web_source":
                self.window.open_reference(json.loads(raw))
            elif action == "page":
                self.page = json.loads(raw)
                if self.page == "settings":
                    self.window.open_setup = False
                if self.page in {"gallery", "project"}:
                    self.window.spawn(self.window.load_gallery())
            elif action == "gallery_action":
                operation, identifier = json.loads(raw)
                if operation not in {"open", "favorite", "json", "repeat", "delete"}:
                    raise ValueError("Команда галереи не поддерживается.")
                gallery = self.window.gallery
                for index in range(gallery.count()):
                    if gallery.item(index).data(Qt.ItemDataRole.UserRole)["id"] == identifier:
                        gallery.setCurrentRow(index)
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
        elif key == "promptModel":
            index = form.prompt_model.findData(value)
            if index >= 0:
                form.prompt_model.setCurrentIndex(index)
                window.layout_settings.setValue(window.prompt_model_key, value)
        elif key == "resolution":
            form.set_resolution(value)
        elif key == "preset":
            form.apply_model_preset()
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
        prefs.setValue(chat.model_key, data.model)
        chat.list_models(page.models)
        if any(c.name == data.character for c in window.project.characters):
            prefs.setValue(chat.character_key, data.character)
        page.setCurrentWidget(chat)
        self.active_chat = slot
        window.statusBar().showMessage(
            f"Открыт новый чат · загружено сообщений — {len(data.messages)}", 8000
        )

    def chat(self, slot: int, action: str, value: str = "") -> None:
        chat = next((chat for chat in self.window.roleplay.chats if chat.slot == slot), None)
        if chat is None:
            raise ValueError("Выберите чат.")
        if action == "open":
            self.active_chat = slot
        elif action in {"import_json", "export_json"}:
            self.choose_chat_file(chat, action)
        elif action == "older":
            chat.history_limit += 80
        elif action in {"title", "memory"}:
            self.window.layout_settings.setValue(
                chat.character_key + "_" + action, str(value)[:4000]
            )
        elif action in {"branch", "regenerate"} and chat.send.isEnabled():
            index, replacement = value
            history = chat.store.history(slot)
            if not 0 <= index < len(history):
                raise ValueError("Реплика не найдена.")
            if action == "regenerate" and history[index]["role"] == "assistant":
                index -= 1
            if index < 0:
                raise ValueError("Нет исходной реплики.")
            turn = history[index]
            draft = replacement.strip() if replacement else turn["content"]
            if action == "regenerate" and (
                turn["role"] != "user" or not draft or len(draft) > 1300
            ):
                raise ValueError("Проверьте длину реплики.")
            if action == "branch":
                turn["content"] = draft
                index += 1
            new_slot = chat.store.import_chat(
                chat.read_context(), [(item["role"], item["content"]) for item in history[:index]]
            )
            branch = self.window.roleplay.add_chat(new_slot)
            self.active_chat = new_slot
            prefs = self.window.layout_settings
            for suffix in ("", "_memory"):
                prefs.setValue(
                    branch.character_key + suffix, prefs.value(chat.character_key + suffix, "")
                )
            prefs.setValue(branch.model_key, chat.model.currentData() or "")
            branch.list_models(self.window.roleplay.models)
            prefs.setValue(branch.character_key + "_title", f"Ветка чата {slot}")
            if action == "regenerate":
                branch.message.setPlainText(draft)
                branch.submit()
        elif action == "context":
            chat.context.setPlainText(value)
        elif action == "draft" and chat.send.isEnabled():
            chat.message.setPlainText(value)
        elif action == "send" and chat.send.isEnabled():
            chat.submit()
        elif action == "save":
            chat.save_context()
        elif action == "group" and chat.send.isEnabled():
            cards = [c for c in self.window.project.characters if c.name in value]
            if len(cards) < 2:
                raise ValueError("Выберите хотя бы двух персонажей.")
            context = "Отыгрывай участников по ситуации, подписывай реплики именами. Не отвечай за пользователя.\n"
            context += "\n".join(f"{c.name}: {c.persona} {c.visual}" for c in cards)
            if len(context) > 1800:
                raise ValueError("Для группы сократите карточки до 1700 символов в сумме.")
            chat.context.setPlainText(context)
            chat.save_context()
            self.window.layout_settings.remove(chat.character_key)
        elif action == "character":
            if value:
                self.window.use_character(chat, value)
            else:
                self.window.layout_settings.remove(chat.character_key)
        elif action == "series":
            self.window.series_from_chat(chat)
        elif action == "extract":
            chat.extract_prompt()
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
    view = QWebEngineView(stack)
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
    channel.registerObject("studio", StudioBridge(window, stack))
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
