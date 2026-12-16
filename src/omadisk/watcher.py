from PySide6.QtCore import QObject, QTimer, Signal, Slot
from PySide6.QtDBus import QDBusConnection


class DriveWatcher(QObject):
    """Listens to udisks2 and announces when the drive picture changes."""

    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self.changed.emit)

        bus = QDBusConnection.systemBus()
        for signal_name in ("InterfacesAdded", "InterfacesRemoved"):
            bus.connect(
                "org.freedesktop.UDisks2",
                "/org/freedesktop/UDisks2",
                "org.freedesktop.DBus.ObjectManager",
                signal_name,
                self,
                "1_schedule()",
            )

    @Slot()
    def _schedule(self, *args) -> None:
        self._timer.start()
