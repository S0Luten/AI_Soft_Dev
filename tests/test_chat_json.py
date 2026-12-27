import json

import pytest
from PySide6.QtWidgets import QStackedWidget

from app.config import workspace_defaults
from services.chat_json import export_history, import_history, load_chat
from storage.roleplay import RoleplayStore
from ui.main_window import Window
from ui.react_window import StudioBridge


def test_full_dialog_round_trip(tmp_path):
    store = RoleplayStore(tmp_path / "library.sqlite3")
    old = store.import_chat(
        "Мир", [("user" if i % 2 == 0 else "assistant", f"Реплика {i}\n☃") for i in range(1200)]
    )
    path = tmp_path / "история.json"
    assert (
        export_history(
            store, old, path, dict(adult=True, title="Снег", context="Мир", memory="Маяк = север")
        )
        == 1200
    )
    with pytest.raises(ValueError, match="режим"):
        import_history(store, path, False)
    new, data = import_history(store, path, True)
    assert new == old + 1
    assert data.title == "Снег" and data.memory == "Маяк = север"
    assert store.history(old) == store.history(new)
    assert store.context(new) == "Мир"


@pytest.mark.parametrize(
    "bad",
    [
        "{",
        "[]",
        '{"messages": [null]}',
        '{"format": 88}',
        '[{"role":"user","content":"a"},{"role":"tool","content":"b"}]',
    ],
)
def test_invalid_document_creates_nothing(tmp_path, bad):
    store = RoleplayStore(tmp_path / "library.sqlite3")
    path = tmp_path / "bad.json"
    path.write_text(bad, encoding="utf-8")
    before = store.slots()
    with pytest.raises(ValueError):
        import_history(store, path, False)
    assert store.slots() == before


def test_external_dialogs(tmp_path):
    path = tmp_path / "dialog.json"
    rows = [{"role": "system", "content": "Факт"}, {"role": "user", "content": "Привет"}]
    for data in (rows, {"history": rows}, {"messages": rows}):
        path.write_text(json.dumps(data), encoding="utf-8-sig")
        chat = load_chat(path, False)
        assert chat.context == "Факт" and chat.messages[0].content == "Привет"
    path = path.with_suffix(".jsonl")
    path.write_text(
        '{"chat_metadata":{}}\n{"is_user":true,"mes":"А"}\n{"is_user":false,"mes":"Б"}',
        encoding="utf8",
    )
    chat = load_chat(path, False)
    assert [(m.role, m.content) for m in chat.messages] == [("user", "А"), ("assistant", "Б")]


@pytest.mark.asyncio
async def test_import_opens_separate_chat_with_preferences(tmp_path, qtbot):
    window = Window(workspace_defaults(tmp_path), tmp_path / "settings.yaml")
    qtbot.addWidget(window)
    bridge = StudioBridge(window, QStackedWidget(window))
    page = window.roleplay
    page.list_models(["test:latest"])
    page.store.append_turn(1, "A", "B")
    path = tmp_path / "chat.json"
    await bridge.write_chat(
        path,
        page.store,
        1,
        dict(model="test:latest", adult=False, title="Первый", memory="Память", context="Мир"),
    )
    await bridge.restore_chat(path, page.store, False)
    current = page.currentWidget()
    assert current.slot == bridge.active_chat and current.slot != 1
    assert current.model.currentData() == "test:latest"
    assert current.context.toPlainText() == "Мир"
    assert window.layout_settings.value(current.character_key + "_memory") == "Память"
    assert window.layout_settings.value(current.character_key + "_title") == "Первый"
    assert page.store.history(current.slot) == page.store.history(1)
