import asyncio
import sqlite3

import httpx
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from clients.llamacpp import inventory, session
from clients.ollama import RU_ROLEPLAY_MODEL
from clients.runtime import http_message, text_slot
from services.chat_json import Cast
from services.chat_memory import update_recap
from storage.projects import Character
from storage.roleplay import PAGE_SIZE, RoleplayStore
from ui.dialog import show_dialog
from ui.model_picker import fill_model_picker


class RoleplayPage(QTabWidget):
    def __init__(self, window, store: RoleplayStore):
        super().__init__()
        self.inference = asyncio.Lock()
        self.window, self.store = window, store
        self.models: list[str] = []
        self.chats = []
        add = QPushButton("Новый чат", self)
        add.clicked.connect(self.create_chat)
        self.setCornerWidget(add)
        self.setTabsClosable(True)
        self.tabCloseRequested.connect(self.request_delete)
        self.load_chats()

    def load_chats(self) -> None:
        self.clear()
        for chat in self.chats:
            chat.deleteLater()
        self.chats.clear()
        for slot in self.store.slots():
            self.add_chat(slot)

    def add_chat(self, slot: int):
        chat = RoleplayChat(self.window, self.store, slot, self.inference)
        chat.list_models(self.models)
        self.chats.append(chat)
        self.addTab(chat, f"Чат {slot}")
        return chat

    def create_chat(self):
        chat = self.add_chat(self.store.create())
        self.setCurrentWidget(chat)
        return chat

    def request_delete(self, index):
        if chat := self.widget(index):
            self.window.spawn(self.delete_chat(chat))

    async def delete_chat(self, chat):
        window = self.window

        def available():
            return (
                chat in self.chats
                and chat.send.isEnabled()
                and not (window.archive_task and not window.archive_task.done())
            )

        if not available():
            raise ValueError("Дождитесь окончания ответа или работы с архивом.")
        prefs = window.layout_settings
        title = (
            prefs.value(chat.character_key + "_title", "", type=str).strip() or f"Чат {chat.slot}"
        )
        confirm = QMessageBox(window)
        confirm.setWindowTitle("Удаление чата")
        confirm.setIcon(QMessageBox.Icon.Warning)
        confirm.setTextFormat(Qt.TextFormat.PlainText)
        confirm.setText(f"Удалить «{title}»?")
        confirm.setInformativeText(
            "Переписка, контекст и память этого чата будут удалены без возможности отмены. Карточки в проекте и другие чаты сохранятся."
        )
        remove = confirm.addButton("Удалить чат", QMessageBox.ButtonRole.DestructiveRole)
        cancel = confirm.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
        confirm.setDefaultButton(cancel)
        confirm.setEscapeButton(cancel)
        await show_dialog(confirm)
        approved = confirm.clickedButton() is remove
        confirm.deleteLater()
        if not approved or not available():
            return None
        slot = self.store.delete_chat(chat.slot)
        for suffix in (
            "",
            "_title",
            "_memory",
            "_card",
            "_cast",
            "_auto",
            "_cpu",
            "_scene",
            "_length",
            "_draft",
        ):
            prefs.remove(chat.character_key + suffix)
        prefs.remove(chat.model_key)
        self.removeTab(self.indexOf(chat))
        self.chats.remove(chat)
        chat.deleteLater()
        target = next((item for item in self.chats if item.slot == slot), None)
        self.setCurrentWidget(target or self.add_chat(slot))
        return slot

    def change_store(self, store: RoleplayStore) -> None:
        if self.store.path != store.path:
            self.store = store
            self.load_chats()

    def list_models(self, models: list[str]) -> None:
        self.models = models
        for chat in self.chats:
            chat.list_models(models)


