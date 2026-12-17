from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from omadisk.drives import Partition


class ActionButtons(QWidget):
    """The one renderer for partition actions, wherever they appear."""

    def __init__(
        self,
        on_action=None,
        on_rename=None,
        on_resize=None,
        on_benchmark=None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.on_action = on_action
        self.on_rename = on_rename
        self.on_resize = on_resize
        self.on_benchmark = on_benchmark
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(8)

    def show_partition(self, part: Partition, action: str, refusal: str | None) -> None:
        self.show_entries(
            [
                (
                    action.capitalize(),
                    lambda: self.on_action(part, action) if self.on_action else None,
                    refusal,
                ),
                (
                    "Rename label",
                    lambda: self.on_rename(part) if self.on_rename else None,
                    None,
                ),
                (
                    "Resize",
                    lambda: self.on_resize(part) if self.on_resize else None,
                    None,
                ),
                (
                    "Benchmark",
                    lambda: self.on_benchmark(part) if self.on_benchmark else None,
                    None,
                ),
            ]
        )

    def show_entries(self, entries: list, on_pick=None) -> None:
        while self.layout.count():
            item = self.layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for label, handler, refusal in entries:
            button = QPushButton(label)
            button.setObjectName("actionButton")
            button.setMinimumHeight(38)
            if label == "Benchmark":
                button.setToolTip("Read-only speed test. Nothing is written.")
            if refusal is not None:
                button.setEnabled(False)
                button.setToolTip(refusal)
            else:
                button.clicked.connect(
                    lambda checked=False, h=handler: self._pick(h, on_pick)
                )
            self.layout.addWidget(button)
            if refusal is not None:
                reason = QLabel(refusal)
                reason.setObjectName("actionReason")
                reason.setWordWrap(True)
                self.layout.addWidget(reason)

    def _pick(self, handler, on_pick) -> None:
        if on_pick is not None:
            on_pick()
        handler()
