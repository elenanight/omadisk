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

    def __init__(self, part: Partition, new_size_gib: float, parent=None) -> None:
        super().__init__(parent)
        self.part = part
        self.new_size_gib = new_size_gib

    def run(self) -> None:
        size_bytes = int(self.new_size_gib * 1024**3)
        result = subprocess.run(
            [
                "busctl",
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
            self.failed.emit(f"Resize failed: {result.stderr.strip()}")
            return

        name = self.part.label or f"/dev/{self.part.name}"
        self.finished_ok.emit(f"{name} resized to {self.new_size_gib:.1f} GiB.")
