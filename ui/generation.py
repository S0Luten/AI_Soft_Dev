from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.schema import Generation, Lora
from services.workflow import choices

RESOLUTIONS = ("832 × 1216", "1024 × 1024", "1216 × 832", "768 × 1344", "1344 × 768")


class GenerationForm(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        body = QWidget()
        self.setWidget(body)
        layout = QVBoxLayout(body)
        form = QFormLayout()
        layout.addLayout(form)
        self.fields = {}
        for key, label in (
            ("checkpoint", "Checkpoint"),
            ("description", "Описание · RU / EN"),
            ("positive", "Positive prompt"),
            ("negative", "Negative prompt"),
            ("sampler", "Sampler"),
            ("scheduler", "Scheduler"),
            ("vae", "VAE"),
            ("width", "Ширина"),
            ("height", "Высота"),
            ("steps", "Шаги"),
            ("cfg", "CFG"),
            ("seed", "Seed"),
            ("batch_size", "Размер пакета"),
            ("batch_count", "Пакетов"),
            ("denoise", "Denoise"),
        ):
            if key in {"checkpoint", "sampler", "scheduler", "vae"}:
                field = QComboBox()
                field.setSizeAdjustPolicy(
                    QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
                )
                field.setMinimumContentsLength(12)
            elif key in {"description", "positive", "negative"}:
                field = QPlainTextEdit()
                field.setMaximumHeight(76)
                field.setPlaceholderText(label)
            elif key == "seed":
                field = QLineEdit("-1")
            elif key in {"cfg", "denoise"}:
                field = QDoubleSpinBox()
                field.setRange(0.01 if key == "denoise" else 0, 1 if key == "denoise" else 30)
            else:
                field = QSpinBox()
                bounds = {
                    "width": (64, 4096),
                    "height": (64, 4096),
                    "steps": (1, 150),
                    "batch_size": (1, 8),
                    "batch_count": (1, 100),
                }
                field.setRange(*bounds[key])
                if key in {"width", "height"}:
                    field.setSingleStep(8)
            self.fields[key] = field
            form.addRow(QLabel(label), field)
        self.compose = QPushButton("Составить промпт")
        self.compose.setObjectName("primary")
        self.automatic = QCheckBox("Сразу добавить в очередь")
        self.tags = QCheckBox("Формат тегов")
        self.style = QLineEdit()
        self.style.setPlaceholderText("Стиль · по умолчанию аниме")
        self.adult_mode = QToolButton()
        self.adult_mode.setObjectName("adultMode")
        self.adult_mode.setText("◇")
        self.adult_mode.setAccessibleName("Режим составления промпта")
        self.adult_mode.setCheckable(True)
        style_row = QHBoxLayout()
        style_row.addWidget(self.style, 1)
        style_row.addWidget(self.adult_mode)
        layout.insertLayout(0, style_row)
        options = QHBoxLayout()
        options.addWidget(self.tags)
        options.addWidget(self.automatic)
        options.addStretch()
        layout.insertWidget(1, self.compose)
        layout.insertLayout(2, options)
        self.resolution = QComboBox()
        self.resolution.addItems(RESOLUTIONS)
        self.resolution.textActivated.connect(self.set_resolution)
        self.resolution.addItem("Своё разрешение")
        form.insertRow(
            form.getWidgetPosition(self.fields["width"])[0], "Пресет размера", self.resolution
        )
        for axis in ("width", "height"):
            self.fields[axis].valueChanged.connect(self.sync_resolution)
        self.edit_loras = QPushButton()
        form.insertRow(1, "LoRA", self.edit_loras)
        self.load(
            Generation(checkpoint="-", positive="-").model_dump()
            | {"checkpoint": "", "positive": ""}
        )

    def set_resolution(self, value: str) -> None:
        if value not in RESOLUTIONS:
            self.fields["width"].setFocus()
            return
        width, height = (int(part.strip()) for part in value.split("×"))
        self.fields["width"].setValue(width)
        self.fields["height"].setValue(height)

    def sync_resolution(self) -> None:
        label = f"{self.fields['width'].value()} × {self.fields['height'].value()}"
        self.resolution.setCurrentIndex(
            RESOLUTIONS.index(label) if label in RESOLUTIONS else len(RESOLUTIONS)
        )

    def set_loras(self, loras: list[Lora]) -> None:
        self.configured_loras = loras
        self.edit_loras.setText(f"Настроить LoRA · {sum(lora.enabled for lora in loras)}")

    def discover(self, nodes: dict) -> None:
        for key, node, arg in (
            ("checkpoint", "CheckpointLoaderSimple", "ckpt_name"),
            ("sampler", "KSampler", "sampler_name"),
            ("scheduler", "KSampler", "scheduler"),
            ("vae", "VAELoader", "vae_name"),
        ):
            field = self.fields[key]
            old = field.currentText()
            field.clear()
            field.addItems(([""] if key == "vae" else []) + choices(nodes, node, arg))
            preferred = old or {"sampler": "dpmpp_2m", "scheduler": "karras"}.get(key, "")
            if field.findText(preferred) >= 0:
                field.setCurrentText(preferred)

    def load(self, settings: dict) -> None:
        for key, field in self.fields.items():
            value = settings.get(key)
            if value is None:
                continue
            if isinstance(field, QComboBox):
                field.setCurrentText(value)
            elif isinstance(field, QPlainTextEdit):
                field.setPlainText(value)
            elif isinstance(field, QLineEdit):
                field.setText(str(value))
            else:
                field.setValue(value)
        self.set_loras([Lora.model_validate(value) for value in settings.get("loras", [])])
        self.sync_resolution()

    def settings(self) -> Generation:
        values = {}
        for key, field in self.fields.items():
            if isinstance(field, QComboBox):
                values[key] = field.currentText()
            elif isinstance(field, QPlainTextEdit):
                values[key] = field.toPlainText().strip()
            elif isinstance(field, QLineEdit):
                values[key] = field.text()
            else:
                values[key] = field.value()
        values["loras"] = self.configured_loras
        return Generation.model_validate(values)
