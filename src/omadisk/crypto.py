from dataclasses import dataclass

from PySide6.QtDBus import QDBusConnection, QDBusInterface

from omadisk.drives import Partition
from omadisk.udisks import UDisks


@dataclass
class CryptoResult:
    ok: bool
    message: str


class CryptoManager:
    """Unlocks and locks LUKS volumes through udisks2.

    The passphrase travels from the password dialog straight to
    udisks2 over D-Bus. It is never stored, logged, or placed on
    a command line.
    """

    def unlock(self, part: Partition, passphrase: str) -> CryptoResult:
        reply = self._interface(part).call(
            "Unlock", passphrase, {"auth.no_user_interaction": False}
        )
        if reply.errorName():
            return CryptoResult(False, self._translate(reply.errorMessage()))
        return CryptoResult(True, f"Unlocked /dev/{part.name}.")

    def lock(self, part: Partition) -> CryptoResult:
        reply = self._interface(part).call("Lock", {"auth.no_user_interaction": False})
        if reply.errorName():
            return CryptoResult(False, self._translate(reply.errorMessage()))
        return CryptoResult(True, f"Locked /dev/{part.name}.")

    def _interface(self, part: Partition) -> QDBusInterface:
        return QDBusInterface(
            "org.freedesktop.UDisks2",
            UDisks.object_path(part.path or f"/dev/{part.name}"),
            "org.freedesktop.UDisks2.Encrypted",
            QDBusConnection.systemBus(),
        )

    def _translate(self, message: str) -> str:
        text = message.lower()
        if "no key available" in text or "incorrect" in text:
            return "That passphrase did not unlock the volume."
        if "not authorized" in text or "authentication" in text:
            return "Unlocking needs your password for the system prompt."
        if "already" in text:
            return "The volume is already in that state."
        return f"udisks2 said: {message}"
