import subprocess
from dataclasses import dataclass

from PySide6.QtCore import QThread, Signal

from omadisk.drives import Partition
from omadisk.udisks import UDisks


@dataclass
class ResizeResult:
    ok: bool
    message: str


class ResizeWorker(QThread):
    """Resizes a filesystem through udisks2, off the UI thread."""

    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(
        self, part: Partition, new_size_gib: float, parent=None, offline: bool = False
    ) -> None:
        super().__init__(parent)
        self.part = part
        self.new_size_gib = new_size_gib
        self.offline = offline

    def run(self) -> None:
        size_bytes = int(self.new_size_gib * 1024**3)
        if self.part.fstype == "ext4" and self.offline:
            repair = subprocess.run(
                [
                    "busctl",
                    "--timeout=86400",
                    "call",
                    "org.freedesktop.UDisks2",
                    UDisks.object_path(self.part.path or f"/dev/{self.part.name}"),
                    "org.freedesktop.UDisks2.Filesystem",
                    "Repair",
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
            if repair.returncode != 0:
                self.failed.emit(
                    "Filesystem check failed before resize: "
                    + repair.stderr.strip().removeprefix("Call failed: ")
                )
                return
        shrinking = size_bytes < self._partition_bytes()
        if not shrinking and not self._resize_partition(size_bytes):
            return
        result = subprocess.run(
            [
                "busctl",
                "--timeout=86400",
                "call",
                "org.freedesktop.UDisks2",
                UDisks.object_path(self.part.path or f"/dev/{self.part.name}"),
                "org.freedesktop.UDisks2.Filesystem",
                "Resize",
                "ta{sv}",
                str(size_bytes),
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
            detail = result.stderr.strip().removeprefix("Call failed: ")
            if "e2fsck" in detail:
                detail = (
                    "the filesystem needs a check first (e2fsck). "
                    "Unmount it and resize again — the check runs "
                    "automatically before an offline resize."
                )
            self.failed.emit("Resize failed: " + detail)
            return

        if shrinking and not self._resize_partition(size_bytes):
            return
        name = self.part.label or f"/dev/{self.part.name}"
        self.finished_ok.emit(f"{name} resized to {self.new_size_gib:.1f} GiB.")

    def _partition_bytes(self) -> int:
        units = {"K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4}
        size = self.part.size
        return int(float(size[:-1]) * units.get(size[-1], 1))

    def _resize_partition(self, size_bytes: int) -> bool:
        if self.part.parent_name is None or self.part.number is None:
            return True
        result = subprocess.run(
            [
                "busctl",
                "--timeout=86400",
                "call",
                "org.freedesktop.UDisks2",
                UDisks.object_path(self.part.path or f"/dev/{self.part.name}"),
                "org.freedesktop.UDisks2.Partition",
                "Resize",
                "ta{sv}",
                str(size_bytes),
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
            self.failed.emit(
                "Partition resize failed: "
                + result.stderr.strip().removeprefix("Call failed: ")
            )
            return False
        return True
