from unittest.mock import AsyncMock

import pytest

from services.chat_json import Cast, export_history, import_history
from services.chat_memory import Recap, update_recap
from storage.projects import Character
from storage.roleplay import RoleplayStore


async def test_incremental_recap(tmp_path):
    store = RoleplayStore(tmp_path / "library.db")
    client = AsyncMock()
    client.chat.return_value = Recap(
        events="маяк", relationships="друзья", emotions="радость"
    ).model_dump_json()
    for i in range(6):
        store.append_turn(1, f"старый{i}", "да")
        store.append_turn(2, "не этот чат", "нет")
    assert await update_recap(store, 1, client, "test", 2048, True) == ""
    first = await update_recap(store, 1, client, "test", 8192, True)
    assert "маяк" in first
    assert "не этот чат" not in str(client.chat.call_args)
    assert store.recap(2) == (0, "")
    store = RoleplayStore(tmp_path / "library.db")
    assert await update_recap(store, 1, client, "test", 8192, True) == first
    assert client.chat.await_count == 1
    for i in range(6):
        store.append_turn(1, f"новый{i}", "да")
    before = store.recap(1)
    client.chat.return_value = "invalid"
    with pytest.raises(ValueError):
        await update_recap(store, 1, client, "test", 8192, True)
    assert store.recap(1) == before
    assert "маяк" in str(client.chat.call_args)
    assert "старый" not in str(client.chat.call_args)
    assert "новый" in str(client.chat.call_args)


def test_cast_archive(tmp_path):
    store = RoleplayStore(tmp_path / "library.db")
    members = [Character(name="Лина"), Character(name="Том")]
    cast = Cast(members=members, speaker="Лина", notes={"Лина": "ключ", "Том": "тайник"})
    assert "ключ" in cast.instructions() and "тайник" not in cast.instructions()
    store.append_turn(1, "привет", "привет")
    path = tmp_path / "chat.json"
    export_history(store, 1, path, dict(adult=False, cast=cast, auto_memory=False))
    _, data = import_history(store, path, False)
    assert data.cast == cast and not data.auto_memory
    data.cast.speaker = "Том"
    assert data.cast.current() == members[1]
    assert "ключ" not in data.cast.instructions()


def test_delete_chat_keeps_neighbors_and_replaces_last(tmp_path):
    path = tmp_path / "library.db"
    store = RoleplayStore(path)
    for slot in (1, 2):
        store.append_turn(slot, "вопрос", "ответ")
        store.save_context(slot, "сцена")
        store.save_recap(slot, 1, "память")
    assert store.delete_chat(2) == 3
    store = RoleplayStore(path)
    assert store.slots() == [1, 3]
    assert not store.history(2) and not store.context(2) and store.recap(2) == (0, "")
    assert store.count(1) == 2 and store.context(1) == "сцена" and store.recap(1) == (1, "память")
    assert store.delete_chat(3) == 1
    fresh = store.delete_chat(1)
    assert fresh > 3 and store.slots() == [fresh] and not store.history(fresh)


def test_long_recall_isolated(tmp_path):
    store = RoleplayStore(tmp_path / "library.db")
    store.append_turn(1, "Спрятала компас в сундуке", "Хорошо")
    store.append_turn(2, "Компас в шкафу", "Нет")
    with store.connection() as db:
        db.executemany(
            "INSERT INTO messages(slot,role,content) VALUES(1,'user',?)", [("другое",)] * 520
        )
    hits = store.recall(1, "Где компас?")
    assert len(hits) == 1 and "сундуке" in hits[0]
    store.append_turn(1, "нашла компас", "Да")
    assert len(store.recall(1, "компас", 0)) == 2


def test_story_roundtrip():
    from services.chat_json import Cast, Story

    group = Cast(story=Story(world="город на воде", perspective="third", initiative=100))
    restored = Cast.model_validate_json(group.model_dump_json())
    assert "город на воде" in restored.story.instructions()
    assert "третьего" in restored.story.instructions()
    assert not Cast.model_validate({}).story.continuation


def test_feedback_threshold(tmp_path):
    import json

    from storage.library import Library

    db = Library(tmp_path / "images.db")
    for n in range(5):
        db.save(str(n), "now", "COMPLETED", None, json.dumps(dict(checkpoint="a", steps=30, cfg=5)))
        db.rate(str(n), 5 if n < 3 else 1, "Лицо")
    assert db.feedback("a")["best"][1] == 3
    assert not db.feedback("b")["count"]
    db.rate("0", 0)
    assert db.feedback("a")["best"] is None
