from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QSlider,
    QVBoxLayout,
)

from omadisk.drives import Partition
from omadisk.mounts import ResizeGuard


class ResizeDialog(QDialog):
    """Slider and boxes for choosing a new filesystem size."""

    def __init__(self, part: Partition, parent=None) -> None:
        super().__init__(parent)
        self.part = part
        self.guard = ResizeGuard()
        self.current_gib = self.guard._size_gib(part.fs_size or part.size)
        self.partition_gib = self.guard._size_gib(part.size)
        self.minimum_gib = self.guard.minimum_gib(part) if part.free else 1.0

        name = part.label or f"/dev/{part.name}"
        self.setWindowTitle(f"Resize {name}")
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                f"{name} (/dev/{part.name}), {part.fstype}, {self.current_gib:.1f} GiB"
            )
        )

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(int(self.minimum_gib * 10), int(self.partition_gib * 10))
        self.slider.setValue(int(self.current_gib * 10))
        layout.addWidget(self.slider)

        form = QFormLayout()
        self.size_box = QDoubleSpinBox()
        self.size_box.setMinimumWidth(160)
        self.setMinimumWidth(420)
        self.size_box.setRange(self.minimum_gib, self.partition_gib)
        self.size_box.setDecimals(1)
        self.size_box.setSuffix(" GiB")
        self.size_box.setValue(self.current_gib)
        form.addRow("New size", self.size_box)

        self.free_label = QLabel()
        form.addRow("Free after", self.free_label)
        self.change_label = QLabel()
        form.addRow("Change", self.change_label)
        layout.addLayout(form)

        self.floor_label = QLabel(
            f"Minimum {self.minimum_gib:.1f} GiB (used space + 15% safety buffer)"
        )
        layout.addWidget(self.floor_label)

        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Resize")
        ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        ok_button.setIcon(ok_button.icon().__class__())
        cancel_button.setIcon(cancel_button.icon().__class__())
        ok_button.setObjectName("dialogOk")
        cancel_button.setObjectName("dialogCancel")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.slider.valueChanged.connect(self._from_slider)
        self.size_box.valueChanged.connect(self._from_box)
        self._update_labels(self.current_gib)

    def _from_slider(self, value: int) -> None:
        self.size_box.blockSignals(True)
        self.size_box.setValue(value / 10)
        self.size_box.blockSignals(False)
        self._update_labels(value / 10)

    def _from_box(self, value: float) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(int(value * 10))
        self.slider.blockSignals(False)
        self._update_labels(value)

    def _update_labels(self, new_gib: float) -> None:
        free_after = new_gib - (
            self.current_gib - self.guard._size_gib(self.part.free or "0G")
        )
        change = new_gib - self.current_gib
        self.free_label.setText(f"{free_after:.1f} GiB")
        self.change_label.setText(f"{change:+.1f} GiB")
        name = self.part.label or f"/dev/{self.part.name}"
        if change < 0:
            self.summary.setText(
                f"{name} shrinks from {self.current_gib:.1f} to "
                f"{new_gib:.1f} GiB. {-change:.1f} GiB becomes "
                "unallocated inside the partition."
            )
        elif change > 0:
            self.summary.setText(
                f"{name} grows from {self.current_gib:.1f} to {new_gib:.1f} GiB."
            )
        else:
            self.summary.setText("No change.")

    @property
    def new_size_gib(self) -> float:
        return self.size_box.value()
