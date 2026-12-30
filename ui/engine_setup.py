"""Standalone, retryable component setup. Does not load studio settings or models."""

import threading
import time
from datetime import datetime

from PySide6.QtCore import QLockFile, Qt, QTimer
from PySide6.QtWidgets import QDialog, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout

from services.engine_setup import install


def run_setup(root, engine):
    data = root / "studio-data"
    try:
        data.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        QMessageBox.warning(None, "Studio", str(error))
        return 1
    lock = QLockFile(str(data / "components.lock"))
    if not lock.tryLock(0):
        QMessageBox.warning(
            None, "Studio", "Установка компонентов уже запущена или папка недоступна для записи."
        )
        return 1
    log = data / "components.log"
    stop = threading.Event()
    state = {"progress": ("Подготовка", -1), "done": False, "error": ""}

    class Setup(QDialog):
        def reject(self):
            if timer.isActive():
                stop.set()
                button.setEnabled(False)
                button.setText("Останавливаю…")
            else:
                super().reject()

    window = Setup()
    window.setWindowTitle("Sad0Loje SoftDev · Установка компонентов")
    window.resize(590, 280)
    layout = QVBoxLayout(window)
    title = QLabel("ComfyUI для NVIDIA и Anima" if engine else "Anima · энкодер и VAE")
    title.setStyleSheet("font-size:18px;font-weight:600")
    layout.addWidget(title)
    info = QLabel()
    info.setWordWrap(True)
    info.setTextFormat(Qt.TextFormat.PlainText)
    info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    layout.addWidget(info)
    bar = QProgressBar()
    layout.addWidget(bar)
    hint = QLabel(
        "Studio установлена. После остановки можно продолжить через ярлык компонентов.\nЖурнал: "
        + str(log)
    )
    hint.setTextFormat(Qt.TextFormat.PlainText)
    hint.setWordWrap(True)
    layout.addWidget(hint)
    button = QPushButton("Остановить")
    button.setAutoDefault(False)
    layout.addWidget(button)
    timer = QTimer(window)
    timer.setInterval(300)

    def worker():
        last = 0
        phase = ""

        def report(text, percent):
            nonlocal last, phase
            state["progress"] = (text, percent)
            name = text.splitlines()[0]
            if phase != name or time.monotonic() - last > 30:
                phase = name
                last = time.monotonic()
                with log.open("a", encoding="utf8") as file:
                    print(datetime.now().isoformat(timespec="seconds"), text, percent, file=file)

        try:
            install(root, engine, stop, report)
            report("Готово. Запустите или перезапустите Studio.", 100)
        except Exception as error:
            state["error"] = str(error) or type(error).__name__
            try:
                report(state["error"], -1)
            except OSError:
                pass
        finally:
            state["done"] = True

    def tick():
        text, percent = state["progress"]
        info.setText(state["error"] or text)
        bar.setRange(0, 100 if percent >= 0 else 0)
        if percent >= 0:
            bar.setValue(percent)
        if state["done"]:
            timer.stop()
            button.setEnabled(True)
            bar.setVisible(not state["error"])
            button.setText("Повторить" if state["error"] else "Закрыть")

    def start():
        stop.clear()
        state.update(done=False, error="", progress=("Подготовка", -1))
        button.setText("Остановить")
        bar.show()
        timer.start()
        threading.Thread(target=worker, daemon=False).start()

    def click():
        if timer.isActive() or not state["error"]:
            window.reject()
        else:
            start()

    timer.timeout.connect(tick)
    button.clicked.connect(click)
    start()
    window.exec()
    lock.unlock()
    return int(bool(state["error"]))
