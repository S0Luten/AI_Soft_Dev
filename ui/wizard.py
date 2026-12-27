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
    dialog.setWindowTitle("Первый запуск · Local AI Studio")
    layout = QVBoxLayout(dialog)
    label = QLabel(
        f"{report}\n\n{status}<br><br>"
        "На вкладке «Стартовая интеграция» выберите распакованные папки "
        '<a href="https://docs.comfy.org/installation/comfyui_portable_windows">ComfyUI Portable</a>'
        ' и <a href="https://github.com/ollama/ollama/releases/latest">Ollama</a>. '
        "Добавьте checkpoint и модель Ollama. Запустите движки. "
        "Для проверки откройте «Генерация», введите промпт и нажмите «Сгенерировать»."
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
