import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.config import atomic_write
from storage.projects import Character
from storage.roleplay import RoleplayStore


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class Story(BaseModel):
    world: str = Field("", max_length=1800)
    goal: str = Field("", max_length=500)
    voice: str = Field("", max_length=400)
    perspective: Literal["auto", "first", "third", "narrator"] = "auto"
    initiative: int = Field(50, ge=0, le=100)
    emotion: int = Field(50, ge=0, le=100)
    pace: int = Field(50, ge=0, le=100)
    continuation: bool = False

    def instructions(self):
        def level(n, low, normal, high):
            return low if n < 34 else high if n > 66 else normal

        view = {
            "narrator": "Веди сцену как рассказчик от третьего лица. Описывай окружение и последствия выбора. Не сочиняй слова и решения пользователя.",
            "first": "От первого лица.",
            "third": "От третьего лица.",
            "auto": "Сохраняй лицо повествования.",
        }
        return " ".join(
            [
                view[self.perspective],
                level(
                    self.initiative,
                    "Реагируй на выбор собеседника.",
                    "Предлагай уместные действия.",
                    "Сам развивай сюжет, предложи новый ход.",
                ),
                level(
                    self.emotion,
                    "Сдержанные эмоции.",
                    "Покажи эмоции через поступки.",
                    "Выразительные эмоции и внутренние мысли.",
                ),
                level(
                    self.pace,
                    "Замедли сцену, удели внимание деталям.",
                    "Один сюжетный шаг за ответ.",
                    "Продвигай события быстро, без пересказов.",
                ),
                "Не решай за пользователя. Не приписывай герою неизвестные ему факты.",
                "Цель: " + self.goal if self.goal else "",
                "Манера речи: " + self.voice if self.voice else "",
                "Мир: " + self.world if self.world else "",
            ]
        )


class Cast(BaseModel):
    story: Story = Field(default_factory=Story)
    members: list[Character] = Field(default_factory=list, max_length=100)
    individual: bool = False
    speaker: str = Field("", max_length=80)
    notes: dict[str, str] = Field(default_factory=dict, max_length=100)

    def personal_history(self, rows):
        if not (self.individual and self.current()):
            return rows
        result = []
        for i, row in enumerate(rows):
            if row["role"] != "assistant" or not row["content"].startswith(self.speaker + ":"):
                continue
            if i and rows[i - 1]["role"] == "user":
                result.extend(rows[i - 1 : i + 1])
        return result

    def current(self):
        return next((c for c in self.members if c.name == self.speaker), None)

    def instructions(self):
        names = ", ".join(c.name for c in self.members)
        if self.current():
            return (
                f"Group: {names}. Respond only as {self.speaker}. Do not write other participants' lines. "
                f"Private notes for {self.speaker}: {self.notes.get(self.speaker, '')[:600]}"
            )
        return (
            "Sign each speaker's lines. Cast:\n"
            + "\n".join(f"{c.name}: {c.persona[:250]} {c.visual[:100]}" for c in self.members)[
                :1800
            ]
        )


class ChatFile(BaseModel):
    format: Literal["local-ai-studio.chat.v1"] = "local-ai-studio.chat.v1"
    adult: bool = Field(strict=True)
    title: str = Field("", max_length=70)
    context: str = Field("", max_length=1800)
    memory: str = Field("", max_length=4000)
    model: str = Field("", max_length=512)
    character: str = Field("", max_length=80)
    cast: Cast = Field(default_factory=Cast)
    auto_memory: bool = True
    messages: list[Message]
    character_card: Character | None = None


def load_chat(path: Path, adult: bool) -> ChatFile:
    try:
        text = path.read_text(encoding="utf-8-sig")
        if path.suffix.casefold() == ".jsonl":
            data = [json.loads(line) for line in text.splitlines() if line.strip()]
        else:
            data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Не удалось прочитать историю. Проверьте JSON и кодировку UTF-8.") from exc
    if isinstance(data, list):
        data = {"messages": data}
    if not isinstance(data, dict):
        raise ValueError("Ожидается объект чата или массив сообщений.")
    if "format" in data and data["format"] != "local-ai-studio.chat.v1":
        raise ValueError("Неизвестная версия формата чата.")
    if "format" in data and "adult" not in data:
        raise ValueError("В файле Studio отсутствует режим чата.")
    if "adult" in data and data["adult"] is not adult:
        raise ValueError("Переключитесь в исходный режим чата (SFW или 18+) и повторите импорт.")
    rows = data.get("messages", data.get("history"))
    if not isinstance(rows, list):
        raise ValueError("В файле нет массива messages или history.")
    messages = []
    notes = []
    for number, row in enumerate(rows, 1):
        try:
            if not isinstance(row, dict):
                raise ValueError
            if (
                number == 1
                and "mes" not in row
                and "role" not in row
                and ("chat_metadata" in row or "character_name" in row)
            ):
                continue
            if "mes" in row and isinstance(row.get("is_user"), bool):
                role = (
                    "system"
                    if row.get("is_system")
                    else ("user" if row["is_user"] else "assistant")
                )
                content = row["mes"]
            else:
                role, content = row.get("role"), row.get("content")
            if not isinstance(content, str) or not content.strip() or "\0" in content:
                raise ValueError
            if role == "system":
                notes.append(content)
            else:
                messages.append(Message(role=role, content=content))
        except ValueError as exc:
            raise ValueError(f"Проверьте роль и текст сообщения №{number}.") from exc
    if not messages and ("format" not in data or rows):
        raise ValueError("В файле нет реплик диалога.")
    context = data.get("context", "")
    if notes and isinstance(context, str):
        data["context"] = "\n".join(filter(None, [context, *notes]))
    data.setdefault("title", path.stem[:70])
    try:
        return ChatFile.model_validate(data | {"messages": messages, "adult": adult})
    except ValidationError as exc:
        field = exc.errors(include_input=False)[0]["loc"][0]
        raise ValueError(
            f"Проверьте поле {field}. Контекст вмещает 1800 символов, память — 4000."
        ) from exc


def import_history(store: RoleplayStore, path: Path, adult: bool):
    chat = load_chat(path, adult)
    slot = store.import_chat(chat.context, [(m.role, m.content) for m in chat.messages])
    return slot, chat


def export_history(store: RoleplayStore, slot: int, path: Path, metadata: dict) -> int:
    chat = ChatFile(messages=store.history(slot), **metadata)
    atomic_write(path, chat.model_dump_json(indent=2).encode("utf-8"))
    return len(chat.messages)
