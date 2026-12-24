import json
import subprocess
from dataclasses import dataclass

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from omadisk.dialog_buttons import DialogButtons
from omadisk.dialog_text import DialogText
from omadisk.drives import Partition
from omadisk.mounts import FormatGuard
from omadisk.theme import Theme
from omadisk.udisks import UDisks


@dataclass
class DiskSegment:
    name: str
    label: str | None
    start_sectors: int
    size_bytes: int


class DiskLayout:
    """Reads one disk's partition geometry in bytes and sectors."""

    def __init__(self, disk_name: str) -> None:
        result = subprocess.run(
            [
                "lsblk",
                "--json",
                "--bytes",
                "-o",
                "NAME,START,SIZE,TYPE,LABEL,PTTYPE",
                f"/dev/{disk_name}",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        disk = json.loads(result.stdout)["blockdevices"][0]
        self.size_bytes: int = disk["size"]
        self.table_type: str | None = disk.get("pttype")
        self.segments = [
            DiskSegment(
                name=child["name"],
                label=child.get("label"),
                start_sectors=child["start"],
                size_bytes=child["size"],
            )
            for child in disk.get("children", [])
            if child["type"] == "part" and child.get("start") is not None
        ]

    def free_segments(self) -> list[tuple[int, int]]:
        """(start_bytes, size_bytes) of unallocated gaps, 1 MiB aligned."""
        mib = 1024 * 1024
        gaps = []
        cursor = mib
        for segment in sorted(self.segments, key=lambda s: s.start_sectors):
            start = segment.start_sectors * 512
            if start > cursor:
                gaps.append((cursor, start - cursor))
            cursor = max(cursor, start + segment.size_bytes)
            cursor = (cursor + mib - 1) // mib * mib
        if self.size_bytes > cursor:
            gaps.append((cursor, self.size_bytes - cursor))
        return [(s, z) for s, z in gaps if z >= mib]

    def contains(self, part: Partition) -> bool:
        return any(s.name == part.name for s in self.segments)

    def bounds_mib(self, part: Partition) -> tuple[int, int]:
        """How far left/right the partition can shift, in MiB."""
        segment = next((s for s in self.segments if s.name == part.name), None)
        if segment is None:
            return (0, 0)
        start = segment.start_sectors * 512
        end = start + segment.size_bytes
        left_edge = 1024 * 1024
        right_edge = self.size_bytes
        for other in self.segments:
            if other.name == part.name:
                continue
            other_start = other.start_sectors * 512
            other_end = other_start + other.size_bytes
            if other_end <= start:
                left_edge = max(left_edge, other_end)
            if other_start >= end:
                right_edge = min(right_edge, other_start)
        mib = 1024 * 1024
        return -((start - left_edge) // mib), (right_edge - end) // mib


class PartitionMap(QWidget):
    """A GParted-style bar: drag the partition, ghost shows landing."""

    shift_dragged = Signal(int)

    def __init__(self, layout: DiskLayout, part: Partition, parent=None) -> None:
        super().__init__(parent)
        self.layout_data = layout
        self.part = part
        self.shift_mib = 0
        self._drag_start_x: int | None = None
        self._drag_start_shift = 0
        self.setMinimumHeight(72)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setToolTip("Drag the highlighted partition left or right.")

    def shift_for_drag(self, dx_pixels: int, width: int) -> int:
        low, high = self.layout_data.bounds_mib(self.part)
        mib = 1024 * 1024
        delta = int(dx_pixels / max(1, width) * self.layout_data.size_bytes / mib)
        return max(low, min(high, self._drag_start_shift + delta))

    def mousePressEvent(self, event) -> None:
        self._drag_start_x = int(event.position().x())
        self._drag_start_shift = self.shift_mib
        event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_start_x is None:
            return
        shift = self.shift_for_drag(
            int(event.position().x()) - self._drag_start_x, self.width()
        )
        self.set_shift(shift)
        self.shift_dragged.emit(shift)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_start_x = None
        event.accept()

    def set_shift(self, shift_mib: int) -> None:
        self.shift_mib = shift_mib
        self.update()

    def _x(self, byte_offset: int, width: int) -> int:
        return int(byte_offset / self.layout_data.size_bytes * width)

    def paintEvent(self, event) -> None:
        theme = Theme.load()
        painter = QPainter(self)
        width = self.width()
        bar_y, bar_h = 22, 28
        painter.setPen(QColor(theme.muted))
        painter.setBrush(QColor(theme.dark_background))
        painter.drawRoundedRect(0, bar_y, width - 1, bar_h, 6, 6)
        for segment in self.layout_data.segments:
            start = segment.start_sectors * 512
            x = self._x(start, width)
            w = max(3, self._x(start + segment.size_bytes, width) - x)
            selected = segment.name == self.part.name
            painter.setBrush(
                QColor(theme.selection if selected else theme.lighter_background)
            )
            painter.setPen(QColor(theme.accent if selected else theme.muted))
            painter.drawRoundedRect(x, bar_y, w, bar_h, 6, 6)
            painter.setPen(QColor(theme.foreground))
            painter.drawText(
                x + 6,
                bar_y,
                max(0, w - 12),
                bar_h,
                Qt.AlignmentFlag.AlignVCenter,
                segment.label or segment.name,
            )
        if self.shift_mib != 0:
            segment = next(
                (s for s in self.layout_data.segments if s.name == self.part.name),
                None,
            )
            if segment is None:
                painter.end()
                return
            ghost_start = segment.start_sectors * 512 + self.shift_mib * 1024 * 1024
            x = self._x(ghost_start, width)
            w = max(3, self._x(ghost_start + segment.size_bytes, width) - x)
            ghost = QColor(theme.accent)
            ghost.setAlpha(90)
            painter.setBrush(ghost)
            painter.setPen(QColor(theme.accent))
            painter.drawRoundedRect(x, bar_y, w, bar_h, 6, 6)
        painter.setPen(QColor(theme.muted))
        painter.drawText(0, 0, width, 16, Qt.AlignmentFlag.AlignLeft, "Disk start")
        painter.drawText(
            0,
            0,
            width,
            16,
            Qt.AlignmentFlag.AlignRight,
            "Disk end",
        )
        direction = (
            "no move"
            if self.shift_mib == 0
            else f"{'right' if self.shift_mib > 0 else 'left'} "
            f"{abs(self.shift_mib):,} MiB"
        )
        painter.setPen(QColor(theme.foreground))
        painter.drawText(
            0,
            bar_y + bar_h + 4,
            width,
            16,
            Qt.AlignmentFlag.AlignCenter,
            direction,
        )
        painter.end()


class MoveDialog(QDialog):
    """Ask how far to shift a partition, with typed confirmation."""

    def __init__(self, part: Partition, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Move /dev/{part.name}")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.addWidget(
            DialogText.wrapped(
                f"Move {part.label or part.name} ({part.size}) on "
                f"/dev/{part.parent_name}. Every block is copied; "
                "this can take a long time and must not be interrupted. "
                "Mounted partitions on this drive unmount first "
                "and mount back after."
            )
        )
        self.disk_layout = DiskLayout(part.parent_name)
        self.map = PartitionMap(self.disk_layout, part)
        layout.addWidget(self.map)
        low, high = self.disk_layout.bounds_mib(part)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(low, high)
        self.slider.setValue(0)
        layout.addWidget(self.slider)
        self.shift = QSpinBox()
        self.shift.setRange(low, high)
        self.shift.setSuffix(" MiB")
        self.shift.setToolTip("Negative moves toward the start of the disk.")
        layout.addWidget(QLabel("Shift by (negative = toward disk start):"))
        layout.addWidget(self.shift)
        self.slider.valueChanged.connect(self._shift_changed)
        self.map.shift_dragged.connect(self._shift_changed)
        self.shift.valueChanged.connect(self._shift_changed)
        if low == 0 and high == 0:
            layout.addWidget(
                DialogText.wrapped("No free space beside it — resize a neighbor first.")
            )
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        DialogButtons.theme(buttons, "Move")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _shift_changed(self, value: int) -> None:
        for widget in (self.slider, self.shift):
            if widget.value() != value:
                widget.blockSignals(True)
                widget.setValue(value)
                widget.blockSignals(False)
        self.map.set_shift(value)

    @property
    def shift_mib(self) -> int:
        return self.shift.value()


class FormatDialog(QDialog):
    """Choose a filesystem and label, with typed confirmation."""

    def __init__(self, part: Partition, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Format /dev/{part.name}")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.addWidget(
            DialogText.wrapped(
                f"Formatting {part.label or part.name} ({part.size}) "
                "erases everything on it. This cannot be undone."
            )
        )
        layout.addWidget(QLabel("New filesystem:"))
        glyphs = {
            "ext4": ("\uf17c", "Linux workhorse"),
            "btrfs": ("\U000f024b", "Snapshots, checksums"),
            "xfs": ("\U000f061a", "Big files, fast"),
            "exfat": ("\U000f0553", "USB, Windows + Linux"),
            "vfat": ("\uf0a0", "Boot partitions, old gear"),
            "ntfs": ("\uf17a", "Windows drives"),
        }
        self.fstype_group = QButtonGroup(self)
        self.fstype_group.setExclusive(True)
        grid = QGridLayout()
        for index, fstype in enumerate(FormatGuard.FILESYSTEMS):
            glyph, hint = glyphs[fstype]
            card = QPushButton(f"{glyph}\n{fstype}\n{hint}")
            card.setObjectName("formatCard")
            card.setCheckable(True)
            card.setMinimumHeight(84)
            card.setProperty("fstype", fstype)
            if fstype == "ext4":
                card.setChecked(True)
            self.fstype_group.addButton(card)
            grid.addWidget(card, index // 3, index % 3)
        layout.addLayout(grid)
        self.label = QLineEdit(part.label or "")
        self.label.setPlaceholderText("New label")
        layout.addWidget(QLabel("Label:"))
        layout.addWidget(self.label)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        DialogButtons.theme(buttons, "Format")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def chosen_fstype(self) -> str:
        return self.fstype_group.checkedButton().property("fstype")

    @property
    def chosen_label(self) -> str:
        return self.label.text().strip()


class MoveWorker(QThread):
    """Moves via the helper: unmount drive, move data, mount back."""

    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, part: Partition, shift_mib: int, parent=None) -> None:
        super().__init__(parent)
        self.part = part
        self.shift_mib = shift_mib

    def run(self) -> None:
        from omadisk.helper import run_privileged

        plan = {
            "steps": [
                {
                    "name": "Move partition",
                    "action": "move_partition",
                    "drive": self.part.parent_name,
                    "number": self.part.number,
                    "new_start": self.part.start_sectors + self.shift_mib * 2048,
                }
            ]
        }
        result = run_privileged(plan)
        message = "Move did not report."
        ok = False
        for line in result.stdout.splitlines():
            try:
                report = json.loads(line)
            except json.JSONDecodeError:
                continue
            ok, message = report["ok"], report["message"]
        if ok:
            self.finished_ok.emit(
                f"{self.part.label or self.part.name} moved {self.shift_mib:+} MiB. "
                + message
            )
        else:
            self.failed.emit(message)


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
        from omadisk.privileged import PrivilegedOps

        if PrivilegedOps.session_active():
            result = PrivilegedOps.format_partition(
                self.part.path or f"/dev/{self.part.name}", self.fstype, self.label
            )
            if result.returncode == 0:
                self.finished_ok.emit(
                    f"/dev/{self.part.name} formatted as {self.fstype}"
                    + (f" labeled {self.label}." if self.label else ".")
                )
            else:
                self.failed.emit("Format failed in helper session.")
            return
        options = ["auth.no_user_interaction", "b", "false"]
        count = 1
        if self.label:
            options = ["label", "s", self.label] + options
            count = 2
        result = subprocess.run(
            [
                "busctl",
                "--timeout=86400",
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


class CreatePartitionDialog(QDialog):
    """Size, filesystem cards, and label for a new partition."""

    def __init__(self, drive_name: str, free_bytes: int, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Create partition on /dev/{drive_name}")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        free_mib = free_bytes // (1024 * 1024)
        layout.addWidget(
            DialogText.wrapped(
                f"Largest free space on /dev/{drive_name}: {free_mib} MiB."
            )
        )
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(16, free_mib)
        self.slider.setValue(free_mib)
        layout.addWidget(self.slider)
        self.size_box = QSpinBox()
        self.size_box.setRange(16, free_mib)
        self.size_box.setSuffix(" MiB")
        self.size_box.setValue(free_mib)
        layout.addWidget(self.size_box)
        self.slider.valueChanged.connect(self.size_box.setValue)
        self.size_box.valueChanged.connect(self.slider.setValue)
        layout.addWidget(QLabel("Filesystem:"))
        glyphs = {
            "ext4": ("\uf17c", "Linux workhorse"),
            "btrfs": ("\U000f024b", "Snapshots, checksums"),
            "xfs": ("\U000f061a", "Big files, fast"),
            "exfat": ("\U000f0553", "USB, Windows + Linux"),
            "vfat": ("\uf0a0", "Boot partitions, old gear"),
            "ntfs": ("\uf17a", "Windows drives"),
        }
        self.fstype_group = QButtonGroup(self)
        self.fstype_group.setExclusive(True)
        grid = QGridLayout()
        for index, fstype in enumerate(FormatGuard.FILESYSTEMS):
            glyph, hint = glyphs[fstype]
            card = QPushButton(f"{glyph}\n{fstype}\n{hint}")
            card.setObjectName("formatCard")
            card.setCheckable(True)
            card.setMinimumHeight(84)
            card.setProperty("fstype", fstype)
            if fstype == "ext4":
                card.setChecked(True)
            self.fstype_group.addButton(card)
            grid.addWidget(card, index // 3, index % 3)
        layout.addLayout(grid)
        self.label = QLineEdit()
        self.label.setPlaceholderText("Label")
        layout.addWidget(self.label)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        DialogButtons.theme(buttons, "Create")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def size_mib(self) -> int:
        return self.size_box.value()

    @property
    def chosen_fstype(self) -> str:
        return self.fstype_group.checkedButton().property("fstype")

    @property
    def chosen_label(self) -> str:
        return self.label.text().strip()


class CreatePartitionWorker(QThread):
    """Creates and formats a partition in free space via udisks2."""

    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        drive_name: str,
        offset_bytes: int,
        size_bytes: int,
        table_type: str | None,
        fstype: str,
        label: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.drive_name = drive_name
        self.offset_bytes = offset_bytes
        self.size_bytes = size_bytes
        self.table_type = table_type
        self.fstype = fstype
        self.label = label

    def run(self) -> None:
        part_type = (
            "0fc63daf-8483-4772-8e79-3d69d8477de4"
            if self.table_type == "gpt"
            else "0x83"
        )
        format_options = ["auth.no_user_interaction", "b", "false"]
        format_count = 1
        if self.label:
            format_options = ["label", "s", self.label] + format_options
            format_count = 2
        result = subprocess.run(
            [
                "busctl",
                "--timeout=86400",
                "call",
                "org.freedesktop.UDisks2",
                UDisks.object_path(f"/dev/{self.drive_name}"),
                "org.freedesktop.UDisks2.PartitionTable",
                "CreatePartitionAndFormat",
                "ttssa{sv}sa{sv}",
                str(self.offset_bytes),
                str(self.size_bytes),
                part_type,
                self.label,
                "1",
                "auth.no_user_interaction",
                "b",
                "false",
                self.fstype,
                str(format_count),
                *format_options,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            self.failed.emit("Create failed: " + detail.removeprefix("Call failed: "))
            return
        message = (
            f"Created {self.size_bytes // (1024 * 1024)} MiB {self.fstype} "
            f"partition on /dev/{self.drive_name}"
            + (f" labeled {self.label}." if self.label else ".")
        )
        object_path = result.stdout.strip().strip('"').split()[-1]
        device = "/dev/" + object_path.rsplit("/", 1)[-1].replace("_2d", "-")
        mount = subprocess.run(
            ["udisksctl", "mount", "-b", device, "--no-user-interaction"],
            capture_output=True,
            text=True,
            check=False,
        )
        if mount.returncode == 0:
            message += f" Mounted {device}."
        self.finished_ok.emit(message)


class DeleteWorker(QThread):
    """Deletes a partition through udisks2 Partition.Delete."""

    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, part: Partition, parent=None) -> None:
        super().__init__(parent)
        self.part = part

    def run(self) -> None:
        from omadisk.privileged import PrivilegedOps

        if (
            PrivilegedOps.session_active()
            and self.part.parent_name
            and self.part.number
        ):
            result = PrivilegedOps.delete_partition(
                self.part.parent_name, self.part.number, self.part.uuid or ""
            )
            if result.returncode == 0:
                self.finished_ok.emit(f"/dev/{self.part.name} deleted.")
            else:
                self.failed.emit("Delete failed in helper session.")
            return
        result = subprocess.run(
            [
                "busctl",
                "--timeout=86400",
                "call",
                "org.freedesktop.UDisks2",
                UDisks.object_path(self.part.path or f"/dev/{self.part.name}"),
                "org.freedesktop.UDisks2.Partition",
                "Delete",
                "a{sv}",
                "1",
                "auth.no_user_interaction",
                "b",
                "false",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            self.failed.emit("Delete failed: " + detail.removeprefix("Call failed: "))
            return
        self.finished_ok.emit(
            f"Deleted {self.part.label or self.part.name} "
            f"(/dev/{self.part.name}, {self.part.size})."
        )
