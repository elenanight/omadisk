import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class JobTimer:
    """Elapsed time for one operation, paused time excluded."""

    def __init__(self) -> None:
        self._started: float | None = None
        self._banked = 0.0

    def start(self) -> None:
        self._started = time.monotonic()
        self._banked = 0.0

    def pause(self) -> None:
        if self._started is not None:
            self._banked += time.monotonic() - self._started
            self._started = None

    def resume(self) -> None:
        if self._started is None:
            self._started = time.monotonic()

    def stop(self) -> float:
        self.pause()
        return self._banked

    @property
    def running(self) -> bool:
        return self._started is not None

    @property
    def elapsed(self) -> float:
        live = time.monotonic() - self._started if self._started else 0.0
        return self._banked + live

    @staticmethod
    def format(seconds: float) -> str:
        total = max(0, int(seconds))
        hours, rest = divmod(total, 3600)
        minutes, secs = divmod(rest, 60)
        if hours:
            return f"{hours}:{minutes:02d}:{secs:02d}"
        return f"{minutes}:{secs:02d}"


class OperationsStrip(QWidget):
    """The full-width job strip: progress, timing, pause and cancel."""

    pause_clicked = Signal()
    cancel_clicked = Signal()
    start_clicked = Signal()
    queue_remove = Signal(int)
    queue_move = Signal(int, int)  # index, direction (-1 up, +1 down)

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

        self.start_button = QPushButton("Apply")
        self.start_button.setObjectName("applyButton")
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self.start_clicked.emit)
        self.pause_button = QPushButton("Pause")
        self.cancel_button = QPushButton("Cancel")
        self.pause_button.clicked.connect(self.pause_clicked.emit)
        self.cancel_button.clicked.connect(self.cancel_clicked.emit)

        self.queue_label = QLabel("")
        buttons = QHBoxLayout()
        buttons.addWidget(self.label, 1)
        buttons.addWidget(self.queue_label)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.pause_button)
        buttons.addWidget(self.cancel_button)

        layout.addLayout(buttons)
        self.queue_rows = QVBoxLayout()
        self.queue_rows.setSpacing(2)
        layout.addLayout(self.queue_rows)
        layout.addWidget(self.bar)
        self._title = ""
        self._progress_text = ""
        self._percent: int | None = None
        self._timer = JobTimer()
        self._ticker = QTimer(self)
        self._ticker.setInterval(1000)
        self._ticker.timeout.connect(self._tick)
        self.setMaximumHeight(96)
        self.setVisible(False)
        self._set_buttons_enabled(False)

    def _set_buttons_enabled(self, enabled: bool) -> None:
        self.pause_button.setEnabled(enabled)
        self.cancel_button.setEnabled(enabled)

    def set_queue(self, titles: list[str], running: bool = False) -> None:
        self.queue_label.setText(f"Queue — {len(titles)} waiting" if titles else "")
        while self.queue_rows.count():
            item = self.queue_rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for index, title in enumerate(titles):
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            label = QLabel(f"{index + 1}. {title}")
            row_layout.addWidget(label, 1)
            up = QPushButton("↑")
            down = QPushButton("↓")
            remove = QPushButton("✕")
            for button, tip in (
                (up, "Move up"),
                (down, "Move down"),
                (remove, "Remove from queue"),
            ):
                button.setToolTip(tip)
                button.setFixedWidth(28)
                button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            up.setEnabled(index > 0 and not running)
            down.setEnabled(index < len(titles) - 1 and not running)
            remove.setEnabled(not running)
            up.clicked.connect(lambda _=False, i=index: self.queue_move.emit(i, -1))
            down.clicked.connect(lambda _=False, i=index: self.queue_move.emit(i, 1))
            remove.clicked.connect(lambda _=False, i=index: self.queue_remove.emit(i))
            row_layout.addWidget(up)
            row_layout.addWidget(down)
            row_layout.addWidget(remove)
            self.queue_rows.addWidget(row)
            # Tab order after the row joins the window:
            # Apply -> row controls top to bottom -> Pause -> Cancel
            QWidget.setTabOrder(self.start_button, up)
            QWidget.setTabOrder(up, down)
            QWidget.setTabOrder(down, remove)
            QWidget.setTabOrder(remove, self.pause_button)
        self.setMaximumHeight(96 + 22 * len(titles))
        self.start_button.setEnabled(bool(titles) and not running)
        self.cancel_button.setEnabled(bool(titles) or running)
        if titles:
            self.setVisible(True)

    def show_idle(self) -> None:
        self._ticker.stop()
        self._title = ""
        self.label.setText("No operations running")
        self._set_text_dark(False)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setFormat("Idle")
        self._set_buttons_enabled(False)

    def show_job(self, title: str) -> None:
        self._title = title
        self._progress_text = "Working…"
        self._percent = None
        self._timer.start()
        self._ticker.start()
        self._tick()
        self._set_text_dark(False)
        self.bar.setValue(0)
        self.bar.setFormat("Starting…")
        self.pause_button.setText("Pause")
        self._set_buttons_enabled(True)
        self.setVisible(True)

    def set_progress(self, percent: int, text: str) -> None:
        self._percent = percent
        self._progress_text = text
        self.bar.setRange(0, 100)
        self.bar.setValue(percent)
        self._render_bar()
        self._set_text_dark(percent >= 50)

    def _render_bar(self) -> None:
        elapsed = JobTimer.format(self._timer.elapsed)
        if self._percent is None:
            self.bar.setFormat(f"{self._progress_text} · {elapsed}")
        else:
            self.bar.setFormat(f"{self._progress_text} · {self._percent}% · {elapsed}")

    def _set_text_dark(self, dark: bool) -> None:
        if self.bar.property("textDark") == dark:
            return
        self.bar.setProperty("textDark", dark)
        self.bar.style().unpolish(self.bar)
        self.bar.style().polish(self.bar)

    def _tick(self) -> None:
        if self._title:
            elapsed = JobTimer.format(self._timer.elapsed)
            self.label.setText(f"{self._title} · {elapsed} elapsed")
            self._render_bar()

    def set_paused(self, paused: bool) -> None:
        if paused:
            self._timer.pause()
        elif self._title:
            self._timer.resume()
        self._tick()
        self.pause_button.setText("Resume" if paused else "Pause")

    def finish_bar(self, text: str, value: int = 100) -> None:
        self.bar.setRange(0, 100)
        self.bar.setValue(value)
        self.bar.setFormat(text)
        self._set_text_dark(value >= 50)

    def show_result(self, message: str) -> None:
        self._ticker.stop()
        if self._title:
            took = JobTimer.format(self._timer.stop())
            message = f"{message} Took {took}."
            self._title = ""
        self.label.setText(message)
        if self.bar.maximum() > 0:
            self._set_text_dark(self.bar.value() * 2 >= self.bar.maximum())
        self._set_buttons_enabled(False)
