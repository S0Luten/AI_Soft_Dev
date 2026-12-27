from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from app.terminology import glossary


class DiscussionDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Обсуждение с локальной моделью")
        self.resize(650, 500)
        layout = QVBoxLayout(self)
        self.answer = QPlainTextEdit()
        self.answer.setReadOnly(True)
        self.answer.setAccessibleName("Обсуждение")
        layout.addWidget(self.answer, 1)
        self.question = QPlainTextEdit()
        self.question.setPlaceholderText("Ваш вопрос модели")
        self.question.setMaximumHeight(100)
        layout.addWidget(self.question)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.hide()
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        dictionary = QPushButton("Словарь")
        dictionary.setToolTip("Показать проверенные переводы слов из вопроса")
        dictionary.clicked.connect(self.show_glossary)
        actions.addWidget(dictionary)
        actions.addStretch()
        self.send = QPushButton("Спросить")
        self.send.setObjectName("primary")
        actions.addWidget(self.send)
        close = QPushButton("Закрыть")
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        layout.addLayout(actions)
        self.question.setFocus()

    def set_activity(self, running: bool) -> None:
        self.question.setEnabled(not running)
        self.send.setEnabled(not running)

    def set_status(self, message: str) -> None:
        self.status.setText(message)
        self.status.setVisible(bool(message))

    def show_answer(self, question: str, answer: str) -> None:
        separator = "\n" if self.answer.document().characterCount() > 1 else ""
        self.answer.appendPlainText(f"{separator}Вы\n{question}\n\nOllama\n{answer}")
        self.question.clear()

    def show_glossary(self) -> None:
        entries = glossary(self.question.toPlainText())
        if not entries:
            self.set_status("Совпадений в словаре нет. Можно спросить модель с контекстом.")
            return
        self.answer.appendPlainText(f"Словарь\n{entries}")
        self.set_status("")
