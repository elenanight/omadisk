from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QGridLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from omadisk.drives import Drive, Partition
from omadisk.icons import Icons
from omadisk.mounts import DriveGuard, LabelGuard, MountGuard
from omadisk.settings import Settings
from omadisk.smart import SmartReader


class DetailsPane(QWidget):
    def __init__(
        self,
        on_action=None,
        on_benchmark=None,
        on_eject=None,
        on_rename=None,
        on_resize=None,
    ) -> None:
        super().__init__()
        self.on_action = on_action
        self.on_benchmark = on_benchmark
        self.on_eject = on_eject
        self.on_rename = on_rename
        self.on_resize = on_resize
        self.drive_guard = DriveGuard()
        self.guard = MountGuard()
        self.label_guard = LabelGuard()
        self.form = QFormLayout(self)
        self.title = QLabel("Select a drive or partition")
        self.settings = Settings.load()

        title_font = self.title.font()
        title_font.setPointSize(15)
        title_font.setBold(True)
        self.title.setFont(title_font)
        self.form.addRow(self.title)

    def show_drive(self, drive: Drive) -> None:
        self._clear()
        self.title.setText(drive.model or drive.name)
        self.form.addRow("Device", QLabel(f"/dev/{drive.name}"))
        self.form.addRow("Size", QLabel(drive.size))
        self.form.addRow("Kind", QLabel(drive.kind))
        self.form.addRow("Connection", QLabel(drive.transport or "—"))
        self.form.addRow("Serial", QLabel(drive.serial or "—"))
        self.form.addRow("Removable", QLabel("Yes" if drive.removable else "No"))
        self.form.addRow("Partitions", QLabel(str(len(drive.partitions))))

        health = SmartReader().read(drive.serial)
        if health is not None:
            verdict = (
                f"{Icons.HEALTH_WARN} Failing"
                if health.failing
                else f"{Icons.HEALTH_OK} Passing"
            )
            self.form.addRow("SMART", QLabel(verdict))
            if health.temperature_c is not None:
                temp_button = QPushButton()
                temp_button.setSizePolicy(
                    QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
                )
                temp_button.setFlat(True)
                temp_button.setToolTip("Click to toggle °C / °F")

                def render_temp() -> None:
                    if self.settings.use_fahrenheit:
                        value = health.temperature_c * 9 / 5 + 32
                        temp_button.setText(f"{Icons.TEMP} {value:.0f}°F")
                    else:
                        temp_button.setText(
                            f"{Icons.TEMP} {health.temperature_c:.0f}°C"
                        )

                def toggle_temp() -> None:
                    self.settings.use_fahrenheit = not self.settings.use_fahrenheit
                    self.settings.save()
                    render_temp()

                render_temp()
                temp_button.clicked.connect(toggle_temp)
                self.form.addRow("Temperature", temp_button)
            if health.power_on_hours is not None:
                self.form.addRow("Power-on hours", QLabel(f"{health.power_on_hours:,}"))
        else:
            self.form.addRow("SMART", QLabel("Not reported by this drive"))

        if drive.removable:
            refusal = self.drive_guard.eject_refusal(drive)
            button = QPushButton("Eject")
            button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            if refusal is not None:
                button.setEnabled(False)
                reason = QLabel(refusal)
                reason.setWordWrap(True)
                self.form.addRow("Action", button)
                self.form.addRow("", reason)
            else:
                button.clicked.connect(
                    lambda: self.on_eject(drive) if self.on_eject else None
                )
                self.form.addRow("Action", button)

    def show_partition(self, part: Partition) -> None:
        self._clear()
        self.title.setText(f"/dev/{part.name}")
        self.form.addRow("Size", QLabel(part.size))
        if part.fs_size and part.fs_size != part.size:
            self.form.addRow("Filesystem size", QLabel(part.fs_size))
        self.form.addRow("Filesystem", QLabel(part.fstype or "—"))
        self.form.addRow("Label", QLabel(part.label or "—"))
        uuid_label = QLabel(part.uuid or "—")
        uuid_label.setWordWrap(True)
        uuid_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.form.addRow("UUID", uuid_label)
        self.form.addRow("Mounted at", QLabel(part.mountpoint or "—"))
        if part.used_percent:
            percent = int(part.used_percent.rstrip("%"))
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(percent)
            bar.setTextVisible(True)
            bar.setFormat(f"{part.used_percent} used")
            bar.setProperty("textDark", percent >= 50)
            self.form.addRow("Usage", bar)
        if part.fstype == "crypto_LUKS":
            if part.children:
                action = "lock"
                refusal = self.guard.lock_refusal(part)
            else:
                action = "unlock"
                refusal = None
        elif part.mountpoint is not None:
            action = "unmount"
            refusal = self.guard.unmount_refusal(part)
        else:
            action = "mount"
            refusal = self.guard.mount_refusal(part)

        actions = ActionButtons(
            on_action=self.on_action,
            on_rename=self.on_rename,
            on_resize=self.on_resize,
            on_benchmark=self.on_benchmark,
        )
        actions.show_partition(part, action, refusal)
        self.form.addRow("Action", actions)

    def _clear(self) -> None:
        while self.form.rowCount() > 1:
            row = self.form.takeRow(1)
            for item in (row.labelItem, row.fieldItem):
                if item is not None and item.widget() is not None:
                    item.widget().deleteLater()

    def clear(self) -> None:
        self._clear()
        self.title.setText("Select a drive or partition")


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
        layout.addLayout(self.tools)

    def show_partition(self, part: Partition, action: str, refusal: str | None) -> None:
        self.primary.setText(action.capitalize())
        self.primary.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.primary.setEnabled(refusal is None)
        self.reason.setText(refusal or "")
        self.reason.setVisible(refusal is not None)
        try:
            self.primary.clicked.disconnect()
        except RuntimeError:
            pass
        if refusal is None:
            self.primary.clicked.connect(
                lambda: self.on_action(part, action) if self.on_action else None
            )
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
