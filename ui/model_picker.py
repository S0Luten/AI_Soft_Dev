from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QComboBox


def fill_model_picker(field: QComboBox, models: list[str], selected: str, default: str) -> None:
    with QSignalBlocker(field):
        field.clear()
        field.addItem(default, "")
        for model in models:
            field.addItem(model, model)
        if selected and field.findData(selected) < 0:
            field.addItem(f"{selected} · недоступна", selected)
        field.setCurrentIndex(field.findData(selected))
