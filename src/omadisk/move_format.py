import subprocess

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
)

from omadisk.drives import Partition
from omadisk.mounts import FormatGuard
from omadisk.udisks import UDisks


class MoveDialog(QDialog):
    """Ask how far to shift a partition, with typed confirmation."""

    def __init__(self, part: Partition, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Move /dev/{part.name}")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                f"Move {part.label or part.name} ({part.size}) on "
                f"/dev/{part.parent_name}. Every block is copied; "
                "this can take a long time and must not be interrupted."
            )
        )
        self.shift = QSpinBox()
        self.shift.setRange(-1048576, 1048576)
        self.shift.setSuffix(" MiB")
        self.shift.setToolTip("Negative moves toward the start of the disk.")
        layout.addWidget(QLabel("Shift by (negative = toward disk start):"))
        layout.addWidget(self.shift)
        self.confirm = QLineEdit()
        self.confirm.setPlaceholderText(f"Type /dev/{part.name} to confirm")
        layout.addWidget(self.confirm)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Move")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def shift_mib(self) -> int:
        return self.shift.value()

    @property
    def confirmed(self) -> str:
        return self.confirm.text()


class FormatDialog(QDialog):
    """Choose a filesystem and label, with typed confirmation."""

    def __init__(self, part: Partition, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Format /dev/{part.name}")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                f"Formatting {part.label or part.name} ({part.size}) "
                "erases everything on it. This cannot be undone."
            )
        )
        self.fstype = QComboBox()
        self.fstype.addItems(list(FormatGuard.FILESYSTEMS))
        layout.addWidget(QLabel("New filesystem:"))
        layout.addWidget(self.fstype)
        self.label = QLineEdit(part.label or "")
        self.label.setPlaceholderText("New label")
        layout.addWidget(QLabel("Label:"))
        layout.addWidget(self.label)
        self.confirm = QLineEdit()
        self.confirm.setPlaceholderText(f"Type /dev/{part.name} to confirm")
        layout.addWidget(self.confirm)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Format")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def chosen_fstype(self) -> str:
        return self.fstype.currentText()

    @property
    def chosen_label(self) -> str:
        return self.label.text().strip()

    @property
    def confirmed(self) -> str:
        return self.confirm.text()


class MoveWorker(QThread):
    """Moves partition data with sfdisk --move-data under pkexec."""

    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, part: Partition, shift_mib: int, parent=None) -> None:
        super().__init__(parent)
        self.part = part
        self.shift_mib = shift_mib

    def run(self) -> None:
        new_start = self.part.start_sectors + self.shift_mib * 2048
        result = subprocess.run(
            [
                "pkexec",
                "sfdisk",
                "--move-data",
                "--move-use-fsync",
                f"/dev/{self.part.parent_name}",
                "-N",
                str(self.part.number),
            ],
            input=f"{new_start},\n",
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip().splitlines()
            self.failed.emit(
                f"Move failed: {detail[-1] if detail else 'sfdisk refused.'}"
            )
            return
        self.finished_ok.emit(
            f"{self.part.label or self.part.name} moved {self.shift_mib:+} MiB."
        )


class FormatWorker(QThread):
    """Formats through udisks2 Block.Format."""

    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, part: Partition, fstype: str, label: str, parent=None) -> None:
        super().__init__(parent)
        self.part = part
        self.fstype = fstype
        self.label = label

    def run(self) -> None:
        options = ["auth.no_user_interaction", "b", "false"]
        count = 1
        if self.label:
            options = ["label", "s", self.label] + options
            count = 2
        result = subprocess.run(
            [
                "busctl",
                "call",
                "org.freedesktop.UDisks2",
                UDisks.object_path(self.part.path or f"/dev/{self.part.name}"),
                "org.freedesktop.UDisks2.Block",
                "Format",
                "sa{sv}",
                self.fstype,
                str(count),
                *options,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip().splitlines()
            self.failed.emit(
                f"Format failed: {detail[-1] if detail else 'udisks2 refused.'}"
            )
            return
        self.finished_ok.emit(
            f"/dev/{self.part.name} formatted as {self.fstype}"
            + (f" labeled {self.label}." if self.label else ".")
        )