class RoleplayChat(QWidget):
    def __init__(self, window, store: RoleplayStore, slot: int, inference: asyncio.Lock):
        super().__init__()
        self.window, self.slot, self.inference = window, slot, inference
        prefix = "18plus_" if window.project_mode else ""
        self.model_key = f"roleplay_{prefix}model_{slot}"
        self.character_key = (
            f"roleplay_{'adult' if window.project_mode else 'sfw'}_character_{slot}"
        )
        layout = QVBoxLayout(self)
        model_row = QHBoxLayout()
        layout.addLayout(model_row)
        model_label = QLabel("Модель диалога")
        self.model = QComboBox()
        model_label.setBuddy(self.model)
        model_row.addWidget(model_label)
        model_row.addWidget(self.model, 1)
        self.list_models([])
        self.model.activated.connect(
            lambda: window.layout_settings.setValue(self.model_key, self.model.currentData())
        )
        layout.addWidget(QLabel("Контекст персонажей и мира"))
        self.history_limit = PAGE_SIZE
        self.partial = ""
        self.context = QPlainTextEdit()
        self.context.setPlaceholderText("Имена, роли, место действия и важные факты")
        self.context.setMaximumHeight(72)
        layout.addWidget(self.context)
        context_row = QHBoxLayout()
        layout.addLayout(context_row)
        window.button(context_row, "Сохранить контекст", self.save_context)
        context_row.addStretch()
        self.history = QPlainTextEdit()
        self.history.setReadOnly(True)
        layout.addWidget(self.history, 1)
        self.message = QPlainTextEdit()
        self.message.setPlaceholderText("Следующая реплика или действие")
        self.message.setMaximumHeight(88)
        layout.addWidget(self.message)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.send = window.button(actions, "Отправить", self.submit, primary=True)
        self.extract = window.button(actions, "Промпт из чата", self.extract_prompt)
        actions.addStretch()
        self.status = QLabel()
        layout.addWidget(self.status)
        self.load(store)

    def list_models(self, models: list[str]) -> None:
        selected = self.window.layout_settings.value(self.model_key, "", type=str)
        self.preferred = (
            RU_ROLEPLAY_MODEL if self.window.project_mode and RU_ROLEPLAY_MODEL in models else ""
        )
        label = (
            "Авто · Hydra RP RU 12B" if self.preferred else "Авто · Nous Hermes, если установлена"
        )
        direct = list(inventory(self.window.workspace))
        hydra = next((key for key in direct if "hydra" in key.casefold()), None)
        if RU_ROLEPLAY_MODEL in models or hydra:
            self.preferred = RU_ROLEPLAY_MODEL if RU_ROLEPLAY_MODEL in models else hydra
            fill_model_picker(
                self.model,
                [],
                "",
                "Hydra RP RU · "
                + ("Ollama" if self.preferred == RU_ROLEPLAY_MODEL else "llama.cpp"),
            )
            return
        if not models and direct:
            self.preferred = direct[0]
            label = "Авто · " + direct[0]
        fill_model_picker(self.model, [*models, *direct], selected, label)

    def load(self, store: RoleplayStore) -> None:
        self.memory_hits = []
        self.context_stats = {}
        self.store = store
        self.context.setPlainText(store.context(self.slot))
        self.message.setPlainText(
            self.window.layout_settings.value(self.character_key + "_draft", "", type=str)
        )
        self.render(store.history(self.slot, PAGE_SIZE))

    def render(self, history: list[dict[str, str]]) -> None:
        self.variants = self.store.alternatives(self.slot)
        self.history.setPlainText(
            "\n\n".join(
                ("Вы" if turn["role"] == "user" else "Персонаж") + "\n" + turn["content"]
                for turn in history
            )
        )
        self.history.moveCursor(QTextCursor.MoveOperation.End)
        self.status.setText(
            f"{self.store.count(self.slot)} сообщений · в запрос идут свежие реплики"
        )
        self.extract.setEnabled(bool(history))

    def save_context(self) -> None:
        try:
            self.store.save_context(self.slot, self.read_context())
        except (ValueError, OSError, sqlite3.Error) as error:
            self.window.error(error)
        else:
            self.window.statusBar().showMessage(f"Контекст чата {self.slot} сохранён", 3500)

    def cast(self):
        raw = self.window.layout_settings.value(self.character_key + "_cast", "{}", type=str)
        try:
            return Cast.model_validate_json(raw)
        except ValueError:
            return Cast()

    def save_cast(self, cast):
        self.window.layout_settings.setValue(self.character_key + "_cast", cast.model_dump_json())

    def active_card(self) -> Character | None:
        prefs = self.window.layout_settings
        name = prefs.value(self.character_key, "", type=str)
        if not name:
            return None
        card = next((item for item in self.window.project.characters if item.name == name), None)
        if card:
            return card
        snapshot = prefs.value(self.character_key + "_card", "", type=str)
        if snapshot:
            try:
                return Character.model_validate_json(snapshot)
            except ValueError:
                pass
        return None

    def read_context(self) -> str:
        context = self.context.toPlainText().strip()
        if len(context) > 1800:
            raise ValueError("Контекст чата должен содержать не более 1800 символов.")
        return context

    def submit(self, *, retry=None) -> None:
        message = retry[1] if retry else self.message.toPlainText().strip()
        if not message:
            return
        try:
            context = self.read_context()
        except ValueError as error:
            self.window.error(error)
            return
        self.send.setEnabled(False)
        self.message.setReadOnly(True)
        self.status.setText("Ожидание локальной модели…")
        self.window.spawn(
            self.respond(
                message,
                context,
                self.window.adult_art,
                self.model.currentData() or self.preferred,
                self.window.explicit_art,
                retry=retry,
            )
        )

    async def respond(
        self, message: str, context: str, adult_art: bool, selected: str, explicit=False, retry=None
    ) -> None:
        store = self.store
        window = self.window
        settings = window.settings
        cpu = window.layout_settings.value(self.character_key + "_cpu", settings.cpu, type=bool)
        fallback = window.prompt_model()
        references = window.active_references()
        try:
            store.save_context(self.slot, context)
            cast = self.cast()
            if cast.members:
                context += "\n" + cast.instructions()
            if card := cast.current() or self.active_card():
                context = (
                    f"Your character is {card.name}.\nPersona: {card.persona}\n"
                    f"Appearance: {card.visual}\nDialogue examples: {card.examples[:1200]}\n"
                    f"Current scene notes: {context}"
                )
            history = store.history(self.slot, 256)
            continuing = bool(retry and len(retry) > 3)
            if retry and not continuing:
                history = history[:-2]
            individual = bool(cast.individual and cast.current())
            if individual:
                if retry and not retry[2].startswith(cast.speaker + ":"):
                    raise ValueError("Для повтора выберите автора последней реплики.")
                history = cast.personal_history(history)
                context += "\nУчитывай только личные разговоры и общие сведения о мире. Не додумывай чужие беседы."
            memory = window.layout_settings.value(self.character_key + "_memory", "", type=str)
            from services.chat_memory import lore_context

            if not individual:
                context += "\n" + lore_context(memory, history, message)
            context += "\n" + window.layout_settings.value(
                self.character_key + "_scene", "", type=str
            )
            context = cast.story.instructions() + "\n" + context
            if retry and not continuing:
                context += "\nДай другой вариант ответа с новым действием и формулировкой."
            async with (
                self.inference,
                text_slot(window),
                session(window.workspace, settings, selected, fallback, cpu) as (
                    client,
                    model,
                    tokens,
                ),
            ):
                warning = ""
                summary = ""
                memory_hits = []
                if not individual and window.layout_settings.value(
                    self.character_key + "_auto", True, type=bool
                ):
                    self.status.setText("Проверяю память диалога…")
                    summary = store.recap(self.slot)[1]
                    if not retry:
                        try:
                            summary = await update_recap(
                                store, self.slot, client, model, tokens, cpu
                            )
                        except (ValueError, httpx.HTTPError, sqlite3.Error, RuntimeError):
                            warning = " · память не обновилась"
                    if tokens >= 4096 and len(history) > 4:
                        try:
                            memory_hits = await asyncio.to_thread(
                                store.recall, self.slot, message, 6 if retry else 4
                            )
                        except sqlite3.Error:
                            warning += " · поиск памяти недоступен"
                self.memory_hits = memory_hits
                self.status.setText(f"{model} · отвечает…")
                reply = await client.roleplay(
                    model,
                    [*history, {"role": "user", "content": message}],
                    context,
                    summary=summary,
                    memories=memory_hits,
                    auto_continue=cast.story.continuation,
                    length=window.layout_settings.value(
                        self.character_key + "_length", "detailed", type=str
                    ),
                    cpu=cpu,
                    adult_art=adult_art,
                    context_tokens=tokens,
                    references=references,
                    on_text=lambda text: setattr(self, "partial", text),
                    explicit=explicit,
                )
            if not continuing and cast.current() and not reply.startswith(cast.speaker + ":"):
                reply = cast.speaker + ": " + reply
            if retry:
                if continuing:
                    if reply.strip() == retry[2].strip():
                        raise ValueError("Модель повторила ответ. Попробуйте продолжить ещё раз.")
                    reply = retry[2].rstrip() + "\n" + reply.removeprefix(retry[2]).strip()
                store.edit_turn(self.slot, retry[0], retry[2], reply, variant=True)
            else:
                store.append_turn(self.slot, message, reply)
            if store is self.store:
                if not retry:
                    self.message.clear()
                    window.layout_settings.remove(self.character_key + "_draft")
                self.context_stats = getattr(client, "context_stats", {})
                self.render(store.history(self.slot, PAGE_SIZE))
                self.status.setText(
                    self.status.text()
                    + f" · {model} · {self.context_stats.get('window', tokens)} токенов"
                    + warning
                )
        except Exception as exc:
            if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
                reason = "Истекло время ожидания модели. Проверьте нагрузку и размер контекста."
            elif isinstance(exc, httpx.HTTPStatusError):
                reason = http_message(exc)
            elif isinstance(exc, httpx.TransportError):
                reason = "Прервалась связь с локальным движком. Проверьте доступную память."
            elif isinstance(exc, ValueError):
                reason = str(exc)[:240]
            else:
                reason = f"Ошибка чата ({type(exc).__name__})."
            self.status.setText(reason + " Черновик сохранён в поле ввода.")
            raise
        finally:
            self.partial = ""
            self.send.setEnabled(True)
            self.message.setReadOnly(False)

    def extract_prompt(self, *, illustrate=False, index=None) -> None:
        try:
            cast = self.cast()
            card = cast.current() or self.active_card()
            context = self.read_context()
            if cast.members and not card:
                context += "\n" + "\n".join(f"{c.name}: {c.visual}" for c in cast.members)[:1000]
            history = (
                self.store.history(self.slot, 32)
                if index is None
                else self.store.history(self.slot)[max(0, index - 31) : index + 1]
            )
            from services.chat_memory import lore_context

            memory = self.window.layout_settings.value(self.character_key + "_memory", "", type=str)
            if cast.individual and cast.current():
                history = cast.personal_history(history)
            else:
                context += "\n" + lore_context(memory, history, "").split("Продвигай сцену")[0]
            context += "\n" + self.window.layout_settings.value(
                self.character_key + "_scene", "", type=str
            )
            self.window.compose_from_chat(context, history, card, illustrate=illustrate)
        except ValueError as error:
            self.window.error(error)
