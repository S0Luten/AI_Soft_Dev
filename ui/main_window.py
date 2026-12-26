import asyncio
import logging
import time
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
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import Settings, save_settings
from app.paths import resource
from app.schema import Generation
from app.version import VERSION
from clients.comfyui import Comfy, GenerationError
from clients.ollama import Ollama
from services.generation import generate
from services.images import EXPORT_FORMATS, export_image, import_image
from services.processes import Processes
from services.progress import StepEstimate
from services.workflow import Edit
from storage.library import Library
from ui.dialog import show_dialog
from ui.generation import GenerationForm
from ui.pages import Pages
from ui.settings import SettingsPage


class Window(QMainWindow, Pages):
    def __init__(self, settings: Settings, config: Path):
        super().__init__()
        self.settings, self.config = settings, config
        self.library = Library(settings.database)
        self.processes = Processes()
        self.tasks: set[asyncio.Task] = set()
        self.worker = self.prompt_task = self.failed = self.inflight = None
        self.pending = []
        self.cancelled = asyncio.Event()
        self.result = self.source = self.mask = None
        self.result_recipe: tuple[Generation, tuple | None] | None = None
        self.seed = -1
        self.nodes = {}
        self.closing = asyncio.Event()
        self.layout_settings = QSettings()
        self.setWindowTitle(f"Local AI Studio  ·  {VERSION}")
        self.setWindowIcon(QIcon(str(resource("resources/studio.ico"))))
        self.resize(1240, 850)
        self.setMinimumSize(820, 600)
        geometry = self.layout_settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.form = GenerationForm()
        self.art_shortcut = QShortcut(QKeySequence("Ctrl+Shift+F9"), self)
        self.art_shortcut.setAutoRepeat(False)
        self.art_shortcut.activated.connect(self.form.adult_mode.toggle)
        self.form.adult_mode.toggled.connect(self.adult_mode_changed)
        self.update_adult_mode_tooltip()
        editor = QWidget()
        left = QVBoxLayout(editor)
        left.addWidget(self.form)
        controls = QHBoxLayout()
        left.addLayout(controls)
        self.button(controls, "В очередь", lambda: self.enqueue(), primary=True)
        self.button(controls, "Отмена", lambda: self.spawn(self.cancel()))
        self.button(controls, "Фиксировать seed", self.lock_seed)
        self.form.compose.clicked.connect(self.compose_prompt)
        self.form.edit_loras.clicked.connect(lambda: self.spawn(self.edit_loras()))
        preview = QWidget()
        right = QVBoxLayout(preview)
        self.image = QLabel("Здесь появится результат генерации")
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setObjectName("preview")
        self.image.setMinimumSize(260, 230)
        self.image.setSizePolicy(
            self.image.sizePolicy().Policy.Ignored, self.image.sizePolicy().Policy.Ignored
        )
        right.addWidget(self.image, 1)
        self.progress = QProgressBar()
        right.addWidget(self.progress)
        self.timing = QLabel("—")
        right.addWidget(self.timing)
        self.estimate = StepEstimate()
        self.generation_started: float | None = None
        self.generation_state = ""
        self.timing_timer = QTimer(self)
        self.timing_timer.setInterval(500)
        self.timing_timer.timeout.connect(self.update_timing)
        self.details = QLabel("—")
        right.addWidget(self.details)
        actions = QHBoxLayout()
        right.addLayout(actions)
        self.button(actions, "Открыть PNG", lambda: self.open_path(self.result))
        self.button(
            actions, "Папка", lambda: self.open_path(self.result.parent if self.result else None)
        )
        self.button(actions, "Сохранить копию", self.copy_image)
        quick = QHBoxLayout()
        right.addLayout(quick)
        self.regenerate = self.button(quick, "Перегенерировать", self.regenerate_result)
        self.refine = self.button(quick, "Улучшить качество", self.refine_result)
        self.regenerate.setEnabled(False)
        self.refine.setEnabled(False)
        self.button(quick, "Изображение → промпт…", self.pick_prompt_image)
        self.queue = QListWidget()
        self.queue.setMaximumHeight(110)
        right.addWidget(self.queue)
        actions = QHBoxLayout()
        right.addLayout(actions)
        self.button(actions, "Убрать выбранную", self.remove_pending)
        self.button(actions, "Повторить ошибку", self.retry)
        split = QSplitter()
        split.addWidget(editor)
        split.addWidget(preview)
        split.setSizes([470, 740])
        self.tabs.addTab(split, self.t("Генерация", "Generate"))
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
            message = f"API: HTTP {error.response.status_code}"
        elif isinstance(error, httpx.TransportError):
            message = "Локальный API недоступен. Проверьте адрес и состояние движка."
        elif isinstance(error, (ValueError, GenerationError, TimeoutError)):
            message = str(error) or "Превышено время ожидания."
        else:
            message = f"Ошибка: {type(error).__name__}"
        self.statusBar().showMessage(message)

    def http(self, endpoint: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=endpoint, timeout=15, trust_env=False)

    async def discover(self) -> None:
        async def comfy():
            async with self.http(self.settings.comfy) as http:
                client = Comfy(http)
                await client.stats()
                self.nodes = await client.nodes()
                self.form.discover(self.nodes)
                self.model_list()
                return (
                    "ComfyUI ✓"
                    if self.form.fields["checkpoint"].count()
                    else "ComfyUI · нет checkpoint"
                )

        async def ollama():
            async with self.http(self.settings.ollama) as http:
                models = await Ollama(http).models()
                for key in ("text_model", "vision_model"):
                    field = self.preferences.fields[key]
                    selected = field.currentText()
                    field.clear()
                    field.addItems(models)
                    field.setCurrentText(selected)
                return (
                    "Ollama ✓"
                    if self.settings.text_model in models
                    else "Ollama · нет выбранной модели"
                )

        results = await asyncio.gather(comfy(), ollama(), return_exceptions=True)
        self.statusBar().showMessage(
            "   |   ".join(
                value if isinstance(value, str) else f"{engine} · API недоступен"
                for engine, value in zip(("ComfyUI", "Ollama"), results, strict=True)
            )
        )

    def compose_prompt(self) -> None:
        if not self.prompt_task or self.prompt_task.done():
            self.prompt_task = self.spawn(self.compose())

    @property
    def adult_art(self) -> bool:
        return self.form.adult_mode.isChecked()

    def update_adult_mode_tooltip(self) -> str:
        status = "Художественный режим 18+" if self.adult_art else "Обычный режим (SFW)"
        self.form.adult_mode.setText("◆" if self.adult_art else "◇")
        self.form.adult_mode.setToolTip(f"{status} · Ctrl+Shift+F9")
        self.form.adult_mode.setAccessibleDescription(status)
        return status

    def adult_mode_changed(self) -> None:
        self.statusBar().showMessage(self.update_adult_mode_tooltip(), 3500)

    async def compose(self) -> None:
        description = self.form.fields["description"].toPlainText().strip()
        if not description:
            raise ValueError("Введите исходное описание.")
        self.form.compose.setEnabled(False)
        self.statusBar().showMessage("GENERATING_PROMPT")
        try:
            async with self.http(self.settings.ollama) as http:
                prompt = await Ollama(http).compose(
                    description,
                    self.preferences.fields["text_model"].currentText(),
                    tags=self.form.tags.isChecked(),
                    cpu=self.settings.cpu,
                    style=self.form.style.text(),
                    adult_art=self.adult_art,
                )
            self.form.fields["positive"].setPlainText(prompt.positive_prompt)
            self.form.fields["negative"].setPlainText(prompt.negative_prompt)
            self.statusBar().showMessage(f"Промпт готов · {prompt.style}")
            if self.form.automatic.isChecked():
                self.enqueue()
        finally:
            self.form.compose.setEnabled(True)

    def enqueue(self, settings: Generation | None = None, edit: tuple | None = None) -> None:
        try:
            if settings is None:
                if edit and edit[0] == "upscale":
                    if not edit[3]:
                        raise ValueError("Выберите модель upscale.")
                    settings = Generation(checkpoint="upscale", positive="upscale")
                else:
                    settings = self.form.settings()
            self.pending.append((uuid4().hex, settings, edit))
            self.show_queue()
            if self.worker is None or self.worker.done():
                self.worker = self.spawn(self.run_queue())
        except ValueError as error:
            self.error(error)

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
            self.pending = [task for task in self.pending if task[0] != identifier]
            self.show_queue()

    def retry(self) -> None:
        if self.failed:
            self.enqueue(*self.failed)

    def regenerate_result(self) -> None:
        if self.result_recipe:
            settings, edit = self.result_recipe
            self.enqueue(
                settings.model_copy(update={"seed": -1, "batch_count": 1, "batch_size": 1}), edit
            )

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
        self.result_recipe = settings, edit
        self.regenerate.setEnabled(True)
        self.refine.setEnabled(not edit or edit[0] != "upscale")
        self.show_image(path, seed)

    async def run_queue(self) -> None:
        while self.pending:
            _, settings, edit_input = self.pending.pop(0)
            self.show_queue()
            self.cancelled.clear()
            started = time.monotonic()
            self.generation_started = started
            self.set_generation_state("PREPARING")
            self.timing_timer.start()
            try:
                async with self.http(self.settings.comfy) as http:
                    comfy = Comfy(http)
                    edit = None
                    if edit_input:
                        mode, source, mask, model = edit_input
                        size = None if mode == "upscale" else (settings.width, settings.height)
                        encoded = await asyncio.to_thread(import_image, source, mask, size)
                        remote = await comfy.upload(encoded)
                        edit = Edit(mode, remote, model)
                    await generate(
                        comfy,
                        settings,
                        self.settings.output,
                        self.library,
                        self.set_generation_state,
                        self.update_progress,
                        lambda identifier: self.set_inflight(comfy, identifier),
                        lambda path, seed: self.display_generated(path, seed, settings, edit_input),
                        self.cancelled,
                        edit,
                    )
                state = "CANCELLED" if self.cancelled.is_set() else "COMPLETED"
                self.statusBar().showMessage(state)
                if state == "COMPLETED":
                    self.details.setText(
                        f"Seed: {self.seed}   ·   {time.monotonic() - started:.1f} s"
                    )
                    self.progress.setRange(0, 100)
                    self.progress.setValue(100)
                await self.load_gallery()
            except Exception as error:
                self.failed = (settings, edit_input)
                self.error(error)
            finally:
                self.timing_timer.stop()
                self.generation_started = None
                self.timing.setText("—")

    def set_inflight(self, comfy: Comfy, identifier: str) -> None:
        self.inflight = (comfy, identifier) if identifier else None

    async def cancel(self) -> None:
        if self.prompt_task and not self.prompt_task.done():
            self.prompt_task.cancel()
            self.statusBar().showMessage("CANCELLED")
            return
        self.cancelled.set()
        if self.inflight:
            client, identifier = self.inflight
            if await client.cancel(identifier):
                if self.inflight == (client, identifier) and self.worker:
                    self.worker.cancel()
                    await asyncio.gather(self.worker, return_exceptions=True)
                    self.inflight = None
                    if self.pending:
                        self.worker = self.spawn(self.run_queue())
                self.statusBar().showMessage("CANCELLED")
            else:
                confirm = QMessageBox(
                    QMessageBox.Icon.Warning,
                    "ComfyUI",
                    "Прервать задачу на сервере? Старые версии ComfyUI могут прервать "
                    "другую задачу, если очередь успела измениться.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    self,
                )
                confirm.setDefaultButton(QMessageBox.StandardButton.No)
                if await show_dialog(confirm) == QMessageBox.StandardButton.Yes:
                    if self.inflight == (client, identifier):
                        await client.cancel(identifier, allow_interrupt=True)
                self.statusBar().showMessage("Ожидается завершение задачи на сервере.")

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
                self.spawn(asyncio.to_thread(export_image, self.result, target))

    def open_path(self, path: Path | None) -> None:
        if path and path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))

    def apply_theme(self) -> None:
        theme = "light" if self.settings.theme == "light" else "dark"
        self.setStyleSheet(resource(f"ui/{theme}.qss").read_text(encoding="utf-8"))

    def save_preferences(self) -> None:
        try:
            if self.worker and not self.worker.done():
                raise ValueError("Дождитесь завершения очереди перед изменением настроек.")
            settings = Settings.model_validate(self.preferences.values() | {"first_run": False})
            library = Library(settings.database)
            save_settings(self.config, settings)
            self.settings, self.library = settings, library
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

    def closeEvent(self, event) -> None:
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
