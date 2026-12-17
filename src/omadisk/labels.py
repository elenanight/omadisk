from dataclasses import dataclass

from PySide6.QtDBus import QDBusConnection, QDBusInterface

from omadisk.drives import Partition
from omadisk.udisks import UDisks


@dataclass
class LabelResult:
    ok: bool
    message: str


class LabelManager:
    """Renames filesystem labels through udisks2."""

    def rename(self, part: Partition, new_label: str) -> LabelResult:
        interface = QDBusInterface(
            "org.freedesktop.UDisks2",
            UDisks.object_path(part.path or f"/dev/{part.name}"),
            "org.freedesktop.UDisks2.Filesystem",
            QDBusConnection.systemBus(),
        )
        reply = interface.call(
            "SetLabel", new_label, {"auth.no_user_interaction": False}
        )
        if reply.errorName():
            return LabelResult(False, f"udisks2 said: {reply.errorMessage()}")
        return LabelResult(True, f"/dev/{part.name} is now labeled {new_label}.")
