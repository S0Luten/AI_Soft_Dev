import asyncio

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout

from services.processes import diagnostics
from ui.dialog import show_dialog


async def setup(window) -> None:
    report, _ = await asyncio.gather(
        asyncio.to_thread(diagnostics, window.settings.output),
        window.discover(),
    )
    status = window.statusBar().currentMessage()
    dialog = QDialog(window)
    dialog.setWindowTitle("Первый запуск · Sad0Loje SoftDev")
    layout = QVBoxLayout(dialog)
    label = QLabel(
        f"{report}\n\n{status}<br><br>"
        "Откройте «Стартовую интеграцию» и подключите свои файлы. "
        "Для изображений нужны ComfyUI Portable и checkpoint. "
        "Для чата подключите Ollama и библиотеку моделей или GGUF."
    )
    label.setWordWrap(True)
    label.setOpenExternalLinks(True)
    layout.addWidget(label)
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Открыть настройки")
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Позже")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.resize(560, 260)
    if await show_dialog(dialog) == QDialog.DialogCode.Accepted:
        window.open_setup = True
        window.tabs.setCurrentWidget(window.preferences)
