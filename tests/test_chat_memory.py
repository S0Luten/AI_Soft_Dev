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
    assert db.feedback("a")["attempts"] == 5
    assert db.feedback("a")["best"][1] == 3
    assert not db.feedback("b")["count"]
    db.rate("0", 0)
    assert db.feedback("a")["best"] is None


def test_adaptive_limits_and_bonds():
    from clients.runtime import adaptive_context
    from services.chat_memory import Bond

    assert adaptive_context(8192, 4) == 2048
    assert adaptive_context(4096, 25) == 4096
    assert adaptive_context(12288, 14) == 8192
    recap = Recap(
        events="встреча",
        inventory="Ключ у Миры",
        promises="Ян обещал вернуться",
        relationships="",
        emotions="",
        bonds=[Bond(pair="Мира и Ян", trust=65, sympathy=52, tension=20, cause="Ян вернул ключ")],
    )
    assert "Ключ у Миры" in recap.render() and "Ян обещал вернуться" in recap.render()
    assert "65/52/20" in recap.render()


def test_variants_survive_reload_and_stay_out_of_context(tmp_path):
    path = tmp_path / "gallery.db"
    db = RoleplayStore(path)
    db.append_turn(1, "Старт", "0")
    for n in range(7):
        db.edit_turn(1, 1, str(n), str(n + 1), variant=True)
    db = RoleplayStore(path)
    assert db.alternatives(1) == ["6", "5", "4", "3", "2"]
    db.edit_turn(1, 1, "7", "5", variant=True)
    assert db.history(1)[-1]["content"] == "5" and db.count(1) == 2
    db.append_turn(2, "Другая сцена", "Ответ")
    assert db.alternatives(1)[0] == "7"
    db.append_turn(1, "Дальше", "Новое")
    assert db.alternatives(1) == []


def test_personal_group_history():
    cast = Cast(
        members=[Character(name="Аня"), Character(name="Ян")], speaker="Ян", individual=True
    )
    rows = [
        {"role": role, "content": text}
        for role, text in [
            ("user", "секрет"),
            ("assistant", "Аня: Спрошу"),
            ("user", "Привет"),
            ("assistant", "Ян: Здравствуй"),
        ]
    ]
    assert cast.personal_history(rows) == rows[2:]
    cast.individual = False
    assert cast.personal_history(rows) == rows


def test_results_guide(tmp_path):
    import json

    from storage.library import Library

    db = Library(tmp_path / "stats.db")
    for i, seconds in enumerate([8, 12, 11, 15]):
        params = dict(
            checkpoint="A",
            width=768,
            height=1024,
            seconds=seconds,
            operation="img2img" if i == 3 else "txt2img",
            loras=[{"name": "b"}, {"name": "a"}, {"name": "unused", "enabled": False}],
        )
        db.save(str(i), "now", "FAILED" if i == 2 else "COMPLETED", None, json.dumps(params))
        if i < 2:
            db.rate(str(i), 5, "")
    assert db.performance("A") == [[768, 1024, 2, 1, 0, 10]]
    assert db.feedback("A")["pairs"] == [["a", "b", 2, 2, []]]
    assert not db.performance("B")
