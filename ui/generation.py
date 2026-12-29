from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.prompt_defaults import NEGATIVE
from app.prompt_profiles import PONY_CHECKPOINT, generation_preset, prompt_profile
from app.schema import Generation, Lora
from services.workflow import checkpoints, choices

RESOLUTIONS = ("832 × 1216", "1024 × 1024", "1216 × 832", "768 × 1344", "1344 × 768", "512 × 512")


class GenerationForm(QTabWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("generationForm")
        basic, self.basic = self.add_page("Базовый")
        advanced, self.advanced = self.add_page("Расширенный")
        self.advanced_form = advanced_form = QFormLayout()
        advanced_form.setVerticalSpacing(8)
        advanced.addLayout(advanced_form)
        basic_options = QFormLayout()
        basic.addLayout(basic_options)
        paired_fields = (
            ("Ширина × высота", "width", "height"),
            ("Шаги / CFG", "steps", "cfg"),
            ("Кадров × пакетов", "batch_size", "batch_count"),
        )
        paired_keys = {key for _, first, second in paired_fields for key in (first, second)}
        self.fields = {}
        for key, label in (
            ("checkpoint", "Модель изображения"),
            ("description", "Описание"),
            ("positive", "Промпт"),
            ("negative", "Негативный промпт"),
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
            ("hires", "Второй проход ×"),
            ("region_grid", "Карта областей"),
            ("region_left", "Левая половина"),
            ("region_right", "Правая половина"),
        ):
            if key in {"checkpoint", "sampler", "scheduler", "vae"}:
                field = QComboBox()
                field.setSizeAdjustPolicy(
                    QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
                )
                field.setMinimumContentsLength(12)
            elif key in {"description", "positive", "negative"}:
                field = QPlainTextEdit()
                field.setMaximumHeight(90)
            elif key.startswith("region_"):
                field = QLineEdit()
                field.setMaxLength(12000 if key == "region_grid" else 800)
            elif key == "hires":
                field = QDoubleSpinBox()
                field.setRange(1, 2)
                field.setSingleStep(0.25)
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
            field.setAccessibleName(label)
            if key == "checkpoint":
                basic_options.addRow(label, field)
            elif key not in {"description", "positive", "seed"} | paired_keys:
                advanced_form.addRow(label, field)
        for label, first, second in paired_fields:
            row = QHBoxLayout()
            row.addWidget(self.fields[first], 1)
            row.addWidget(self.fields[second], 1)
            advanced_form.addRow(label, row)
        self.compose = QPushButton("Составить промпт")
        self.automatic = QCheckBox("Сразу добавить в очередь")
        self.tags = QCheckBox("Формат тегов")
        self.tags.setToolTip("Модели с собственным форматом тегов используют его автоматически.")
        self.fields["vae"].setToolTip("Пустое поле использует VAE из checkpoint.")
        self.style = QLineEdit()
        self.style.setPlaceholderText("Без заданного стиля")
        self.adult_mode = QToolButton()
        self.adult_mode.setObjectName("adultMode")
        self.adult_mode.setText("◇")
        self.adult_mode.setAccessibleName("Режим составления промпта")
        self.adult_mode.setCheckable(True)
        self.explicit_rating = QCheckBox("Откровенный рейтинг")
        self.explicit_rating.setToolTip(
            "Рейтинг для сцен с явно совершеннолетними вымышленными персонажами."
        )
        self.prompt_model = QComboBox()
        self.discuss = QPushButton("Обсудить")
        self.discuss.setToolTip("Задать вопрос локальной текстовой модели")
        actions = QHBoxLayout()
        actions.addWidget(self.compose)
        actions.addWidget(self.discuss)
        actions.addStretch()
        actions.addWidget(self.adult_mode)
        description = self.fields["description"]
        description.setPlaceholderText("Опишите сцену на русском или английском")
        positive = self.fields["positive"]
        positive.setPlaceholderText("Готовый промпт можно отредактировать здесь")
        positive.setMaximumHeight(120)
        for box in (description, positive):
            box.setMinimumHeight(78)
        basic.addWidget(description)
        basic.addLayout(actions)
        basic.addWidget(positive)
        basic.addStretch()
        self.resolution = QComboBox()
        self.resolution.addItems(RESOLUTIONS)
        self.resolution.textActivated.connect(self.set_resolution)
        self.resolution.addItem("Своё разрешение")
        basic_options.addRow("Размер", self.resolution)
        for axis in ("width", "height"):
            self.fields[axis].valueChanged.connect(self.sync_resolution)
        self.edit_loras = QPushButton()
        self.open_loras = QPushButton("Папка")
        self.open_loras.setToolTip("Открыть папку LoRA")
        lora_row = QHBoxLayout()
        lora_row.addWidget(self.edit_loras, 1)
        lora_row.addWidget(self.open_loras)
        seed_row = QHBoxLayout()
        seed_row.addWidget(self.fields["seed"], 1)
        self.seed_lock = QPushButton("Фиксировать seed")
        seed_row.addWidget(self.seed_lock)
        advanced_form.addRow("Seed", seed_row)
        self.model_preset = QPushButton("Параметры модели")
        self.model_preset.setToolTip(
            "Применить рекомендованные размер, sampler, scheduler, CFG и VAE."
        )
        self.model_preset.hide()
        advanced_form.insertRow(0, self.model_preset)
        advanced_form.insertRow(0, "LoRA", lora_row)
        advanced_form.insertRow(0, self.explicit_rating)
        advanced_form.insertRow(0, "Стиль", self.style)
        advanced_form.insertRow(0, "Модель промпта", self.prompt_model)
        advanced.addWidget(self.tags)
        advanced.addWidget(self.automatic)
        advanced.addStretch()
        checkpoint = self.fields["checkpoint"]
        checkpoint.currentTextChanged.connect(
            lambda name: self.model_preset.setVisible(bool(generation_preset(name)))
        )
        checkpoint.currentTextChanged.connect(
            lambda name: checkpoint.setToolTip(f"Профиль промпта · {prompt_profile(name).name}")
        )
        self.model_preset.clicked.connect(self.apply_model_preset)
        self.load(
            Generation(checkpoint="-", positive="-").model_dump()
            | {"checkpoint": "", "positive": "", "negative": ", ".join(NEGATIVE)}
        )

    def add_page(self, label: str) -> tuple[QVBoxLayout, QWidget]:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 10, 8, 0)
        layout.setSpacing(10)
        self.addTab(scroll, label)
        return layout, scroll

    def set_resolution(self, value: str) -> None:
        if value not in RESOLUTIONS:
            self.setCurrentWidget(self.advanced)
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

    def apply_model_preset(self) -> None:
        self.apply_render_values(generation_preset(self.fields["checkpoint"].currentText()))

    def apply_render_values(self, values: dict) -> list[str]:
        unavailable = []
        for key, value in values.items():
            field = self.fields[key]
            if isinstance(field, QComboBox):
                if field.findText(value) < 0:
                    unavailable.append(value)
                    value = {"sampler": "euler", "scheduler": "normal", "vae": ""}.get(key, "")
                    if field.findText(value) < 0:
                        field.setCurrentIndex(0)
                        continue
                field.setCurrentText(value)
            else:
                field.setValue(value)
        self.sync_resolution()
        return unavailable

    def discover(self, nodes: dict, checkpoint: str = "") -> None:
        for key, node, arg in (
            ("checkpoint", "CheckpointLoaderSimple", "ckpt_name"),
            ("sampler", "KSampler", "sampler_name"),
            ("scheduler", "KSampler", "scheduler"),
            ("vae", "VAELoader", "vae_name"),
        ):
            field = self.fields[key]
            old = field.currentText()
            field.clear()
            available = checkpoints(nodes) if key == "checkpoint" else choices(nodes, node, arg)
            field.addItems(([""] if key == "vae" else []) + available)
            preferred = (old if old and field.findText(old) >= 0 else "") or {
                "checkpoint": checkpoint if field.findText(checkpoint) >= 0 else PONY_CHECKPOINT,
                "sampler": "dpmpp_2m",
                "scheduler": "karras",
            }.get(key, "")
            if field.findText(preferred) >= 0:
                field.setCurrentText(preferred)

    def load(self, settings: dict) -> None:
        for key, field in self.fields.items():
            value = settings.get(key, "" if key.startswith("region_") else None)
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

    def values(self) -> dict:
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
        values["loras"] = [lora.model_dump() for lora in self.configured_loras]
        return values

    def settings(self) -> Generation:
        return Generation.model_validate(self.values())
