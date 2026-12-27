from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.schema import Lora


class LoraEditor(QDialog):
    def __init__(self, names: list[str], loras: list[Lora], parent=None, *, status: str = ""):
        super().__init__(parent)
        self.setWindowTitle("LoRA")
        self.resize(820, 380)
        layout = QVBoxLayout(self)
        self.available = set(names)
        self.configured_names = {lora.name for lora in loras}
        self.message = QLabel(
            status
            or "Включите LoRA для выбранной модели. Триггер добавляется автоматически при генерации."
        )
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Имя, тег или триггер")
        self.search.textChanged.connect(self.filter_rows)
        layout.addWidget(self.search)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Включена", "Файл", "Strength model", "Strength CLIP", "Описание", "Теги", "Триггер"],
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        for lora in loras:
            self.append(lora)
        for name in sorted(self.available - self.configured_names, key=str.casefold):
            self.append(Lora(name=name, enabled=False))
        self.settled: list[Lora] = []
        self.table.resizeColumnsToContents()
        row = QHBoxLayout()
        layout.addLayout(row)
        for label, fn in (
            ("Выше", lambda: self.move(-1)),
            ("Ниже", lambda: self.move(1)),
        ):
            button = QPushButton(label)
            button.clicked.connect(fn)
            row.addWidget(button)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def append(self, lora: Lora) -> None:
        index = self.table.rowCount()
        self.table.insertRow(index)
        enabled = QTableWidgetItem()
        enabled.setFlags(
            Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemIsUserCheckable
        )
        enabled.setCheckState(Qt.CheckState.Checked if lora.enabled else Qt.CheckState.Unchecked)
        self.table.setItem(index, 0, enabled)
        for column, value in enumerate(
            (
                lora.name,
                lora.strength_model,
                lora.strength_clip,
                lora.description,
                lora.tags,
                lora.trigger,
            ),
            1,
        ):
            item = QTableWidgetItem(str(value))
            if column == 1:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if lora.name not in self.available:
                    item.setToolTip("Файл отсутствует в текущем списке ComfyUI.")
                    item.setForeground(Qt.GlobalColor.gray)
            self.table.setItem(index, column, item)

    def values(self) -> list[Lora]:
        result = []
        for row in range(self.table.rowCount()):
            data = {
                field: self.table.item(row, column).text()
                for column, field in enumerate(
                    ("name", "strength_model", "strength_clip", "description", "tags", "trigger"), 1
                )
            }
            data["enabled"] = self.table.item(row, 0).checkState() == Qt.CheckState.Checked
            lora = Lora.model_validate(data)
            if lora.enabled and lora.name not in self.available:
                raise ValueError(f"Файл недоступен. Снимите отметку или верните файл: {lora.name}")
            if lora.name in self.configured_names or lora != Lora(name=lora.name, enabled=False):
                result.append(lora)
        return result

    def accept(self) -> None:
        try:
            self.settled = self.values()
        except ValueError as error:
            self.message.setText(str(error))
            return
        super().accept()

    def filter_rows(self, query: str) -> None:
        for index in range(self.table.rowCount()):
            match = any(
                query.casefold() in self.table.item(index, i).text().casefold() for i in (1, 5, 6)
            )
            self.table.setRowHidden(index, not match)

    def move(self, offset: int) -> None:
        row = self.table.currentRow()
        other = row + offset
        if row < 0 or not 0 <= other < self.table.rowCount():
            return
        for column in range(self.table.columnCount()):
            first = self.table.takeItem(row, column)
            second = self.table.takeItem(other, column)
            self.table.setItem(row, column, second)
            self.table.setItem(other, column, first)
        self.table.selectRow(other)
        self.filter_rows(self.search.text())
