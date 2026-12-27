from uuid import uuid4

from PIL import Image, ImageOps
from PIL.ImageQt import ImageQt
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)


class Canvas(QWidget):
    def __init__(self, source, area):
        super().__init__()
        with Image.open(source) as image:
            photo = ImageOps.exif_transpose(image).convert("RGBA")
        self.original_size = photo.size
        photo.thumbnail(area)
        self.photo = QPixmap.fromImage(ImageQt(photo))
        self.setFixedSize(*photo.size)
        self.mask = QImage(self.size(), QImage.Format.Format_ARGB32)
        self.mask.fill(0)
        self.undo = []
        self.width_px = 32
        self.erase = False
        self.last = None

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.drawPixmap(0, 0, self.photo)
            painter.setOpacity(0.55)
            painter.drawImage(0, 0, self.mask)

    def mousePressEvent(self, event):
        self.undo = self.undo[-9:] + [self.mask.copy()]
        self.last = event.position()
        self.mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.last = None

    def mouseMoveEvent(self, event):
        if self.last is None:
            return
        with QPainter(self.mask) as painter:
            if self.erase or event.buttons() & Qt.MouseButton.RightButton:
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.setPen(
                QPen(
                    QColor("#fd367d"), self.width_px, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap
                )
            )
            painter.drawLine(self.last, event.position())
            painter.drawPoint(event.position())
        self.last = event.position()
        self.update()

    def revert(self):
        if self.undo:
            self.mask = self.undo.pop()
            self.update()

    def output(self):
        alpha = self.mask.convertToFormat(QImage.Format.Format_Alpha8)
        return Image.frombytes(
            "L",
            (alpha.width(), alpha.height()),
            bytes(alpha.constBits()),
            "raw",
            "L",
            alpha.bytesPerLine(),
            1,
        ).resize(self.original_size, Image.Resampling.NEAREST)


def draw_mask(window):
    if not window.source:
        raise ValueError("Выберите исходник.")
    size = window.screen().availableGeometry()
    dialog = QDialog(window)
    dialog.setWindowTitle("Маска • выделите область для изменения")
    canvas = Canvas(window.source, (min(1200, int(size.width() * 0.8)), int(size.height() * 0.68)))
    layout = QVBoxLayout(dialog)
    layout.addWidget(canvas, alignment=Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(QLabel("Розовый — область правки. Правая кнопка мыши стирает выделение."))
    row = QHBoxLayout()
    layout.addLayout(row)
    row.addWidget(QLabel("Кисть"))
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(1, 150)
    slider.setValue(canvas.width_px)
    slider.valueChanged.connect(lambda value: setattr(canvas, "width_px", value))
    row.addWidget(slider)
    eraser = QPushButton("Ластик")
    eraser.setCheckable(True)
    eraser.toggled.connect(lambda checked: setattr(canvas, "erase", checked))
    row.addWidget(eraser)
    undo = QPushButton("Отменить штрих")
    undo.clicked.connect(canvas.revert)
    row.addWidget(undo)
    save = QPushButton("Применить маску")
    save.clicked.connect(dialog.accept)
    row.addWidget(save)
    try:
        if dialog.exec():
            result = canvas.output()
            if not result.getbbox():
                raise ValueError("Маска пуста. Выделите область для изменения.")
            path = window.settings.database.parent / "masks" / f"{uuid4().hex}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            result.save(path)
            window.mask = path
            window.editor_mask.setText(str(path))
    finally:
        dialog.deleteLater()
