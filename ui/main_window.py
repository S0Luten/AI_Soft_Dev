import asyncio
import json
import logging
import time
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import httpx
from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.config import Settings, prepare_model_dirs, save_settings
from app.paths import resource
from app.prompt_defaults import apply_defaults
from app.prompt_profiles import explicit_rating, generation_preset, prompt_profile
from app.schema import Generation
from app.terminology import pair_terms
from app.version import VERSION
from clients.comfyui import Comfy, GenerationError
from clients.llamacpp import inventory, prompt_session
from clients.ollama import Ollama
from services.characters import CHARACTERS, recognized_names
from services.generation import generate
from services.images import EXPORT_FORMATS, export_image, import_image
from services.lora_matching import Match, Rule, apply_matches, load_rules, match_loras
from services.processes import Processes
from services.progress import StepEstimate
from services.references import MAX_SELECTION, Reference, search_references
from services.workflow import Edit, choices
from storage.library import Library
from storage.roleplay import RoleplayStore
from ui import chrome
from ui.generation import GenerationForm
from ui.model_picker import fill_model_picker
from ui.pages import Pages
from ui.projects import Projects
from ui.roleplay import RoleplayPage
from ui.settings import SettingsPage


class Window(QMainWindow, Pages, Projects):
    def __init__(self, settings: Settings, config: Path, workspace: Path | None = None):
        super().__init__()
        self.settings, self.config = settings, config
        self.workspace = workspace
        self.gpu_lock = asyncio.Lock()
        self.library = Library(settings.database)
        self.processes = Processes()
        self.tasks: set[asyncio.Task] = set()
        self.worker = self.prompt_task = self.failed = self.inflight = None
        self.pending = []
        self.active_job = None
        self.integration_task = None
        self.open_setup = False
        self.series_task = self.archive_task = self.audit_task = None
        self.project_mode = False
        self.archive_report = []
        self.cancelled = asyncio.Event()
        self.frame_review = None
        self.result = self.source = self.mask = None
        self.result_recipe: tuple[Generation, tuple | None] | None = None
        self.prompt_origin: tuple[str, str] | None = None
        self.prompt_transfer = 0
        self.completed_frames = {False: [], True: []}
        self.live_frame = None
        self.frame_id = 0
        self.embedding_selection = {}
        self.zsa = False
        self.lora_scale = 1.0
        self.auto_lora = False
        self.lora_rules: list[Rule] = []
        self.excluded_loras: set[str] = set()
        self.web_enabled = False
        self.web_auto = False
        self.character_lookup: asyncio.Task | None = None
        self.web_results: list[Reference] = []
        self.web_selected: set[int] = set()
        self.web_task: asyncio.Task | None = None
        self.web_status = ""
        self.seed = -1
        self.nodes = {}
        self.closing = asyncio.Event()
        self.layout_settings = QSettings(
            str(config.parent / "interface.ini"), QSettings.Format.IniFormat
        )
        self.setWindowTitle(f"Sad0Loje SoftDev  ·  {VERSION}")
        self.setWindowIcon(QIcon(str(resource("resources/studio.ico"))))
        chrome.install(self)
        self.resize(1240, 850)
        self.setMinimumSize(820, 600)
        geometry = self.layout_settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        surface = QWidget()
        surface.setObjectName("studioSurface")
        outer = QVBoxLayout(surface)
        outer.setContentsMargins(18, 12, 18, 12)
        outer.setSpacing(12)
        header = QWidget()
        header.setObjectName("studioHeader")
        toolbar = QHBoxLayout(header)
        toolbar.setContentsMargins(12, 4, 4, 4)
        brand = QLabel("Sad0Loje SoftDev", header)
        brand.setObjectName("studioBrand")
        toolbar.addWidget(brand)
        toolbar.addStretch()
        self.button(toolbar, "Папка моделей", lambda: self.open_path(self.settings.comfy_models))
        self.theme_button = self.button(toolbar, "", self.toggle_theme)
        outer.addWidget(header)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        outer.addWidget(self.tabs, 1)
        self.setCentralWidget(surface)
        self.form = GenerationForm()
        fill_model_picker(
            self.form.prompt_model,
            [],
            self.layout_settings.value(self.prompt_model_key, "", type=str),
            "Из настроек Studio",
        )
        self.form.prompt_model.activated.connect(
            lambda: self.layout_settings.setValue(
                self.prompt_model_key, self.form.prompt_model.currentData()
            )
        )
        self.form.fields["checkpoint"].textActivated.connect(self.select_checkpoint)
        self.art_shortcut = QShortcut(QKeySequence("Ctrl+Shift+F9"), self)
        self.art_shortcut.setAutoRepeat(False)
        self.art_shortcut.activated.connect(self.form.adult_mode.toggle)
        self.form.adult_mode.toggled.connect(self.adult_mode_changed)
        self.form.discuss.clicked.connect(self.open_discussion)
        self.update_adult_mode_tooltip()
        editor = QWidget()
        editor.setObjectName("studioPanel")
        left = QVBoxLayout(editor)
        left.setContentsMargins(12, 12, 12, 12)
        left.setSpacing(10)
        left.addWidget(self.form)
        controls = QHBoxLayout()
        left.addLayout(controls)
        self.button(controls, "Сгенерировать", lambda: self.enqueue(), primary=True)
        self.button(controls, "Отмена", lambda: self.spawn(self.cancel()))
        controls.addStretch()
        self.form.seed_lock.clicked.connect(self.lock_seed)
        self.form.compose.clicked.connect(self.compose_prompt)
        self.form.edit_loras.clicked.connect(lambda: self.spawn(self.edit_loras()))
        self.form.open_loras.clicked.connect(self.open_lora_folder)
        preview = QWidget()
        preview.setObjectName("studioPanel")
        right = QVBoxLayout(preview)
        right.setContentsMargins(12, 12, 12, 12)
        right.setSpacing(10)
        self.image = QLabel("Здесь появится результат генерации")
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setObjectName("preview")
        self.image.setMinimumSize(260, 230)
        self.image.setSizePolicy(
            self.image.sizePolicy().Policy.Ignored, self.image.sizePolicy().Policy.Ignored
        )
        right.addWidget(self.image, 1)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        right.addWidget(self.progress)
        self.timing = QLabel()
        right.addWidget(self.timing)
        self.estimate = StepEstimate()
        self.generation_started: float | None = None
        self.generation_state = ""
        self.timing_timer = QTimer(self)
        self.timing_timer.setInterval(500)
        self.timing_timer.timeout.connect(self.update_timing)
        self.details = QLabel()
        right.addWidget(self.details)
        quick = QHBoxLayout()
        right.addLayout(quick)
        self.regenerate = self.button(quick, "Перегенерировать", self.regenerate_result)
        self.refine = self.button(quick, "Улучшить качество", self.refine_result)
        self.regenerate.setEnabled(False)
        self.refine.setEnabled(False)
        quick.addStretch()
        more = QToolButton()
        more.setText("Ещё")
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(more)
        menu.addAction("Открыть PNG", lambda: self.open_path(self.result))
        menu.addAction(
            "Папка результата", lambda: self.open_path(self.result.parent if self.result else None)
        )
        menu.addAction("Сохранить копию", self.copy_image)
        menu.addAction("Изображение → промпт…", self.pick_prompt_image)
        more.setMenu(menu)
        quick.addWidget(more)
        self.queue = QListWidget()
        self.queue.setMaximumHeight(110)
        self.form.advanced_form.addRow("Очередь", self.queue)
        actions = QHBoxLayout()
        self.form.advanced_form.addRow(actions)
        self.button(actions, "Убрать выбранную", self.remove_pending)
        self.button(actions, "Повторить ошибку", self.retry)
        self.button(actions, "Продолжить очередь", self.resume_queue)
        split = QSplitter()
        split.setHandleWidth(12)
        split.addWidget(editor)
        split.addWidget(preview)
        split.setSizes([470, 740])
        self.tabs.addTab(split, self.t("Генерация", "Generate"))
        safe_library = Library(self.project_library(False))
        self.roleplay = RoleplayPage(self, RoleplayStore(safe_library.path))
        self.tabs.addTab(self.roleplay, self.t("Ролевой чат", "Roleplay"))
        self.make_models()
        self.make_gallery()
        self.make_editor()
        self.preferences = SettingsPage(settings, config)
        self.tabs.addTab(self.preferences, self.t("Настройки", "Settings"))
        self.preferences.save.clicked.connect(self.save_preferences)
        self.preferences.start.clicked.connect(lambda: self.spawn(self.start_engines()))
        self.preferences.diagnostics.clicked.connect(lambda: self.spawn(self.show_diagnostics()))
        self.preferences.update.clicked.connect(lambda: self.spawn(self.update_check()))
        refresh = QPushButton(self.t("Проверить движки", "Check engines"))
        refresh.clicked.connect(lambda: self.spawn(self.discover()))
        self.statusBar().addPermanentWidget(refresh)
        self.apply_theme()
        self.load_project(False)

    def t(self, ru: str, en: str) -> str:
        return en if self.settings.language == "en" else ru

    def button(self, layout, label, action, primary=False) -> QPushButton:
        widget = QPushButton(label)
        if primary:
            widget.setObjectName("primary")
        widget.clicked.connect(action)
        layout.addWidget(widget)
        return widget

    def page(self, name: str) -> QVBoxLayout:
        body = QWidget()
        layout = QVBoxLayout(body)
        self.tabs.addTab(body, name)
        return layout

    def spawn(self, coroutine) -> asyncio.Task:
        task = asyncio.create_task(coroutine)
        self.tasks.add(task)
        task.add_done_callback(self.done)
        return task

    def done(self, task: asyncio.Task) -> None:
        self.tasks.discard(task)
        if not task.cancelled() and (error := task.exception()):
            self.error(error)

    def error(self, error: BaseException) -> None:
        logging.warning("Operation failed: %s", type(error).__name__)
        if isinstance(error, httpx.HTTPStatusError):
            from clients.runtime import http_message

            message = http_message(error)
        elif isinstance(error, httpx.TransportError):
            message = "Локальный API недоступен. Проверьте адрес и состояние движка."
        elif isinstance(error, (ValueError, GenerationError, TimeoutError)):
            message = str(error) or "Превышено время ожидания."
        else:
            message = f"Ошибка: {type(error).__name__}"
        self.recent_errors = [
            {
                "at": time.strftime("%H:%M:%S"),
                "text": message[:250],
                "mode": getattr(self, "project_mode", False),
            },
            *getattr(self, "recent_errors", []),
        ][:10]
        self.statusBar().showMessage(message)

    def http(self, endpoint: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=endpoint, timeout=15, trust_env=False)

    @staticmethod
    def render_key(checkpoint):
        return "render_profile/" + sha256(checkpoint.replace(chr(92), "/").encode()).hexdigest()

    def profile_key(self, checkpoint):
        identity = getattr(self, "checkpoint_ids", {}).get(checkpoint)
        return "render_sample/" + identity if identity else self.render_key(checkpoint)

    def personal_profile(self, checkpoint):
        raw = self.layout_settings.value(self.profile_key(checkpoint), "", type=str)
        if not raw:
            return {}
        try:
            values = json.loads(raw)
            checked = Generation(checkpoint=checkpoint, positive="profile", **values)
            return self.render_parameters(checked.model_dump())
        except (ValueError, TypeError):
            return {}

    @staticmethod
    def render_parameters(values):
        return {
            k: values[k]
            for k in (
                "width",
                "height",
                "steps",
                "cfg",
                "sampler",
                "scheduler",
                "vae",
                "denoise",
                "hires",
            )
        }

    def save_render_profile(self):
        values = self.form.values()
        name = values["checkpoint"]
        if not name:
            return
        profile = self.render_parameters(values)
        Generation(checkpoint=name, positive="profile", **profile)
        self.layout_settings.setValue(
            self.profile_key(name), json.dumps(profile, ensure_ascii=False)
        )
        self.statusBar().showMessage("Сохранены настройки для " + name, 4000)

    def use_render_profile(self, reset=False):
        name = self.form.fields["checkpoint"].currentText()
        if not name:
            return
        defaults = generation_preset(name)
        if reset:
            self.layout_settings.remove(self.render_key(name))
            self.layout_settings.remove(self.profile_key(name))
        selected = self.personal_profile(name) or defaults
        if not selected:
            selected = self.render_parameters(
                Generation(checkpoint=name, positive="profile").model_dump()
            )
        missing = self.form.apply_render_values(
            {"batch_count": 1, "batch_size": 1, "hires": 1, "denoise": 1, **selected}
        )
        if missing:
            self.statusBar().showMessage(
                "Применена замена. Недоступно в ComfyUI: " + ", ".join(missing), 7000
            )

    def select_checkpoint(self, checkpoint: str) -> None:
        self.form.fields["checkpoint"].setCurrentText(checkpoint)
        self.layout_settings.setValue("checkpoint", checkpoint)
        self.use_render_profile()
        if self.prompt_origin and prompt_profile(checkpoint) != prompt_profile(
            self.prompt_origin[0]
        ):
            self.statusBar().showMessage("Составьте промпт для выбранной модели.", 5500)

    def prompt_model(self) -> str:
        return (
            self.form.prompt_model.currentData()
            or self.preferences.fields["text_model"].currentText().strip()
        )

    @property
    def prompt_model_key(self) -> str:
        return "prompt_model_18plus" if self.project_mode else "prompt_model"

    async def discover(self) -> None:
        direct = list(inventory(self.workspace))
        self.roleplay.list_models(self.roleplay.models)

        def select_text(names):
            selected = self.layout_settings.value(self.prompt_model_key, "", type=str)
            if not selected and not names and direct:
                selected = direct[0]
            fill_model_picker(
                self.form.prompt_model, [*names, *direct], selected, "Из настроек Studio"
            )

        async def comfy():
            async with self.http(self.settings.comfy) as http:
                client = Comfy(http)
                await client.stats()
                nodes = await client.nodes()
                from app.prompt_profiles import set_local_families
                from services.lora_matching import checkpoint_families, checkpoint_ids

                names = choices(nodes, "CheckpointLoaderSimple", "ckpt_name") + choices(
                    nodes, "UNETLoader", "unet_name"
                )
                families = await asyncio.to_thread(
                    checkpoint_families, self.settings.comfy_models, names
                )
                self.checkpoint_ids = await asyncio.to_thread(
                    checkpoint_ids, self.settings.comfy_models, names
                )
                for filename in self.checkpoint_ids:
                    old = self.render_key(filename)
                    new = self.profile_key(filename)
                    if self.layout_settings.contains(old):
                        if not self.layout_settings.contains(new):
                            self.layout_settings.setValue(new, self.layout_settings.value(old))
                        self.layout_settings.remove(old)
                set_local_families(families)
                rules = await asyncio.to_thread(
                    load_rules, self.settings, choices(nodes, "LoraLoader", "lora_name")
                )
                self.nodes, self.lora_rules = nodes, rules
                previous = self.form.fields["checkpoint"].currentText()
                self.form.discover(self.nodes, self.project.form.get("checkpoint", ""))
                if not previous or previous != self.form.fields["checkpoint"].currentText():
                    self.use_render_profile()
                self.model_list()
                return (
                    "ComfyUI ✓"
                    if self.form.fields["checkpoint"].count()
                    else "ComfyUI · нет checkpoint"
                )

        async def ollama():
            async with self.http(self.settings.ollama) as http:
                client = Ollama(http)
                models = await client.models()
                text_models = await client.completion_models(models)
                select_text(text_models)
                self.roleplay.list_models(text_models)
                for key in ("text_model", "vision_model"):
                    field = self.preferences.fields[key]
                    selected = field.currentText()
                    field.clear()
                    field.addItems(text_models if key == "text_model" else models)
                    field.setCurrentText(selected)
                return (
                    "Ollama ✓"
                    if self.prompt_model() in text_models
                    else "Ollama · нет выбранной модели"
                )

        results = await asyncio.gather(comfy(), ollama(), return_exceptions=True)
        if not isinstance(results[1], str):
            select_text([])
            self.roleplay.list_models([])
            if direct:
                results[1] = f"GGUF · {len(direct)}"
            elif not self.settings.ollama_exe or not self.settings.ollama_exe.is_file():
                results[1] = "Текст · добавьте GGUF"
        if (
            not isinstance(results[0], str)
            and direct
            and not (
                self.settings.comfy_dir and (self.settings.comfy_dir / "ComfyUI/main.py").is_file()
            )
        ):
            results[0] = "Изображения · не подключены"
        self.statusBar().showMessage(
            "   |   ".join(
                value if isinstance(value, str) else f"{engine} · API недоступен"
                for engine, value in zip(("ComfyUI", "Ollama"), results, strict=True)
            )
        )

    def compose_prompt(self) -> None:
        if not self.prompt_task or self.prompt_task.done():
            self.prompt_task = self.spawn(self.compose())

    def compose_from_chat(
        self, context: str, history: list[dict[str, str]], card=None, *, illustrate=False
    ) -> None:
        if self.prompt_task and not self.prompt_task.done():
            raise ValueError("Дождитесь завершения текущего запроса промпта.")
        if not history:
            raise ValueError("Сначала начните диалог.")
        if card:
            context = f"Character: {card.name}. Appearance: {card.visual}\n{context}"
        self.prompt_task = self.spawn(self.compose(context, history, card, illustrate=illustrate))

    def apply_prompt(
        self, checkpoint: str, positive: str, negative: str, *, raw=None, source=None
    ) -> None:
        self.form.fields["positive"].setPlainText(positive)
        self.form.fields["negative"].setPlainText(negative)
        self.prompt_origin = checkpoint, positive.strip()
        self.prompt_trace = {
            "source": source
            if source is not None
            else self.form.fields["description"].toPlainText(),
            "raw": raw,
            "description": self.form.fields["description"].toPlainText(),
        }
        profile = prompt_profile(checkpoint, self.form.tags.isChecked())
        self.statusBar().showMessage(f"Промпт готов · {profile.name}")

    def show_transferred_prompt(self) -> None:
        self.prompt_transfer += 1
        self.form.setCurrentWidget(self.form.basic)
        self.tabs.setCurrentIndex(0)

    def refresh_lora_rules(self) -> None:
        self.lora_rules = load_rules(self.settings, choices(self.nodes, "LoraLoader", "lora_name"))

    def set_auto_lora(self, enabled: bool) -> None:
        if enabled and not self.lora_rules:
            self.refresh_lora_rules()
        self.auto_lora = enabled

    def effective_loras(self, checkpoint, configured, matches):
        rules = {rule.name: rule for rule in self.lora_rules}
        selected = {item.name: item for item in configured}
        selected.update((match.lora.name, match.lora) for match in matches)
        active = []
        for name, item in selected.items():
            rule = rules.get(name)
            if self.lora_rules and not rule:
                continue
            if rule and (rule.family or rule.checkpoints) and not rule.compatible(checkpoint):
                continue
            if item.enabled:
                if self.lora_scale == 0:
                    continue
                item = item.model_copy(
                    update={
                        key: max(-10, min(10, getattr(item, key) * self.lora_scale))
                        for key in ("strength_model", "strength_clip")
                    }
                )
                active.append(Match(item, "", item.trigger or (rule.trigger if rule else "")))
        return active

    def named_cards(self, description):
        import re

        text = description.casefold().replace("ё", "е")
        found = []
        for item in sorted(self.project.characters, key=lambda c: -len(c.name)):
            name = item.name.strip().casefold().replace("ё", "е")
            if not name:
                continue
            pattern = r"(?<!\w)" + re.escape(name) + r"(?!\w)"
            if any(
                not re.search(r"\b(?:без|не|without|no)\s+$", text[: m.start()])
                for m in re.finditer(pattern, text)
            ):
                found.append(item)
                if len(found) == 3:
                    break
            text = re.sub(pattern, " ", text)
        return found

    def automatic_loras(self) -> list[Match]:
        if not self.auto_lora:
            return []
        fields = self.form.fields
        from dataclasses import replace

        rules = self.lora_rules
        aliases = {
            c.lora: c.name for c in self.named_cards(fields["description"].toPlainText()) if c.lora
        }
        if aliases:
            rules = [
                replace(r, aliases=(aliases[r.name], *r.aliases), topic="character")
                if r.name in aliases
                else r
                for r in rules
            ]
        return match_loras(
            rules,
            fields["checkpoint"].currentText(),
            fields["positive"].toPlainText(),
            fields["description"].toPlainText(),
            self.form.configured_loras,
            self.excluded_loras,
        )

    def set_web_enabled(self, enabled: bool) -> None:
        self.web_enabled = enabled
        if not enabled:
            self.set_character_lookup(False)
            if self.web_task and not self.web_task.done():
                self.web_task.cancel()
                self.web_task = None
            self.web_results.clear()
            self.web_selected.clear()
            self.web_status = ""

    def set_character_lookup(self, enabled: bool) -> None:
        self.web_auto = self.web_enabled and enabled
        if not self.web_auto and self.character_lookup:
            self.character_lookup.cancel()
            self.character_lookup = None

    async def character_articles(self, name):
        if not self.web_enabled or not self.web_auto:
            return []
        async with httpx.AsyncClient(timeout=5, trust_env=False) as web:
            return await search_references(web, name + " " + CHARACTERS[name][1], "en")

    def active_references(self) -> tuple[Reference, ...]:
        if not self.web_enabled:
            return ()
        return tuple(item for item in self.web_results if item.page_id in self.web_selected)

    def start_reference_search(self, query: str, language: str) -> None:
        if not self.web_enabled:
            raise ValueError("Сначала включите интернет-справку.")
        if self.web_task and not self.web_task.done():
            return
        self.web_results.clear()
        self.web_selected.clear()
        self.web_status = "Ищу в Википедии…"
        self.web_task = self.spawn(self.lookup_references(query, language))

    async def lookup_references(self, query: str, language: str) -> None:
        if not self.web_enabled:
            return
        try:
            async with httpx.AsyncClient(timeout=10, trust_env=False) as http:
                results = await search_references(http, query, language)
        except (httpx.HTTPError, ValueError) as error:
            self.web_status = (
                str(error)
                if isinstance(error, ValueError)
                else "Википедия не ответила. Повторите поиск позже."
            )
        else:
            self.web_results = results
            self.web_status = "" if results else "Статьи не найдены. Уточните запрос."

    def select_reference(self, identifier: int, active: bool) -> None:
        if not self.web_enabled or not any(item.page_id == identifier for item in self.web_results):
            raise ValueError("Источник отсутствует в текущем списке.")
        if active and (identifier in self.web_selected or len(self.web_selected) < MAX_SELECTION):
            self.web_selected.add(identifier)
        elif not active:
            self.web_selected.discard(identifier)

    def open_reference(self, identifier: int) -> None:
        for item in self.web_results:
            if item.page_id == identifier:
                QDesktopServices.openUrl(QUrl(item.url))
                return

    @property
    def adult_art(self) -> bool:
        return self.form.adult_mode.isChecked()

    @property
    def explicit_art(self) -> bool:
        return self.adult_art and self.form.explicit_rating.isChecked()

    def update_adult_mode_tooltip(self) -> str:
        status = "Режим 18+" if self.adult_art else "Обычный режим (SFW)"
        self.form.adult_mode.setText("◆" if self.adult_art else "◇")
        self.form.adult_mode.setToolTip(f"{status} · Ctrl+Shift+F9")
        self.form.adult_mode.setAccessibleDescription(status)
        self.form.discuss.setVisible(self.adult_art)
        self.form.explicit_rating.setVisible(self.adult_art)
        if not self.adult_art:
            self.form.explicit_rating.setChecked(False)
        return status

    def adult_mode_changed(self) -> None:
        target = self.adult_art
        try:
            if target != self.project_mode:
                if self.workspace_busy():
                    raise ValueError("Дождитесь завершения активной задачи перед сменой режима.")
                self.save_project()
                self.load_project(target)
                self.prompt_transfer += 1
                self.archive_report = []
        except (OSError, ValueError) as error:
            self.form.adult_mode.blockSignals(True)
            self.form.adult_mode.setChecked(self.project_mode)
            self.form.adult_mode.blockSignals(False)
            self.update_adult_mode_tooltip()
            self.error(error)
            return
        self.statusBar().showMessage(self.update_adult_mode_tooltip(), 3500)

    async def compose(
        self,
        context: str = "",
        transcript: list[dict[str, str]] | None = None,
        card=None,
        *,
        illustrate=False,
    ) -> None:
        description = (
            self.form.fields["description"].toPlainText().strip() if transcript is None else context
        )
        if not description and transcript is None:
            raise ValueError("Введите исходное описание.")
        checkpoint = self.form.fields["checkpoint"].currentText()
        model = self.prompt_model()
        adult_art = self.adult_art
        explicit = self.explicit_art
        references = self.active_references()
        style = self.form.style.text()
        self.form.compose.setEnabled(False)
        self.statusBar().showMessage("Составляю промпт…")
        try:
            enriched = description
            prompt_refs = references
            names = recognized_names(description) if transcript is None else []
            if transcript is None:
                for local in self.named_cards(description):
                    enriched += f"\nCharacter reference: {local.name}, {local.visual[:800]}. Explicit user changes take priority."
                    names = [n for n in names if n.casefold() != local.name.casefold()]
            for name in names:
                _, series, visual = CHARACTERS[name]
                enriched += f"\nCharacter reference: {name} ({series}), {visual}. User changes take priority."
            if (
                self.web_enabled
                and self.web_auto
                and names
                and not references
                and not (self.web_task and not self.web_task.done())
            ):
                name = names[0]
                try:
                    lookup = asyncio.create_task(self.character_articles(name))
                    self.character_lookup = lookup
                    try:
                        rows = await lookup
                    except asyncio.CancelledError:
                        if asyncio.current_task().cancelling():
                            raise
                        rows = None
                    finally:
                        if self.character_lookup is lookup:
                            self.character_lookup = None
                    if self.web_enabled and self.web_auto and rows is not None:
                        found = next(
                            (r for r in rows if name.casefold() in r.title.casefold()), None
                        )
                        if found:
                            prompt_refs = (*references, found)
                            self.web_results = [
                                found,
                                *[r for r in self.web_results if r.page_id != found.page_id],
                            ]
                            self.web_status = "Справка для промпта · " + found.title
                        else:
                            self.web_status = "Нет точной статьи. Использовано локальное описание."
                except (httpx.HTTPError, ValueError):
                    self.web_status = "Википедия недоступна. Использовано локальное описание."
            async with prompt_session(self, model) as (client, alias):
                prompt = await client.compose(
                    enriched,
                    alias,
                    tags=self.form.tags.isChecked(),
                    cpu=self.settings.cpu,
                    style=style,
                    creative=self.layout_settings.value("creative_prompt", False, type=bool),
                    adult_art=adult_art,
                    explicit=adult_art if transcript is None else explicit,
                    checkpoint=checkpoint,
                    transcript=transcript,
                    references=prompt_refs,
                )
            if (
                checkpoint != self.form.fields["checkpoint"].currentText()
                or adult_art != self.adult_art
                or explicit != self.explicit_art
                or style != self.form.style.text()
                or model != self.prompt_model()
                or references != self.active_references()
            ):
                raise ValueError("Модель или режим изменились. Составьте промпт ещё раз.")
            if transcript is not None:
                self.form.fields["description"].setPlainText(context)
                lines = [f"{turn['role']}: {turn['content'][:500]}" for turn in transcript[-6:]]
                description = context + "\n\n" + "\n".join(lines)
            positive = prompt.positive_prompt
            warning = ""
            if card and card.lora:
                try:
                    match = self.character_lora(card.lora, checkpoint)
                    configured = {item.name: item for item in self.form.configured_loras}
                    configured[match.lora.name] = match.lora
                    self.form.set_loras(list(configured.values()))
                except ValueError as error:
                    warning = str(error)
            self.apply_prompt(
                checkpoint,
                positive,
                prompt.negative_prompt,
                raw=prompt._raw_prompt,
                source=description,
            )
            if warning:
                self.statusBar().showMessage(warning)
            if transcript is not None:
                self.show_transferred_prompt()
                if illustrate and not warning:
                    self.enqueue()
            elif self.form.automatic.isChecked():
                self.enqueue()
        finally:
            self.form.compose.setEnabled(True)

    def with_embeddings(self, checkpoint, positive, negative):
        root = self.settings.comfy_models
        if root:
            for name, side in self.embedding_selection.get(checkpoint, {}).items():
                token = "embedding:" + name
                if (
                    Path(name).name != name
                    or not (root / "embeddings" / (name + ".safetensors")).is_file()
                ):
                    continue
                from services.lightweight import compatibility

                if (
                    side in ("positive", "negative")
                    and compatibility(root / "embeddings" / (name + ".safetensors"), checkpoint)
                    == "несовместим"
                ):
                    raise ValueError(f"Embedding {name} не подходит к размерности модели.")
                if side == "positive" and token not in positive:
                    positive += ", " + token
                elif side == "negative" and token not in negative:
                    negative += ", " + token
        if (
            self.zsa
            and root
            and any(x in checkpoint.lower() for x in ("illustrious", "noob", "janku"))
        ):
            for side in ("POS", "NEG"):
                name = f"ZSA_IL_{side}_V2"
                token = "embedding:" + name
                if (root / "embeddings" / (name + ".safetensors")).is_file():
                    if side == "POS" and token not in positive:
                        positive += ", " + token
                    if side == "NEG" and token not in negative:
                        negative += ", " + token
        return positive, negative

    def generate_without_loras(self):
        try:
            settings = self.prepare_generation(skip_loras=True)
            self.enqueue(settings.model_copy(update={"batch_count": 1, "batch_size": 1}))
        except (ValueError, OSError) as exc:
            self.error(exc)

    def prepare_generation(self, *, skip_loras=False, local_prompt="") -> Generation:
        settings = (
            Generation.model_validate(
                {
                    **self.form.values(),
                    "positive": local_prompt,
                    "region_grid": "",
                    "region_left": "",
                    "region_right": "",
                }
            )
            if local_prompt
            else self.form.settings()
        )
        if self.prompt_origin:
            checkpoint, positive = self.prompt_origin
            if positive == settings.positive and prompt_profile(checkpoint) != prompt_profile(
                settings.checkpoint
            ):
                raise ValueError(
                    "Этот промпт составлен для другой модели. Составьте его заново или отредактируйте вручную."
                )
        matches = (
            []
            if skip_loras
            else self.effective_loras(settings.checkpoint, settings.loras, self.automatic_loras())
        )
        positive, negative = apply_defaults(
            apply_matches(
                pair_terms(settings.positive) if self.adult_art else settings.positive, matches
            ),
            settings.negative,
            settings.checkpoint,
            self.form.style.text(),
        )
        if self.explicit_art:
            positive = explicit_rating(positive, settings.checkpoint)
        positive, negative = self.with_embeddings(settings.checkpoint, positive, negative)
        loras = {match.lora.name: match.lora for match in matches}
        return settings.model_copy(
            update={"positive": positive, "negative": negative, "loras": list(loras.values())}
        )

    def enqueue(self, settings: Generation | None = None, edit: tuple | None = None) -> None:
        try:
            if settings is None and edit and edit[0] == "upscale":
                if not edit[3]:
                    raise ValueError("Выберите модель upscale.")
                settings = Generation(checkpoint="upscale", positive="upscale")
            self.add_jobs([(settings or self.prepare_generation(), edit)])
        except (OSError, ValueError) as error:
            self.error(error)

    def add_jobs(self, jobs: list[tuple]) -> None:
        previous = self.pending
        self.pending = [
            *previous,
            *(
                (
                    uuid4().hex,
                    settings.model_copy(update={"seed": settings.effective_seed(0)}),
                    edit,
                )
                for settings, edit in jobs
            ),
        ]
        try:
            self.persist_queue()
        except OSError:
            self.pending = previous
            raise
        self.show_queue()
        if not self.queue_paused:
            self.resume_queue()

    def resume_queue(self) -> None:
        self.queue_paused = False
        if self.pending and (self.worker is None or self.worker.done()):
            self.worker = self.spawn(self.run_queue())

    def show_queue(self) -> None:
        self.queue.clear()
        for identifier, settings, edit in self.pending:
            item = QListWidgetItem(f"{edit[0] if edit else 'txt2img'} · {settings.checkpoint}")
            item.setData(Qt.ItemDataRole.UserRole, identifier)
            self.queue.addItem(item)

    def remove_pending(self) -> None:
        item = self.queue.currentItem()
        if item:
            identifier = item.data(Qt.ItemDataRole.UserRole)
            self.remove_job(identifier)

    def move_job(self, identifier, step):
        index = next((i for i, job in enumerate(self.pending) if job[0] == identifier), -1)
        if index < 0 or step not in (-1, 1) or not 0 <= index + step < len(self.pending):
            return
        jobs = self.pending
        jobs.insert(index + step, jobs.pop(index))
        try:
            self.persist_queue()
        except OSError:
            jobs.insert(index, jobs.pop(index + step))
            raise
        self.show_queue()

    def remove_job(self, identifier: str) -> None:
        previous = self.pending
        self.pending = [task for task in previous if task[0] != identifier]
        try:
            self.persist_queue()
        except OSError:
            self.pending = previous
            raise
        self.show_queue()

    def retry(self) -> None:
        if self.failed:
            _, settings, edit = self.failed
            previous, self.failed = self.failed, None
            try:
                self.add_jobs([(settings, edit)])
            except OSError as error:
                self.failed = previous
                self.error(error)

    def regenerate_result(self) -> None:
        if self.result_recipe:
            settings, edit = self.result_recipe
            self.enqueue(
                settings.model_copy(update={"seed": -1, "batch_count": 1, "batch_size": 1}), edit
            )

    def variant_with_same_seed(self) -> None:
        if not self.result_recipe or self.result_recipe[1] or self.seed < 0:
            return
        try:
            settings = self.prepare_generation().model_copy(
                update={"seed": self.seed, "batch_count": 1, "batch_size": 1}
            )
            self.enqueue(settings)
        except ValueError as error:
            self.error(error)

    def refine_result(self) -> None:
        if self.result and self.result_recipe:
            settings, edit = self.result_recipe
            if edit and edit[0] == "upscale":
                return
            refinement = settings.model_copy(
                update={
                    "seed": -1,
                    "batch_count": 1,
                    "batch_size": 1,
                    "steps": min(150, max(36, settings.steps + 8)),
                    "denoise": 0.28,
                }
            )
            self.enqueue(refinement, ("img2img", self.result, None, ""))

    def display_generated(
        self, path: Path, seed: int, settings: Generation, edit: tuple | None
    ) -> None:
        log = self.completed_frames[self.project_mode]
        log.insert(0, [time.strftime("%H:%M:%S"), path.name, str(seed)])
        del log[30:]
        self.result_recipe = settings, edit
        self.regenerate.setEnabled(True)
        self.refine.setEnabled(not edit or edit[0] != "upscale")
        self.show_image(path, seed)

    async def run_queue(self) -> None:
        while self.pending and not self.queue_paused:
            self.active_job = self.pending.pop(0)
            _, settings, edit_input = self.active_job
            try:
                self.persist_queue()
            except OSError:
                self.pending.insert(0, self.active_job)
                self.active_job = None
                self.queue_paused = True
                raise
            self.show_queue()
            self.cancelled.clear()
            started = time.monotonic()
            self.generation_started = started
            self.set_generation_state("PREPARING")
            self.timing_timer.start()
            try:
                async with self.gpu_lock, self.http(self.settings.comfy) as http:
                    if self.cancelled.is_set():
                        self.set_generation_state("CANCELLED")
                        continue
                    comfy = Comfy(http)
                    if self.settings.live_preview:

                        def frame(data):
                            self.live_frame = data
                            self.frame_id += 1

                        comfy.preview = frame
                    edit = None
                    if edit_input:
                        mode, source, mask, model = edit_input
                        size = (
                            None
                            if mode == "upscale"
                            else (512, 512)
                            if mode == "ipadapter"
                            else (settings.width, settings.height)
                        )
                        from services.images import component_patch, detail_patch

                        patch = None
                        if mode == "detail" and model in {"crop", "part_crop"} and mask:
                            patch = await asyncio.to_thread(detail_patch, source, mask)
                        if (
                            mode == "detail"
                            and model in {"part", "part_crop"}
                            and mask
                            and not patch
                        ):
                            patch = await asyncio.to_thread(component_patch, source, mask, size)
                        encoded = (
                            patch[0]
                            if patch
                            else await asyncio.to_thread(
                                import_image, source, mask, size, mode == "detail"
                            )
                        )
                        remote = await comfy.upload(encoded)
                        edit = Edit(mode, remote, model, patch[1] if patch else None)
                    await generate(
                        comfy,
                        settings,
                        self.project_output,
                        self.library,
                        self.set_generation_state,
                        self.update_progress,
                        lambda identifier: self.set_inflight(comfy, identifier, settings),
                        lambda path, seed: self.display_generated(path, seed, settings, edit_input),
                        self.cancelled,
                        edit,
                    )
                state = "CANCELLED" if self.cancelled.is_set() else "COMPLETED"
                if self.generation_state.startswith("Почти однотонный"):
                    state = self.generation_state
                elif state == "COMPLETED" and not edit_input and settings.batch_count == 1:
                    key = "eta/" + settings.checkpoint.replace("/", "_")
                    seconds = time.monotonic() - started
                    self.layout_settings.setValue(key, seconds / settings.steps)
                    profile, samples = self.time_samples(settings)
                    self.layout_settings.setValue(profile, json.dumps(samples[-6:] + [seconds]))

                self.statusBar().showMessage(state)
                if state == "COMPLETED":
                    self.details.setText(
                        f"Seed: {self.seed}   ·   {time.monotonic() - started:.1f} s"
                    )
                    self.progress.setRange(0, 100)
                    self.progress.setValue(100)
                await self.load_gallery()
            except Exception as error:
                self.failed = self.active_job
                self.error(error)
            finally:
                self.result_revision = getattr(self, "result_revision", 0) + 1
                self.live_frame = None
                self.timing_timer.stop()
                self.generation_started = None
                self.timing.setText("—")
                if not self.closing.is_set():
                    self.active_job = None
                    self.persist_queue()

    def set_inflight(self, comfy: Comfy, identifier: str, settings: Generation) -> None:
        self.inflight = (comfy, identifier) if identifier else None
        if identifier:
            self.prompt_receipt = settings.model_dump(mode="json") | {"seed": str(settings.seed)}

    async def cancel(self) -> None:
        previous = self.pending
        self.pending = []
        try:
            self.persist_queue()
        except OSError as error:
            self.pending = previous
            self.error(error)
            return
        self.cancelled.set()
        if self.prompt_task and not self.prompt_task.done():
            self.prompt_task.cancel()
        self.statusBar().showMessage("CANCELLED")
        if self.inflight:
            client, identifier = self.inflight
            try:
                removed = await client.cancel(identifier, allow_interrupt=True)
                if removed and self.inflight == (client, identifier) and self.worker:
                    self.worker.cancel()
                    await asyncio.gather(self.worker, return_exceptions=True)
                    self.inflight = None
            except httpx.HTTPError:
                self.statusBar().showMessage(
                    "Локальная очередь очищена. ComfyUI недоступен для остановки текущего кадра."
                )

    def update_progress(self, value: int, maximum: int) -> None:
        if not 0 <= value <= maximum or maximum <= 0:
            return
        self.progress.setRange(0, maximum)
        self.progress.setValue(value)
        self.estimate.observe(value, maximum, time.monotonic())
        self.update_timing()

    def set_generation_state(self, state: str) -> None:
        self.generation_state = state
        if state in {"PREPARING", "QUEUED"}:
            self.estimate = StepEstimate()
            self.progress.setRange(0, 0)
        self.statusBar().showMessage(state)
        self.update_timing()

    def time_samples(self, job):
        import hashlib

        profile = [
            job.checkpoint,
            job.width,
            job.height,
            job.batch_size,
            job.hires,
            job.sampler,
            job.scheduler,
            job.steps,
        ]
        key = "timing/" + hashlib.sha256(json.dumps(profile).encode()).hexdigest()
        try:
            values = json.loads(self.layout_settings.value(key, "[]", type=str))
            return key, [v for v in values[-7:] if isinstance(v, (int, float)) and 0 < v < 86400]
        except (ValueError, TypeError):
            return key, []

    def update_timing(self) -> None:
        if self.generation_started is None:
            return
        now = time.monotonic()
        elapsed = duration(int(now - self.generation_started))
        estimate = self.estimate.remaining(now)
        if self.generation_state == "DOWNLOADING":
            remaining = "Сохранение изображения"
        elif self.estimate.total and self.estimate.step >= self.estimate.total:
            remaining = "Завершение обработки"
        elif estimate is None:
            remaining = "Ожидаем данные о шагах"
            if self.active_job and not self.active_job[2]:
                job = self.active_job[1]
                average = self.layout_settings.value(
                    "eta/" + job.checkpoint.replace("/", "_"), 0, type=float
                )
                _, samples = self.time_samples(job)
                if samples and job.batch_count == 1:
                    from statistics import median

                    left = int(median(samples) - now + self.generation_started)
                    remaining = (
                        f"По {len(samples)} замерам ≈ {duration(left)}"
                        if left > 0
                        else "Дольше обычного · ждём первый шаг"
                    )
                elif average and job.batch_count == 1:
                    remaining = f"По последнему кадру ≈ {duration(max(1, int(average * job.steps - now + self.generation_started)))}"
        else:
            remaining = f"Осталось ≈ {duration(estimate)} (текущий пакет)"
        self.timing.setText(f"Прошло {elapsed}  ·  {remaining}")

    def lock_seed(self) -> None:
        if self.seed >= 0:
            self.form.fields["seed"].setText(str(self.seed))

    def show_image(self, path: Path, seed: int) -> None:
        if self.result != path or not hasattr(self, "_pixmap"):
            self._pixmap = QPixmap(str(path))
        self.result, self.seed = path, seed
        if not self._pixmap.isNull():
            self.image.setPixmap(
                self._pixmap.scaled(
                    self.image.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.result:
            self.show_image(self.result, self.seed)

    def copy_image(self) -> None:
        if self.result:
            formats = {
                "PNG (*.png)": ".png",
                "PNG без промпта и метаданных (*.png)": ".png",
                "JPEG (*.jpg *.jpeg)": ".jpg",
                "WebP (*.webp)": ".webp",
            }
            name, selected = QFileDialog.getSaveFileName(
                self, "Сохранить копию", self.result.stem, ";;".join(formats)
            )
            if name:
                target = Path(name)
                if target.suffix.lower() not in EXPORT_FORMATS:
                    target = Path(f"{name}{formats[selected]}")
                clean = selected.startswith("PNG без")
                if clean and target.resolve() == self.result.resolve():
                    self.error(ValueError("Для чистой копии выберите другое имя файла."))
                    return
                self.spawn(asyncio.to_thread(export_image, self.result, target, clean=clean))

    def open_path(self, path: Path | None) -> None:
        if path and path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))

    def nativeEvent(self, event_type, message):
        if getattr(self, "studio_strip", False) and event_type == b"windows_generic_MSG":
            result = chrome.handle(self, message)
            if result is not None:
                return result
        return super().nativeEvent(event_type, message)

    def apply_theme(self) -> None:
        theme = "light" if self.settings.theme == "light" else "dark"
        stylesheet = "".join(
            resource(f"ui/{name}.qss").read_text(encoding="utf-8") for name in ("layout", theme)
        )
        self.setStyleSheet(stylesheet)
        chrome.refresh(self)
        self.theme_button.setText("Тёмная тема" if theme == "light" else "Светлая тема")

    def toggle_theme(self) -> None:
        theme = "dark" if self.settings.theme == "light" else "light"
        changed = self.settings.model_copy(update={"theme": theme})
        try:
            save_settings(self.config, changed, self.workspace)
        except OSError as error:
            self.error(error)
            return
        self.settings = changed
        self.preferences.fields["theme"].setCurrentText(theme)
        self.apply_theme()

    def save_preferences(self) -> None:
        try:
            if self.worker and not self.worker.done():
                raise ValueError("Дождитесь завершения очереди перед изменением настроек.")
            settings = Settings.model_validate(self.preferences.values() | {"first_run": False})
            if settings.database != self.settings.database and any(
                not chat.send.isEnabled() for chat in self.roleplay.chats
            ):
                raise ValueError("Дождитесь ответов в чатах перед сменой файла базы данных.")
            if self.workspace_busy():
                raise ValueError("Дождитесь завершения активной задачи перед сохранением настроек.")
            if settings.database != self.settings.database:
                self.save_project()
            prepare_model_dirs(settings)
            save_settings(self.config, settings, self.workspace)
            was_offline = self.settings.offline
            old_database = self.settings.database
            self.settings = settings
            if settings.offline and not was_offline:
                self.set_web_enabled(False)
            if settings.database != old_database:
                self.load_project(self.project_mode)
            self.apply_theme()
            self.spawn(self.discover())
            self.spawn(self.load_gallery())
        except (OSError, ValueError) as error:
            self.error(error)

    def restore_generation(self, data: dict) -> None:
        settings = Generation.model_validate(data)
        for key in ("checkpoint", "sampler", "scheduler", "vae"):
            field = self.form.fields[key]
            value = getattr(settings, key)
            if value and field.findText(value) < 0:
                field.addItem(value)
        self.form.load(settings.model_dump())
        self.lora_scale = 1.0
        self.excluded_loras.clear()
        self.prompt_transfer += 1
        self.auto_lora = False
        self.prompt_origin = None

    def closeEvent(self, event) -> None:
        try:
            self.save_project()
        except OSError as error:
            self.error(error)
        self.layout_settings.setValue("geometry", self.saveGeometry())
        self.closing.set()
        super().closeEvent(event)

    async def shutdown(self) -> None:
        tasks = list(self.tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.processes.close()


def duration(seconds: int) -> str:
    minutes, rest = divmod(seconds, 60)
    return f"{minutes} мин {rest:02} с" if minutes else f"{rest} с"
