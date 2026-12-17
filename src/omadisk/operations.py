from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class OperationsStrip(QWidget):
    """The full-width job strip: progress, timing, pause and cancel."""

    pause_clicked = Signal()
    cancel_clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)

        self.label = QLabel("No operations running")
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(True)
        self.bar.setFormat("Idle")

        self.pause_button = QPushButton("Pause")
        self.cancel_button = QPushButton("Cancel")
        self.pause_button.clicked.connect(self.pause_clicked.emit)
        self.cancel_button.clicked.connect(self.cancel_clicked.emit)

        buttons = QHBoxLayout()
        buttons.addWidget(self.label, 1)
        buttons.addWidget(self.pause_button)
        buttons.addWidget(self.cancel_button)

        layout.addLayout(buttons)
        layout.addWidget(self.bar)
        self.setMaximumHeight(96)
        self.setVisible(False)
        self._set_buttons_enabled(False)

    def _set_buttons_enabled(self, enabled: bool) -> None:
        self.pause_button.setEnabled(enabled)
        self.cancel_button.setEnabled(enabled)

    def show_idle(self) -> None:
        self.label.setText("No operations running")
        self._set_text_dark(False)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setFormat("Idle")
        self._set_buttons_enabled(False)

    def show_job(self, title: str) -> None:
        self.label.setText(title)
        self._set_text_dark(False)
        self.bar.setValue(0)
        self.bar.setFormat("Starting…")
        self.pause_button.setText("Pause")
        self._set_buttons_enabled(True)
        self.setVisible(True)

    def set_progress(self, percent: int, text: str) -> None:
        self.bar.setValue(percent)
        self.bar.setFormat(text)
        self._set_text_dark(percent >= 50)

    def _set_text_dark(self, dark: bool) -> None:
        if self.bar.property("textDark") == dark:
            return
        self.bar.setProperty("textDark", dark)
        self.bar.style().unpolish(self.bar)
        self.bar.style().polish(self.bar)

    def set_paused(self, paused: bool) -> None:
        self.pause_button.setText("Resume" if paused else "Pause")

    def show_result(self, message: str) -> None:
        self.label.setText(message)
        self._set_buttons_enabled(False)
