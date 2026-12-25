from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from omadisk.icons import Icons


class MessageDialog(QDialog):
    """A message in omadisk clothes, not the stock message box.

    One shape for questions, results, and progress: the disk
    glyph in accent, a bold title, wrapped plain words, and
    themed buttons with verbs on them (Install, Upgrade,
    Not now, Close) instead of Yes/No.
    """

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        text: str,
        confirm_text: str | None = None,
        cancel_text: str | None = None,
        progress: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(420)
        self.setMaximumWidth(560)

        glyph = QLabel(Icons.DIALOG)
        glyph.setObjectName("dialogGlyph")
        glyph.setAlignment(Qt.AlignmentFlag.AlignTop)
        glyph.setAccessibleName("omadisk")

        heading = QLabel(title)
        heading.setObjectName("dialogTitle")
        heading.setWordWrap(True)

        body = QLabel(text)
        body.setObjectName("dialogBody")
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        words = QVBoxLayout()
        words.setSpacing(6)
        words.addWidget(heading)
        words.addWidget(body)
        self.elapsed_label: QLabel | None = None
        self._elapsed_seconds = 0
        self._elapsed_timer: QTimer | None = None
        if progress:
            bar = QProgressBar()
            bar.setRange(0, 0)  # indeterminate: work, not a count
            bar.setTextVisible(False)
            bar.setAccessibleName(title)
            words.addWidget(bar)
            self.elapsed_label = QLabel("Elapsed 0:00")
            self.elapsed_label.setObjectName("dialogBody")
            self.elapsed_label.setAccessibleName("Elapsed time")
            words.addWidget(self.elapsed_label)
            self._elapsed_timer = QTimer(self)
            self._elapsed_timer.timeout.connect(self._tick_elapsed)
            self._elapsed_timer.start(1000)

        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(glyph)
        top.addLayout(words, 1)

        label = cancel_text or ("Not now" if confirm_text else "Close")
        self.cancel_button = QPushButton(label)
        self.cancel_button.setObjectName("dialogCancel")
        self.cancel_button.clicked.connect(self.reject)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)

        self.confirm_button: QPushButton | None = None
        if confirm_text is not None:
            self.confirm_button = QPushButton(confirm_text)
            self.confirm_button.setObjectName("dialogOk")
            self.confirm_button.setDefault(True)
            self.confirm_button.clicked.connect(self.accept)
            buttons.addWidget(self.confirm_button)
        else:
            self.cancel_button.setDefault(True)

        if progress:
            # No cancel: the work finishes or fails on its own,
            # and the result dialog says which.
            self.cancel_button.setVisible(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(16)
        layout.addLayout(top)
        layout.addLayout(buttons)

        focus = self.confirm_button or self.cancel_button
        focus.setFocus()

    def _tick_elapsed(self) -> None:
        self._elapsed_seconds += 1
        minutes, seconds = divmod(self._elapsed_seconds, 60)
        if self.elapsed_label is not None:
            self.elapsed_label.setText(f"Elapsed {minutes}:{seconds:02d}")

    @classmethod
    def confirm(
        cls,
        parent: QWidget | None,
        title: str,
        text: str,
        confirm_text: str,
        cancel_text: str = "Not now",
    ) -> bool:
        dialog = cls(parent, title, text, confirm_text, cancel_text)
        return dialog.exec() == QDialog.DialogCode.Accepted

    @classmethod
    def inform(cls, parent: QWidget | None, title: str, text: str) -> None:
        cls(parent, title, text).exec()

    @classmethod
    def progress(cls, parent: QWidget | None, title: str, text: str) -> MessageDialog:
        dialog = cls(parent, title, text, progress=True)
        dialog.show()
        return dialog


class CountdownDialog(QDialog):
    """A cool 3-2-1 before relaunch, with a way out.

    Counts down once a second; reaching zero accepts, Cancel
    rejects and nothing restarts.
    """

    def __init__(self, parent: QWidget | None, title: str, seconds: int = 3) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(420)
        self.remaining = seconds

        heading = QLabel(title)
        heading.setObjectName("dialogTitle")
        heading.setWordWrap(True)
        self.count_label = QLabel(str(seconds))
        self.count_label.setObjectName("countdownNumber")
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count_label.setAccessibleName(f"Restarting in {seconds}")

        self.cancel_button = QPushButton("Cancel restart")
        self.cancel_button.setObjectName("dialogCancel")
        self.cancel_button.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(heading)
        layout.addWidget(self.count_label)
        layout.addLayout(buttons)
        self.cancel_button.setFocus()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)

    def _tick(self) -> None:
        self.remaining -= 1
        if self.remaining <= 0:
            self._timer.stop()
            self.accept()
            return
        self.count_label.setText(str(self.remaining))
        self.count_label.setAccessibleName(f"Restarting in {self.remaining}")

    @classmethod
    def countdown(cls, parent: QWidget | None, title: str, seconds: int = 3) -> bool:
        dialog = cls(parent, title, seconds)
        return dialog.exec() == QDialog.DialogCode.Accepted
