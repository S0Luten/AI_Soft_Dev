import asyncio
import sqlite3

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from clients.ollama import Ollama
from storage.roleplay import PAGE_SIZE, RoleplayStore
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
        fill_model_picker(self.model, models, selected, "Авто · Nous Hermes, если установлена")

    def load(self, store: RoleplayStore) -> None:
        self.store = store
        self.context.setPlainText(store.context(self.slot))
        self.message.clear()
        self.render(store.history(self.slot, PAGE_SIZE))

    def render(self, history: list[dict[str, str]]) -> None:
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

    def read_context(self) -> str:
        context = self.context.toPlainText().strip()
        if len(context) > 1800:
            raise ValueError("Контекст чата должен содержать не более 1800 символов.")
        return context

    def submit(self) -> None:
        message = self.message.toPlainText().strip()
        if not message:
            return
        try:
            context = self.read_context()
            if len(message) > 1300:
                raise ValueError("Сообщение должно содержать не более 1300 символов.")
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
                self.model.currentData() or "",
                self.window.explicit_art,
            )
        )

    async def respond(
        self, message: str, context: str, adult_art: bool, selected: str, explicit=False
    ) -> None:
        store = self.store
        window = self.window
        settings = window.settings
        fallback = window.prompt_model()
        references = window.active_references()
        try:
            store.save_context(self.slot, context)
            history = store.history(self.slot, 128)
            memory = window.layout_settings.value(self.character_key + "_memory", "", type=str)
            recent = " ".join([entry["content"] for entry in history[-3:]] + [message]).casefold()
            facts = []
            for line in memory.splitlines():
                keys, separator, fact = line.partition("=")
                if not separator:
                    facts.append(line)
                elif any(
                    key.strip() and key.strip().casefold() in recent for key in keys.split(",")
                ):
                    facts.append(fact)
            if facts:
                context += "\n" + "\n".join(facts)[:1000]
            async with self.inference, window.http(settings.ollama) as http:
                client = Ollama(http)
                model = await client.roleplay_model(fallback, selected)
                tokens = await client.context_window(model, settings.roleplay_context)
                self.status.setText(f"{model} · отвечает…")
                reply = await client.roleplay(
                    model,
                    [*history, {"role": "user", "content": message}],
                    context,
                    cpu=settings.cpu,
                    adult_art=adult_art,
                    context_tokens=tokens,
                    references=references,
                    on_text=lambda text: setattr(self, "partial", text),
                    explicit=explicit,
                )
            store.append_turn(self.slot, message, reply)
            if store is self.store:
                self.message.clear()
                self.render(store.history(self.slot, PAGE_SIZE))
                self.status.setText(self.status.text() + f" · {model} · {tokens} токенов")
        except Exception:
            self.status.setText("Ответ не получен. Черновик можно отправить повторно.")
            raise
        finally:
            self.partial = ""
            self.send.setEnabled(True)
            self.message.setReadOnly(False)

    def extract_prompt(self) -> None:
        try:
            name = self.window.layout_settings.value(self.character_key, "", type=str)
            card = next(
                (item for item in self.window.project.characters if item.name == name), None
            )
            self.window.compose_from_chat(
                self.read_context(), self.store.history(self.slot, 32), card
            )
        except ValueError as error:
            self.window.error(error)
