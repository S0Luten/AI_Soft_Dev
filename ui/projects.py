import asyncio
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from PySide6.QtWidgets import QFileDialog

from app.prompt_defaults import NEGATIVE
from app.prompt_profiles import PONY_CHECKPOINT
from app.schema import Generation, Lora
from clients.comfyui import Comfy
from clients.llamacpp import prompt_session
from clients.ollama import Ollama
from clients.runtime import text_slot
from services.images import vision_image
from services.lora_matching import Match, apply_matches, checkpoint_family, load_rules, match_loras
from services.preflight import inspect_generation
from services.project_archive import (
    ArchivedChat,
    ArchivedFrame,
    Manifest,
    copy_member,
    import_frames,
    model_files,
    model_path,
    read_manifest,
    write_archive,
)
from services.workflow import choices
from storage.library import Library
from storage.projects import Character, Project, load_queue, read_json, save_queue, write_json
from storage.roleplay import RoleplayStore


class Projects:
    def project_path(self, mode: bool) -> Path:
        return self.settings.database.with_suffix(".18plus" if mode else ".sfw")

    def project_library(self, mode: bool) -> Path:
        # Older versions did not distinguish content. Keep those records behind the 18+ switch.
        database = self.settings.database
        return database if mode else database.with_name(f"{database.stem}.sfw.sqlite3")

    @property
    def project_output(self) -> Path:
        return self.settings.output / ("18-plus" if self.project_mode else "sfw")

    @property
    def queue_file(self) -> Path:
        return self.project_path(self.project_mode) / "queue.json"

    def workspace_busy(self) -> bool:
        return (
            self.active_job is not None
            or any(
                task and not task.done()
                for task in (
                    self.prompt_task,
                    self.series_task,
                    self.archive_task,
                    self.audit_task,
                    self.integration_task,
                )
            )
            or any(not chat.send.isEnabled() for chat in self.roleplay.chats)
        )

    def load_project(self, mode: bool) -> None:
        project = Project.model_validate(read_json(self.project_path(mode) / "project.json", {}))
        library = Library(self.project_library(mode))
        roleplay = RoleplayStore(library.path)
        pending, failed = load_queue(self.project_path(mode) / "queue.json")
        self.project_mode, self.project, self.library = mode, project, library
        self.pending, self.failed = pending, failed
        self.queue_paused = bool(pending)
        self.roleplay.change_store(roleplay)
        self.gallery.clear()
        self.query.clear()
        self.favorites.setChecked(False)
        self.reset_preview()
        self.source = self.mask = None
        self.editor_source.setText("Нет исходного изображения")
        self.editor_mask.setText("Маска не выбрана · белое редактируется")
        self.prompt_origin = self.prompt_trace = self.prompt_receipt = self.preflight = None
        self.prompt_audit = None
        self.embedding_selection.clear()
        self.zsa = False
        self.auto_lora = False
        self.excluded_loras.clear()
        self.set_web_enabled(False)
        checkpoint = self.form.fields["checkpoint"]
        default = Generation(checkpoint="-", positive="-").model_dump() | {
            "checkpoint": PONY_CHECKPOINT
            if checkpoint.findText(PONY_CHECKPOINT) >= 0
            else checkpoint.itemText(0),
            "description": "",
            "positive": "",
            "negative": ", ".join(NEGATIVE),
        }
        saved = project.form
        self.form.load(default | saved)
        if checkpoint.count():
            self.use_render_profile()
        self.form.style.setText(saved.get("style", ""))
        self.form.tags.setChecked(bool(saved.get("tags")))
        self.form.automatic.setChecked(bool(saved.get("automatic")))
        self.form.explicit_rating.setChecked(mode and bool(saved.get("explicit")))
        index = self.form.prompt_model.findData(
            self.layout_settings.value(self.prompt_model_key, "", type=str)
        )
        self.form.prompt_model.setCurrentIndex(max(0, index))
        self.show_queue()

    def save_project(self) -> None:
        self.project.form = self.form.values() | {
            "style": self.form.style.text(),
            "tags": self.form.tags.isChecked(),
            "automatic": self.form.automatic.isChecked(),
            "explicit": self.project_mode and self.form.explicit_rating.isChecked(),
        }
        write_json(self.project_path(self.project_mode) / "project.json", self.project.model_dump())

    def reset_preview(self) -> None:
        self.frame_review = None
        self.result = self.result_recipe = None
        self.seed = -1
        self.image.clear()
        self.image.setText("Здесь появится результат генерации")
        self.details.clear()
        self.timing.clear()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.regenerate.setEnabled(False)
        self.refine.setEnabled(False)

    def persist_queue(self) -> None:
        save_queue(self.queue_file, self.pending, self.active_job, self.failed)

    def other_space_cards(self) -> list[Character]:
        return Project.model_validate(
            read_json(self.project_path(not self.project_mode) / "project.json", {})
        ).characters

    def copy_character_to_current_space(self, name: str) -> None:
        card = next((card for card in self.other_space_cards() if card.name == name), None)
        if card is None:
            raise ValueError("Карточка отсутствует в другом пространстве.")
        if any(other.name.casefold() == name.casefold() for other in self.project.characters):
            raise ValueError("Карточка с этим именем уже есть в текущем пространстве.")
        self.save_character(card.model_dump())
        self.statusBar().showMessage(f"Карточка «{name}» скопирована.", 6000)

    def save_character(self, raw: dict, original: str = "") -> None:
        card = Character.model_validate(raw)
        if not card.name.strip():
            raise ValueError("Введите имя персонажа.")
        collection = [
            item
            for item in self.project.characters
            if item.name.casefold() not in {card.name.casefold(), original.casefold()}
        ]
        if len(collection) >= 100:
            raise ValueError("Можно сохранить до 100 карточек в режиме.")
        self.project.characters = [*collection, card]
        self.save_project()

    def use_character(self, chat, name: str) -> None:
        card = next((item for item in self.project.characters if item.name == name), None)
        if card is None:
            raise ValueError("Сохраните карточку персонажа.")
        self.layout_settings.setValue(chat.character_key, card.name)
        self.layout_settings.setValue(chat.character_key + "_card", card.model_dump_json())
        if card.greeting and not chat.store.count(chat.slot):
            chat.store.append_message(
                chat.slot, "assistant", card.greeting.replace("{{char}}", card.name)
            )
            chat.render(chat.store.history(chat.slot, chat.history_limit))

    def save_series(self, text: str) -> None:
        scenes = [line.strip() for line in text.splitlines() if line.strip()]
        self.project.series = Project(series=scenes).series
        self.save_project()

    def series_from_chat(self, chat) -> None:
        turns = chat.store.history(chat.slot, 12)
        scenes = [
            " ".join(turn["content"].split())[:700] for turn in turns if turn["role"] == "assistant"
        ]
        if not scenes:
            raise ValueError("Нужны ответы персонажа в чате.")
        self.save_series("\n".join(scenes[-6:]))

    def start_series(self, name: str, same_seed: bool) -> None:
        if self.workspace_busy():
            raise ValueError("Дождитесь завершения текущей задачи.")
        if not self.project.series:
            raise ValueError("Сохраните хотя бы одну сцену.")
        self.series_task = self.spawn(self.compose_series(name, same_seed))

    async def compose_series(self, name: str, same_seed: bool) -> None:
        scenes = tuple(self.project.series)
        fields = self.form.values()
        fields.update(positive="-", batch_size=1, batch_count=1)
        base = Generation.model_validate(fields)
        base_seed = base.effective_seed(0)
        card = next((item for item in self.project.characters if item.name == name), None)
        description_prefix = f"{card.name}. {card.visual}. " if card else ""
        loras = {lora.name: lora for lora in base.loras}
        if card and card.lora:
            match = self.character_lora(card.lora, base.checkpoint)
            loras[card.lora] = match.lora
        self.statusBar().showMessage("Составляю промпты серии…")
        queued = []
        async with prompt_session(self, self.prompt_model()) as (client, model):
            style = self.form.style.text()
            explicit = self.explicit_art
            tags = self.form.tags.isChecked()
            for index, scene in enumerate(scenes):
                source = description_prefix + scene
                prompt = await client.compose(
                    source,
                    model,
                    style=style,
                    tags=tags,
                    cpu=self.settings.cpu,
                    checkpoint=base.checkpoint,
                    adult_art=self.project_mode,
                    explicit=explicit,
                )
                manual = list(loras.values())
                automatic = (
                    match_loras(
                        self.lora_rules,
                        base.checkpoint,
                        prompt.positive_prompt,
                        source,
                        manual,
                        self.excluded_loras,
                    )
                    if self.auto_lora
                    else []
                )
                matches = self.effective_loras(base.checkpoint, manual, automatic)
                positive, negative = self.with_embeddings(
                    base.checkpoint,
                    apply_matches(prompt.positive_prompt, matches),
                    prompt.negative_prompt,
                )
                shot = base.model_copy(
                    update={
                        "description": source,
                        "positive": positive,
                        "negative": negative,
                        "loras": [match.lora for match in matches],
                        "seed": base_seed if same_seed else (base_seed + index) % (2**64),
                    }
                )
                queued.append((shot, None))
        self.add_jobs(queued)

    def character_lora(self, name: str, checkpoint: str) -> Match:
        available = choices(self.nodes, "LoraLoader", "lora_name")
        rules = load_rules(self.settings, [name] if name in available else [])
        if not rules or not rules[0].compatible(checkpoint):
            raise ValueError(f"LoRA карточки отсутствует или не подходит к checkpoint: {name}")
        lora = next(
            (
                item.model_copy(update={"enabled": True})
                for item in self.form.configured_loras
                if item.name == name
            ),
            Lora(name=name),
        )
        return Match(lora, "", lora.trigger or rules[0].trigger)

    async def check_preflight(self) -> None:
        self.preflight = None
        mode = self.project_mode
        settings = self.prepare_generation()
        async with self.http(self.settings.comfy) as http:
            client = Comfy(http)
            nodes, stats = await asyncio.gather(client.nodes(), client.stats())
        if mode != self.project_mode or settings != self.prepare_generation():
            raise ValueError("Параметры изменились. Запустите предпроверку ещё раз.")
        report = inspect_generation(settings, nodes, stats)
        family = checkpoint_family(settings.checkpoint)
        for rule in load_rules(
            self.settings, [item.name for item in settings.loras if item.enabled]
        ):
            if family and rule.family and rule.family != family:
                report["warnings"].append(
                    f"LoRA {rule.name} помечена как {rule.family}, checkpoint — {family}."
                )
        self.preflight = settings, report

    def generation_inspection(self) -> dict:
        try:
            offered = self.prepare_generation()
        except ValueError:
            offered = None
        check = self.preflight[1] if self.preflight and self.preflight[0] == offered else None
        audit = self.prompt_audit
        source = self.inspection_source()
        return {
            "trace": self.prompt_trace,
            "source": source,
            "offered": offered.model_dump(mode="json") | {"seed": str(offered.seed)}
            if offered
            else None,
            "submitted": self.prompt_receipt,
            "check": check,
            "audit": audit[2] if audit and audit[:2] == (source, offered) else None,
            "auditBusy": bool(self.audit_task and not self.audit_task.done()),
        }

    def inspection_source(self) -> str:
        description = self.form.fields["description"].toPlainText()
        if self.prompt_trace and description == self.prompt_trace["description"]:
            return self.prompt_trace["source"]
        return description

    def start_frame_check(self):
        if self.result and self.result_recipe and (not self.audit_task or self.audit_task.done()):
            recipe, _ = self.result_recipe
            self.audit_task = self.spawn(
                self.check_frame(self.result, recipe.description or recipe.positive)
            )

    async def check_frame(self, path, description):
        self.frame_review = None
        model = self.preferences.fields["vision_model"].currentText().strip()
        image = await asyncio.to_thread(vision_image, path)
        async with text_slot(self), self.http(self.settings.ollama) as http:
            text = await Ollama(http).check_frame(model, image, description, cpu=self.settings.cpu)
        if path == self.result:
            self.frame_review = (path, text)

    def start_prompt_audit(self) -> None:
        if not self.audit_task or self.audit_task.done():
            self.audit_task = self.spawn(self.audit_generation())

    async def audit_generation(self) -> None:
        source = self.inspection_source()
        if not source.strip():
            raise ValueError("Добавьте описание сцены для сверки.")
        recipe = self.prepare_generation()
        async with prompt_session(self, self.prompt_model()) as (client, model):
            audit = await client.audit_prompt(
                model,
                source,
                recipe.positive,
                recipe.negative,
                cpu=self.settings.cpu,
            )
        self.prompt_audit = source, recipe, audit.model_dump()

    def start_archive(self, operation: str, options: dict, chat) -> None:
        if self.workspace_busy():
            raise ValueError("Дождитесь завершения текущей задачи.")
        if operation == "export":
            path, _ = QFileDialog.getSaveFileName(
                self, "Архив проекта", "studio-project.zip", "ZIP (*.zip)"
            )
            if path:
                self.archive_task = self.spawn(self.export_archive(Path(path), options, chat))
        elif operation == "import":
            path, _ = QFileDialog.getOpenFileName(self, "Архив проекта", "", "ZIP (*.zip)")
            if path:
                self.archive_task = self.spawn(
                    self.import_archive(Path(path), bool(options.get("weights")))
                )

    def remember_archive(self, path, mode):
        key = "archives_" + str(mode)
        recent = self.layout_settings.value(key, [], type=list)
        self.layout_settings.setValue(
            key, [str(path), *[item for item in recent if item != str(path)][:4]]
        )

    async def export_archive(self, path: Path, options: dict, chat) -> None:
        project = self.project
        manifest = Manifest(
            adult=self.project_mode,
            characters=project.characters if options.get("characters") else [],
            series=project.series if options.get("series") else [],
            recipe=self.prepare_generation() if options.get("recipe") else None,
            chat=ArchivedChat(
                context=chat.read_context(),
                history=chat.store.history(chat.slot),
            )
            if options.get("chat")
            else None,
        )
        files = model_files(manifest.recipe)
        files.update(
            f"loras/{card.lora.replace(chr(92), '/')}" for card in manifest.characters if card.lora
        )
        assets = {}
        selected = set(options.get("frames", []))
        if selected:
            rows = await asyncio.to_thread(self.library.search)
            for row in rows:
                if row["id"] not in selected or not row["path"] or row["state"] != "COMPLETED":
                    continue
                image = Path(row["path"])
                if not image.is_file():
                    continue
                member = f"frames/{row['id']}.png"
                recipe = Generation.model_validate_json(row["metadata"])
                manifest.frames.append(
                    ArchivedFrame(file=member, created=row["created"], recipe=recipe)
                )
                assets[member] = image
                files.update(model_files(recipe))
        manifest.models = sorted(files)
        if options.get("weights") and self.settings.comfy_models:
            for name in manifest.models:
                if not name.endswith(".safetensors"):
                    continue
                file = model_path(self.settings.comfy_models, name)
                if file.is_file():
                    manifest.weights.append(name)
                    assets[f"weights/{name}"] = file
        await asyncio.to_thread(write_archive, path, manifest, assets)
        self.remember_archive(path, manifest.adult)
        self.statusBar().showMessage(f"Архив сохранён: {path.name}")

    async def import_archive(self, path: Path, weights: bool) -> None:
        library, output, models, mode = (
            self.library,
            self.project_output,
            self.settings.comfy_models,
            self.project_mode,
        )

        def unpack() -> Manifest:
            with ZipFile(path) as archive:
                manifest = read_manifest(archive)
                if manifest.adult != mode:
                    raise ValueError(
                        "Архив другого режима. Сначала переключите рабочее пространство."
                    )
                if weights and models:
                    for name in manifest.weights:
                        model_path(models, name)
                        if f"weights/{name}" not in archive.namelist():
                            raise ValueError(f"Вес отсутствует в архиве: {name}")
                    for name in manifest.weights:
                        copy_member(
                            archive, f"weights/{name}", model_path(models, name), 32_000_000_000
                        )
                import_frames(archive, manifest.frames, output, library)
                return manifest

        try:
            manifest = await asyncio.to_thread(unpack)
        except (BadZipFile, KeyError) as error:
            raise ValueError("Не удалось открыть архив проекта Studio.") from error
        existing = {card.name.casefold(): card for card in self.project.characters}
        for card in manifest.characters:
            if len(existing) < 100:
                existing.setdefault(card.name.casefold(), card)
        self.project.characters = list(existing.values())
        self.project.series = (
            Project(series=manifest.series).series if manifest.series else self.project.series
        )
        if manifest.chat:
            chat = manifest.chat
            slot = self.roleplay.store.import_chat(
                chat.context, [(turn.role, turn.content) for turn in chat.history]
            )
            self.roleplay.add_chat(slot)
        if manifest.recipe:
            self.restore_generation(manifest.recipe.model_dump())
        self.save_project()
        await self.load_gallery()
        self.remember_archive(path, mode)
        missing = []
        inventory = {
            f"{folder}/{name.replace(chr(92), '/')}"
            for folder, node, key in (
                ("checkpoints", "CheckpointLoaderSimple", "ckpt_name"),
                ("loras", "LoraLoader", "lora_name"),
                ("vae", "VAELoader", "vae_name"),
            )
            for name in choices(self.nodes, node, key)
        }
        for name in manifest.models:
            try:
                present = models and model_path(models, name).is_file()
            except ValueError:
                present = False
            if not present and name not in inventory:
                missing.append(name)
        self.archive_report = missing
        self.statusBar().showMessage("Архив импортирован.")
