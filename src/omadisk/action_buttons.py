from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from omadisk.drives import Partition


class ActionButtons(QWidget):
    """Primary action plus tools grid for the selected partition."""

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
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.primary = QPushButton()
        self.reason = QLabel()
        self.reason.setWordWrap(True)
        layout.addWidget(self.primary)
        layout.addWidget(self.reason)
        self.tools = QGridLayout()
        self._primary_connected = False
        layout.addLayout(self.tools)

    def show_partition(self, part: Partition, action: str, refusal: str | None) -> None:
        self.primary.setText(action.capitalize())
        self.primary.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.primary.setEnabled(refusal is None)
        self.reason.setText(refusal or "")
        self.reason.setVisible(refusal is not None)
        if self._primary_connected:
            self.primary.clicked.disconnect()
            self._primary_connected = False
        if refusal is None:
            self.primary.clicked.connect(
                lambda: self.on_action(part, action) if self.on_action else None
            )
            self._primary_connected = True
        while self.tools.count():
            item = self.tools.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        rename_button = QPushButton("Rename label")
        rename_button.clicked.connect(
            lambda: self.on_rename(part) if self.on_rename else None
        )
        resize_button = QPushButton("Resize")
        resize_button.clicked.connect(
            lambda: self.on_resize(part) if self.on_resize else None
        )
        benchmark = QPushButton("Benchmark")
        benchmark.setToolTip("Read-only speed test. Nothing is written.")
        benchmark.clicked.connect(
            lambda: self.on_benchmark(part) if self.on_benchmark else None
        )
        self.tools.addWidget(rename_button, 0, 0)
        self.tools.addWidget(resize_button, 0, 1)
        self.tools.addWidget(benchmark, 1, 0)
