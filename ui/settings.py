from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QWidget,
)

from app.config import Settings


class SettingsPage(QScrollArea):
    def __init__(self, settings: Settings, config_path: Path):
        super().__init__()
        self.setWidgetResizable(True)
        content = QWidget()
        self.setWidget(content)
        self.form = QFormLayout(content)
        self.form.setContentsMargins(16, 16, 16, 16)
        self.fields = {}
        self.config_path = QLineEdit(str(config_path))
        self.config_path.setReadOnly(True)
        self.form.addRow("Конфигурация", self.config_path)
        for key, label in (
            ("comfy", "ComfyUI API"),
            ("ollama", "Ollama API"),
            ("text_model", "Модель Ollama"),
            ("vision_model", "Vision-модель Ollama"),
            ("roleplay_context", "Контекст чата · токены"),
            ("comfy_dir", "Каталог ComfyUI Portable"),
            ("comfy_models", "Каталог моделей Studio"),
            ("comfy_model_paths", "ComfyUI extra_model_paths.yaml"),
            ("comfy_lora_dir", "Дополнительная папка LoRA"),
            ("ollama_exe", "ollama.exe"),
            ("ollama_models", "Каталог Ollama models"),
            ("output", "Изображения"),
            ("database", "Файл SQLite"),
            ("logs", "Журналы"),
            ("cache", "Кэш"),
            ("theme", "Тема"),
            ("language", "Язык / Language"),
            ("releases", "GitHub Releases · owner/repo"),
            ("cpu", "Ollama на CPU"),
            ("comfy_cpu", "ComfyUI на CPU"),
            ("live_preview", "Мини-превью ComfyUI · после перезапуска движка"),
            ("ip_adapter", "IP-Adapter SDXL · после перезапуска движка"),
            (
                "offline",
                "Запретить обновления и загрузки · поиск разрешается отдельно в «Интернет-справке»",
            ),
            ("low_vram", "ComfyUI --lowvram"),
            ("auto_start", "Запуск движков при старте"),
        ):
            value = getattr(settings, key)
            if isinstance(value, bool):
                widget = QCheckBox()
                widget.setChecked(value)
            elif key in {"theme", "language", "text_model", "vision_model"}:
                widget = QComboBox()
                widget.setEditable(key in {"text_model", "vision_model"})
                options = {"theme": ["light", "dark"], "language": ["ru", "en"]}
                widget.addItems(options.get(key, [value]))
                widget.setCurrentText(value)
            else:
                widget = QLineEdit("" if value is None else str(value))
            self.fields[key] = widget
            if key == "comfy_lora_dir":
                row = QHBoxLayout()
                row.addWidget(widget)
                browse = QPushButton("Обзор…")
                browse.clicked.connect(self.browse_lora_dir)
                row.addWidget(browse)
                self.form.addRow(label, row)
            else:
                self.form.addRow(label, widget)
        self.save = QPushButton("Сохранить настройки")
        self.start = QPushButton("Запустить локальные движки")
        self.diagnostics = QPushButton("Диагностика")
        self.update = QPushButton("Проверить обновления")
        for button in (self.save, self.start, self.diagnostics, self.update):
            self.form.addRow(button)

    def browse_lora_dir(self) -> None:
        field = self.fields["comfy_lora_dir"]
        path = QFileDialog.getExistingDirectory(self, "Папка LoRA", field.text())
        if path:
            field.setText(path)

    def values(self) -> dict:
        values = {}
        for key, widget in self.fields.items():
            if isinstance(widget, QCheckBox):
                values[key] = widget.isChecked()
            elif isinstance(widget, QComboBox):
                values[key] = widget.currentText()
            else:
                text = widget.text().strip()
                values[key] = text if key == "releases" else text or None
        return values
