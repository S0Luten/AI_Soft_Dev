import asyncio
import json
import subprocess
from pathlib import Path

import httpx
import yaml
from PySide6.QtCore import QFile, QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
)

from app.config import atomic_write
from app.schema import Lora
from app.version import VERSION
from clients.comfyui import Comfy
from clients.ollama import Ollama
from clients.runtime import text_slot
from services.images import transform, vision_image
from services.processes import diagnostics
from services.workflow import checkpoints, choices
from ui.dialog import show_dialog
from ui.discussion import DiscussionDialog
from ui.lora import LoraEditor


class Pages:
    def open_lora_folder(self) -> None:
        models = self.settings.comfy_models
        if models is None and self.settings.comfy_dir is not None:
            models = self.settings.comfy_dir / "ComfyUI" / "models"
        if models is None:
            self.error(ValueError("Укажите каталог моделей Studio в настройках."))
            return
        folder = models / "loras"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            self.open_path(folder)
        except OSError as error:
            self.error(error)

    async def edit_loras(self) -> None:
        self.form.edit_loras.setEnabled(False)
        try:
            status = ""
            try:
                async with self.http(self.settings.comfy) as http:
                    nodes = await Comfy(http).json("GET", "/object_info/LoraLoader", timeout=5)
                self.nodes.pop("LoraLoader", None)
                if "LoraLoader" in nodes:
                    self.nodes["LoraLoader"] = nodes["LoraLoader"]
                self.refresh_lora_rules()
                self.model_list()
            except httpx.HTTPError:
                status = "ComfyUI не ответил. Показан последний полученный список."
            names = choices(self.nodes, "LoraLoader", "lora_name")
            if not names and not status:
                status = "ComfyUI не нашёл LoRA. Добавьте .safetensors через кнопку «Папка» и откройте список снова."
            checkpoint = self.form.fields["checkpoint"].currentText()
            blocked = {
                rule.name
                for rule in self.lora_rules
                if (rule.family or rule.checkpoints) and not rule.compatible(checkpoint)
            }
            hidden = [item for item in self.form.configured_loras if item.name in blocked]
            dialog = LoraEditor(
                [name for name in names if name not in blocked],
                [item for item in self.form.configured_loras if item.name not in blocked],
                self,
                status=status,
            )
            if await show_dialog(dialog) == QDialog.DialogCode.Accepted:
                self.form.set_loras([*dialog.settled, *hidden])
        finally:
            self.form.edit_loras.setEnabled(True)

    def make_models(self) -> None:
        layout = self.page(self.t("Модели", "Models"))
        self.model_query = QLineEdit()
        self.model_query.setPlaceholderText("Поиск по имени файла")
        self.model_query.textChanged.connect(self.model_list)
        layout.addWidget(self.model_query)
        self.favorite_models = QCheckBox("Только избранные")
        self.favorite_models.toggled.connect(self.model_list)
        layout.addWidget(self.favorite_models)
        self.models = QListWidget()
        layout.addWidget(self.models)
        self.models.itemDoubleClicked.connect(self.select_model)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.button(row, "Избранное", self.toggle_model_favorite)
        self.button(row, "Псевдоним", self.rename_model)
        self.button(row, "Метаданные", lambda: self.spawn(self.model_metadata()))
        row = QHBoxLayout()
        layout.addLayout(row)
        self.button(row, "Экспорт пресета YAML", self.export_profile)
        self.button(row, "Импорт пресета YAML", self.import_profile)

    def model_list(self) -> None:
        self.models.clear()
        query = self.model_query.text().casefold()
        custom = json.loads(self.layout_settings.value("model_preferences", "{}"))
        for node, arg in (
            ("CheckpointLoaderSimple", "ckpt_name"),
            ("LoraLoader", "lora_name"),
            ("VAELoader", "vae_name"),
            ("UpscaleModelLoader", "model_name"),
            ("ControlNetLoader", "control_net_name"),
        ):
            for name in (
                checkpoints(self.nodes) if arg == "ckpt_name" else choices(self.nodes, node, arg)
            ):
                preferences = custom.get(f"{arg}:{name}", {})
                alias = preferences.get("alias", "")
                favorite = preferences.get("favorite", False)
                if self.favorite_models.isChecked() and not favorite:
                    continue
                if query not in f"{name} {alias}".casefold():
                    continue
                star = "★ " if favorite else ""
                title = f"{alias} ({name})" if alias else name
                item = QListWidgetItem(f"{star}{arg}   ·   {title}")
                item.setData(Qt.ItemDataRole.UserRole, (arg, name))
                self.models.addItem(item)
        current = self.upscale.currentText()
        models = choices(self.nodes, "UpscaleModelLoader", "model_name")
        if models != [self.upscale.itemText(i) for i in range(self.upscale.count())]:
            self.upscale.clear()
            self.upscale.addItems(models)
            self.upscale.setCurrentText(current)

    def toggle_model_favorite(self) -> None:
        self.edit_model_preferences(favorite=True)

    def rename_model(self) -> None:
        self.edit_model_preferences(favorite=False)

    def edit_model_preferences(self, *, favorite: bool) -> None:
        item = self.models.currentItem()
        if not item:
            return
        category, name = item.data(Qt.ItemDataRole.UserRole)
        custom = json.loads(self.layout_settings.value("model_preferences", "{}"))
        row = custom.setdefault(f"{category}:{name}", {})
        if favorite:
            row["favorite"] = not row.get("favorite", False)
        else:
            alias, accepted = QInputDialog.getText(
                self, "Псевдоним", name, text=row.get("alias", "")
            )
            if not accepted:
                return
            row["alias"] = alias.strip()
        self.layout_settings.setValue("model_preferences", json.dumps(custom, ensure_ascii=False))
        self.model_list()

    async def model_metadata(self) -> None:
        item = self.models.currentItem()
        if not item:
            return
        category, name = item.data(Qt.ItemDataRole.UserRole)
        folders = {
            "ckpt_name": "checkpoints",
            "lora_name": "loras",
            "vae_name": "vae",
            "model_name": "upscale_models",
            "control_net_name": "controlnet",
        }
        metadata = {}
        if name.endswith(".safetensors"):
            async with self.http(self.settings.comfy) as http:
                response = await http.get(
                    f"/view_metadata/{folders[category]}", params={"filename": name}
                )
                if response.status_code != 404:
                    metadata = response.raise_for_status().json()
        dialog = QMessageBox(
            QMessageBox.Icon.Information,
            "Метаданные модели",
            name,
            QMessageBox.StandardButton.Ok,
            self,
        )
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setInformativeText("Архитектура проверяется ComfyUI при запуске workflow.")
        if metadata:
            dialog.setDetailedText(json.dumps(metadata, ensure_ascii=False, indent=2))
        await show_dialog(dialog)

    def select_model(self, item: QListWidgetItem) -> None:
        category, name = item.data(Qt.ItemDataRole.UserRole)
        if category == "lora_name":
            checkpoint = self.form.fields["checkpoint"].currentText()
            if any(
                rule.name == name
                and (rule.family or rule.checkpoints)
                and not rule.compatible(checkpoint)
                for rule in self.lora_rules
            ):
                self.statusBar().showMessage("LoRA не подходит к текущей модели.")
                return
            loras = [
                lora.model_copy(update={"enabled": True}) if lora.name == name else lora
                for lora in self.form.configured_loras
            ]
            if not any(lora.name == name for lora in loras):
                loras.append(Lora(name=name))
            self.form.set_loras(loras)
        elif category == "ckpt_name":
            self.select_checkpoint(name)
        elif category == "vae_name":
            self.form.fields["vae"].setCurrentText(name)
        elif category == "model_name":
            self.upscale.setCurrentText(name)

    def export_profile(self) -> None:
        try:
            data = self.form.settings().model_dump(mode="json")
            data["prompt_style"] = self.form.style.text()
            data["prompt_tags"] = self.form.tags.isChecked()
            target, _ = QFileDialog.getSaveFileName(self, "YAML", "preset.yaml", "YAML (*.yaml)")
            if target:
                atomic_write(Path(target), yaml.safe_dump(data, allow_unicode=True).encode("utf-8"))
        except (OSError, ValueError) as error:
            self.error(error)

    def import_profile(self) -> None:
        source, _ = QFileDialog.getOpenFileName(self, "YAML", "", "YAML (*.yaml *.yml)")
        if source:
            try:
                data = yaml.safe_load(Path(source).read_text(encoding="utf-8"))
                self.restore_generation(data)
                self.form.style.setText(str(data.get("prompt_style", "")))
                self.form.tags.setChecked(bool(data.get("prompt_tags", False)))
            except (OSError, ValueError, yaml.YAMLError) as error:
                self.error(error)

    def make_gallery(self) -> None:
        layout = self.page(self.t("Галерея", "Gallery"))
        row = QHBoxLayout()
        layout.addLayout(row)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Поиск по метаданным")
        self.query.returnPressed.connect(lambda: self.spawn(self.load_gallery()))
        row.addWidget(self.query)
        self.favorites = QCheckBox("Избранное")
        self.favorites.toggled.connect(lambda: self.spawn(self.load_gallery()))
        row.addWidget(self.favorites)
        self.sort = QComboBox()
        self.sort.addItems(["Сначала новые", "Сначала старые"])
        self.sort.currentIndexChanged.connect(lambda: self.spawn(self.load_gallery()))
        row.addWidget(self.sort)
        self.button(row, "Обновить", lambda: self.spawn(self.load_gallery()))
        self.gallery = QListWidget()
        self.gallery.setIconSize(QSize(64, 64))
        self.gallery.itemDoubleClicked.connect(lambda: self.gallery_action("open"))
        layout.addWidget(self.gallery)
        row = QHBoxLayout()
        layout.addLayout(row)
        for label, action in (
            ("Открыть", "open"),
            ("Избранное", "favorite"),
            ("JSON", "json"),
            ("В генерацию", "repeat"),
            ("Удалить", "delete"),
        ):
            self.button(
                row, label, lambda checked=False, action=action: self.gallery_action(action)
            )

    async def load_gallery(self) -> None:
        library = self.library
        rows = await asyncio.to_thread(
            library.search,
            self.query.text(),
            self.favorites.isChecked(),
            self.sort.currentIndex() == 0,
        )
        if library is not self.library:
            return
        self.gallery.clear()
        for row in rows:
            data = json.loads(row["metadata"])
            text = f"{row['created'][:19]} · {row['state']} · {data['checkpoint']} · {data['seed']}"
            item = QListWidgetItem(("★ " if row["favorite"] else "") + text)
            if row["path"] and not hasattr(self, "react_ready"):
                item.setIcon(QIcon(row["path"]))
            item.setData(Qt.ItemDataRole.UserRole, row)
            self.gallery.addItem(item)

    def gallery_action(self, action: str) -> None:
        item = self.gallery.currentItem()
        if not item:
            return
        row = item.data(Qt.ItemDataRole.UserRole)
        path = Path(row["path"]) if row["path"] else None
        try:
            if action == "open":
                self.open_path(path)
            elif action == "favorite":
                self.library.favorite(row["id"], not row["favorite"])
            elif action == "repeat":
                self.restore_generation(json.loads(row["metadata"]))
                self.tabs.setCurrentIndex(0)
            elif action == "json":
                target, _ = QFileDialog.getSaveFileName(
                    self, "JSON", "metadata.json", "JSON (*.json)"
                )
                if target:
                    atomic_write(Path(target), row["metadata"].encode("utf-8"))
            elif action == "delete":
                self.remove_gallery_rows([row["id"]])
                return
            self.spawn(self.load_gallery())
        except (OSError, ValueError) as error:
            self.error(error)

    def remove_gallery_rows(self, identifiers: list[str]) -> None:
        if not isinstance(identifiers, list) or not all(
            isinstance(item, str) for item in identifiers
        ):
            raise ValueError("Некорректный выбор галереи.")
        selected = set(identifiers)
        rows = [
            self.gallery.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self.gallery.count())
        ]
        rows = [row for row in rows if row["id"] in selected]
        if not rows:
            return
        favorites = sum(bool(row["favorite"]) for row in rows)
        question = (
            f"Удалить записей: {len(rows)}? Связанные PNG будут перемещены в корзину Windows. "
            "Записи исчезнут из галереи."
        )
        if favorites:
            question += f" В том числе из избранного: {favorites}."
        library = self.library
        if (
            QMessageBox.question(self, "Очистка галереи", question)
            != QMessageBox.StandardButton.Yes
        ):
            return
        if library is not self.library:
            return
        failed = 0
        for row in rows:
            path = Path(row["path"]) if row["path"] else None
            try:
                if path and path.name == f"{row['id']}.png" and path.exists():
                    if (
                        path.is_symlink()
                        or not path.is_file()
                        or not QFile(str(path)).moveToTrash()
                    ):
                        raise OSError("Не удалось переместить файл в корзину.")
                library.remove(row["id"])
            except OSError:
                failed += 1
        self.spawn(self.load_gallery())
        self.statusBar().showMessage(
            f"Удалено: {len(rows) - failed}. Осталось из-за ошибок: {failed}."
        )

    def make_editor(self) -> None:
        layout = self.page(self.t("Редактор", "Editor"))
        self.editor_source = QLabel("Нет исходного изображения")
        self.editor_mask = QLabel("Маска не выбрана · белое редактируется")
        for label, kind in (("Исходное изображение…", "source"), ("PNG-маска…", "mask")):
            self.button(layout, label, lambda checked=False, kind=kind: self.select_file(kind))
        layout.addWidget(self.editor_source)
        layout.addWidget(self.editor_mask)
        self.upscale = QComboBox()
        layout.addWidget(self.upscale)
        for label, mode in (
            ("Img2img", "img2img"),
            ("Inpainting", "inpaint"),
            ("Upscale", "upscale"),
        ):
            self.button(layout, label, lambda checked=False, mode=mode: self.submit_edit(mode))
        self.crop = QLineEdit()
        self.crop.setPlaceholderText("Обрезка (необязательно): x1,y1,x2,y2")
        layout.addWidget(self.crop)
        self.button(layout, "Обрезать / изменить размер → PNG", self.transform_image)
        self.button(layout, "Открыть исходник", lambda: self.open_path(self.source))
        self.button(layout, "Открыть результат", lambda: self.open_path(self.result))
        self.button(layout, "Сравнить", lambda: self.spawn(self.compare_images()))
        self.button(
            layout, "Составить промпт по исходнику", lambda: self.request_image_prompt(self.source)
        )
        layout.addStretch()

    def pick_prompt_image(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Изображение для промпта",
            "",
            "Изображения (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff);;Все файлы (*)",
        )
        if filename:
            self.request_image_prompt(Path(filename))

    def open_discussion(self) -> None:
        if self.adult_art:
            self.spawn(self.discussion())

    async def discussion(self) -> None:
        dialog = DiscussionDialog(self)
        history: list[dict[str, str]] = []
        request = None

        async def answer(question: str) -> None:
            dialog.set_activity(True)
            dialog.set_status("Ollama готовит ответ…")
            model = self.prompt_model()
            message = {"role": "user", "content": question}
            try:
                async with text_slot(self), self.http(self.settings.ollama) as http:
                    reply = await Ollama(http).discuss(
                        model, [*history[-8:], message], cpu=self.settings.cpu
                    )
                history.extend((message, {"role": "assistant", "content": reply}))
                dialog.show_answer(question, reply)
                dialog.set_status("")
            except (httpx.HTTPError, ValueError) as error:
                self.error(error)
                dialog.set_status(self.statusBar().currentMessage())
            finally:
                dialog.set_activity(False)

        def submit() -> None:
            nonlocal request
            question = dialog.question.toPlainText().strip()
            if not question:
                return
            if self.prompt_task and not self.prompt_task.done():
                dialog.set_status("Дождитесь завершения текущего запроса к Ollama.")
                return
            request = self.prompt_task = self.spawn(answer(question))

        dialog.send.clicked.connect(submit)
        try:
            await show_dialog(dialog)
        finally:
            if request and not request.done():
                request.cancel()
                await asyncio.gather(request, return_exceptions=True)

    def request_image_prompt(self, source: Path | None) -> None:
        if source is None:
            self.error(ValueError("Выберите изображение для анализа."))
        elif self.prompt_task and not self.prompt_task.done():
            self.statusBar().showMessage("Дождитесь завершения текущего запроса к Ollama.")
        else:
            self.prompt_task = self.spawn(self.image_prompt(source))

    async def image_prompt(self, source: Path) -> None:
        model = self.preferences.fields["vision_model"].currentText().strip()
        checkpoint = self.form.fields["checkpoint"].currentText()
        adult_art = self.adult_art
        explicit = self.explicit_art
        style = self.form.style.text()
        self.statusBar().showMessage(f"Читаю изображение через {model or 'Ollama'}…")
        try:
            encoded = await asyncio.to_thread(vision_image, source)
            async with text_slot(self), self.http(self.settings.ollama) as http:
                prompt = await Ollama(http).describe_image(
                    encoded,
                    model,
                    style=style,
                    cpu=self.settings.cpu,
                    tags=self.form.tags.isChecked(),
                    adult_art=adult_art,
                    explicit=explicit,
                    analysis=self.layout_settings.value("vision_mode", "detailed", type=str),
                    checkpoint=checkpoint,
                )
        except OSError as error:
            raise ValueError("Не удалось открыть изображение. Проверьте формат и файл.") from error
        if (
            style != self.form.style.text()
            or checkpoint != self.form.fields["checkpoint"].currentText()
            or adult_art != self.adult_art
            or explicit != self.explicit_art
        ):
            raise ValueError("Модель или режим изменились. Составьте промпт ещё раз.")
        self.form.fields["description"].setPlainText(prompt.description)
        self.apply_prompt(
            checkpoint,
            prompt.positive_prompt,
            prompt.negative_prompt,
            raw=prompt._raw_prompt,
        )
        self.show_transferred_prompt()

    async def compare_images(self) -> None:
        if not self.source or not self.result:
            raise ValueError("Для сравнения нужны исходное изображение и результат.")
        dialog = QDialog(self)
        dialog.setWindowTitle("Исходник и результат")
        layout = QHBoxLayout(dialog)
        for path in (self.source, self.result):
            label = QLabel(dialog)
            label.setPixmap(
                QPixmap(str(path)).scaled(
                    480,
                    560,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            layout.addWidget(label)
        await show_dialog(dialog)

    def select_file(self, kind: str) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Изображение", "", "Images (*.png *.jpg *.webp)"
        )
        if filename:
            if kind == "source":
                self.mask = None
                self.editor_mask.clear()
            setattr(self, kind, Path(filename))
            getattr(self, f"editor_{kind}").setText(filename)

    def submit_edit(self, mode: str, control: str = "") -> None:
        if not self.source or (mode == "inpaint" and not self.mask):
            self.error(ValueError("Выберите исходное изображение. Для inpainting нужна маска."))
            return
        self.enqueue(
            edit=(
                mode,
                self.source,
                self.mask if mode == "inpaint" else None,
                control if mode == "controlnet" else self.upscale.currentText(),
            )
        )
        self.tabs.setCurrentIndex(0)

    def transform_image(self) -> None:
        if not self.source:
            self.error(ValueError("Выберите исходное изображение."))
            return
        target, _ = QFileDialog.getSaveFileName(self, "PNG", "edited.png", "PNG (*.png)")
        if target:
            try:
                crop = tuple(map(int, self.crop.text().split(","))) if self.crop.text() else None
                if crop and len(crop) != 4:
                    raise ValueError("Введите четыре координаты.")
                self.spawn(
                    asyncio.to_thread(
                        transform,
                        self.source,
                        Path(target),
                        self.form.fields["width"].value(),
                        self.form.fields["height"].value(),
                        crop,
                    )
                )
            except ValueError as error:
                self.error(error)

    async def start_engines(self, automatic=False) -> None:
        if getattr(self, "engines_starting", False):
            return
        self.engines_starting = True
        try:
            await self._start_local_engines(automatic)
        finally:
            self.engines_starting = False

    async def _start_local_engines(self, automatic):
        for engine in ("comfy", "ollama"):
            if (
                engine == "ollama"
                and self.settings.ollama_exe
                and not self.settings.ollama_exe.is_file()
            ):
                continue
            if engine == "comfy" and (
                not self.settings.comfy_dir
                or not (self.settings.comfy_dir / "ComfyUI/main.py").is_file()
            ):
                continue
            if (
                engine == "comfy"
                and self.settings.comfy_models
                and (automatic or self.settings.first_run)
            ):
                root = self.settings.comfy_models
                if (
                    not any(
                        next((root / folder).rglob(glob), None)
                        for folder in ("checkpoints", "diffusion_models")
                        for glob in ("*.safetensors", "*.ckpt", "*.sft")
                    )
                    and not self.settings.comfy_model_paths
                    and not any(
                        (self.settings.comfy_dir / "ComfyUI/models/checkpoints").glob(
                            "*.safetensors"
                        )
                    )
                ):
                    continue
            url = getattr(self.settings, engine)
            route = "/system_stats" if engine == "comfy" else "/api/tags"
            async with self.http(url) as http:
                try:
                    (await http.get(route, timeout=2)).raise_for_status()
                    continue
                except httpx.TransportError:
                    pass
            try:
                await self.processes.start(engine, self.settings)
            except ValueError as error:
                self.error(error)
                continue
            for _ in range(20):
                async with self.http(url) as http:
                    try:
                        if (await http.get(route, timeout=1)).is_success:
                            break
                    except httpx.TransportError:
                        pass
                await asyncio.sleep(1)
        await self.discover()

    async def show_diagnostics(self) -> None:
        report = await asyncio.to_thread(diagnostics, self.settings.output)
        dialog = QMessageBox(QMessageBox.Icon.Information, "Диагностика", report, parent=self)
        dialog.addButton(QMessageBox.StandardButton.Close)
        export = dialog.addButton("Экспорт", QMessageBox.ButtonRole.ActionRole)
        await show_dialog(dialog)
        if dialog.clickedButton() is export:
            target, _ = QFileDialog.getSaveFileName(self, "Диагностика", "diagnostics.txt")
            if target:
                atomic_write(Path(target), report.encode("utf-8"))

    async def update_check(self) -> None:
        if self.settings.offline:
            self.statusBar().showMessage("Включён локальный режим.")
            return
        from services.updates import latest, prepare_update

        if not self.settings.releases:
            raise ValueError("Укажите owner/repo в настройках обновлений.")
        release = await latest(self.settings.releases, VERSION)
        if not release:
            self.statusBar().showMessage("Обновления отсутствуют.")
            return
        buttons = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        dialog = QMessageBox(
            QMessageBox.Icon.Question,
            release["tag_name"],
            release.get("body") or "Скачать обновление?",
            buttons,
            self,
        )
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        if await show_dialog(dialog) != QMessageBox.StandardButton.Yes:
            return
        path = await prepare_update(release, self.settings.cache)
        dialog = QMessageBox(
            QMessageBox.Icon.Question,
            "Обновление",
            f"SHA-256 совпадает. Запустить {path.name}?",
            buttons,
            self,
        )
        if await show_dialog(dialog) == QMessageBox.StandardButton.Yes:
            subprocess.Popen([str(path)])
            self.close()
