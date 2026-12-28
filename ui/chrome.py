"""Windows title strip. Keep the system resize frame and system move loop."""

import ctypes
import json
import sys
from ctypes import wintypes as wt

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QWidget

PALETTES = {
    "iris": ("edf2fa", "101622", "bcc9eb", "354361"),
    "sea": ("e7f6f3", "0d191b", "addbd2", "315754"),
    "blue": ("e8efff", "101724", "b3c9f9", "354b73"),
    "rose": ("fff0f5", "20141a", "efc3d6", "60374b"),
    "sage": ("edf6ef", "12201c", "bedacf", "36594a"),
    "lavender": ("f3efff", "191627", "d6c9fa", "493e69"),
}


def install(window):
    if sys.platform != "win32" or QApplication.platformName() != "windows":
        return
    window.studio_strip = sys.getwindowsversion().build < 22000
    if window.studio_strip:
        window.setMenuWidget(TitleStrip(window))


def refresh(window):
    if not hasattr(window, "studio_strip"):
        return
    raw = window.layout_settings.value("desktop_layout", "{}", type=str)
    try:
        accent = json.loads(raw).get("accent")
    except (ValueError, AttributeError):
        accent = None
    colors = PALETTES.get(str(accent), PALETTES["iris"])
    dark = window.settings.theme != "light"
    bg, line = colors[int(dark)], colors[2 + int(dark)]
    text = "e8edf9" if dark else "22304a"
    if window.studio_strip:
        window.menuWidget().recolor(bg, line, text)
    else:

        def color(value):
            return int.from_bytes(bytes.fromhex(value), "little")

        for key, value in ((20, int(dark)), (34, color(line)), (35, color(bg)), (36, color(text))):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wt.HWND(int(window.winId())), key, ctypes.byref(wt.DWORD(value)), 4
            )


class TitleStrip(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.setObjectName("studioStrip")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedHeight(36)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 0, 1)
        row.setSpacing(0)
        logo = QLabel()
        logo.setPixmap(owner.windowIcon().pixmap(18, 18))
        row.addWidget(logo)
        row.addSpacing(9)
        row.addWidget(QLabel("Sad0Loje SoftDev"))
        row.addSpacing(10)
        version = QLabel(owner.windowTitle().split()[-1])
        version.setObjectName("build")
        row.addWidget(version)
        row.addStretch()
        for code, label, action in (
            (0xE921, owner.t("Свернуть", "Minimize"), owner.showMinimized),
            (0xE922, owner.t("Развернуть", "Maximize"), self.toggle),
            (0xE8BB, owner.t("Закрыть", "Close"), owner.close),
        ):
            button = QPushButton(chr(code))
            button.setFixedSize(46, 35)
            button.setToolTip(label)
            button.setAccessibleName(label)
            button.clicked.connect(action)
            row.addWidget(button)
            if code == 0xE922:
                self.maximize = button
            if code == 0xE8BB:
                button.setObjectName("closeWindow")
        owner.installEventFilter(self)
        self.sync()

    def toggle(self):
        w = self.window()
        w.showNormal() if w.isMaximized() else w.showMaximized()

    def sync(self):
        w = self.window()
        full = w.isMaximized()
        self.maximize.setText(chr(0xE923 if full else 0xE922))
        label = w.t("Восстановить", "Restore") if full else w.t("Развернуть", "Maximize")
        self.maximize.setToolTip(label)
        self.maximize.setAccessibleName(label)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.WindowStateChange:
            self.sync()
        return False

    def recolor(self, bg, line, text):
        self.setStyleSheet(f"""
            #studioStrip {{background:#{bg};border-bottom:1px solid #{line};}}
            QLabel {{color:#{text};font-weight:600;background:transparent;}}
            QLabel#build {{color:#{text};font-size:11px;font-weight:400;}}
            QPushButton {{font: 10px "Segoe MDL2 Assets"; background:transparent;
                color:#{text};border:none;padding:0;border-radius:0;}}
            QPushButton:hover, QPushButton:focus {{background:#{line};}}
            QPushButton#closeWindow:hover {{background:#c42b43;color:white;}}
        """)


def handle(window, message):
    msg = wt.MSG.from_address(int(message))
    if msg.message == 0x83 and msg.wParam:  # WM_NCCALCSIZE
        rect = wt.RECT.from_address(msg.lParam)
        top = rect.top
        proc = ctypes.windll.user32.DefWindowProcW
        proc.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        proc.restype = wt.LPARAM
        proc(msg.hWnd, msg.message, msg.wParam, msg.lParam)
        if window.isMaximized():
            rect.top -= ctypes.windll.user32.GetSystemMetricsForDpi(
                4, round(96 * window.devicePixelRatioF())
            )
        else:
            rect.top = top
        return True, 0
    if msg.message == 0x84:  # WM_NCHITTEST, signed desktop coordinates
        pt = wt.POINT(ctypes.c_short(msg.lParam).value, ctypes.c_short(msg.lParam >> 16).value)
        ctypes.windll.user32.ScreenToClient(wt.HWND(msg.hWnd), ctypes.byref(pt))
        scale = window.devicePixelRatioF()
        x, y = pt.x / scale, pt.y / scale
        width = window.width()
        if 0 <= y < 5 and not window.isMaximized():
            return True, 13 if x < 8 else 14 if x >= width - 8 else 12
        if 0 <= y < 36 and 0 <= x < width:
            return True, 1 if x >= width - 138 else 2
    return None
