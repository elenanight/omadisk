from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from omadisk.drives import Drive, Partition
from omadisk.health_dialogs import BenchmarkHistoryDialog, SmartDetailDialog
from omadisk.history import BenchmarkHistory
from omadisk.icons import Icons
from omadisk.names import DriveNames
from omadisk.settings import Settings
from omadisk.smart import SmartReader


class DetailsPane(QWidget):
    def __init__(self) -> None:
        super().__init__()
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
        self.title.setText(DriveNames.short(drive))
        self.form.addRow("Device", QLabel(f"/dev/{drive.name}"))
        self.form.addRow("Model", QLabel(drive.model or "—"))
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
            detail_button = QPushButton("SMART detail…")
            detail_button.setToolTip("Every SMART attribute, verdict first")
            detail_button.clicked.connect(
                lambda: SmartDetailDialog(
                    self,
                    DriveNames.short(drive),
                    SmartReader().read_detail(drive.serial),
                ).exec()
            )
            self.form.addRow("", detail_button)
        else:
            self.form.addRow("SMART", QLabel("Not reported by this drive"))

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
        mount_label = QLabel(part.mountpoint or "—")
        mount_label.setWordWrap(True)
        mount_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        mount_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        mount_label.setMinimumWidth(0)
        self.form.addRow("Mounted at", mount_label)
        if part.used_percent:
            percent = int(part.used_percent.rstrip("%"))
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(percent)
            bar.setTextVisible(True)
            bar.setFormat(f"{part.used_percent} used")
            bar.setProperty("textDark", percent >= 50)
            self.form.addRow("Usage", bar)
        device = part.path or f"/dev/{part.name}"
        runs = BenchmarkHistory().runs(device)
        if runs:
            latest = runs[0]
            self.form.addRow(
                "Benchmark",
                QLabel(f"{latest.mbps:.0f} MB/s · {latest.when_words}"),
            )
            history_button = QPushButton("Benchmark history…")
            history_button.setToolTip("Recorded runs and trend for this partition")
            history_button.clicked.connect(
                lambda: BenchmarkHistoryDialog(self, device=device).exec()
            )
            self.form.addRow("", history_button)

    def _clear(self) -> None:
        while self.form.rowCount() > 1:
            row = self.form.takeRow(1)
            for item in (row.labelItem, row.fieldItem):
                if item is not None and item.widget() is not None:
                    item.widget().deleteLater()

    def clear(self) -> None:
        self._clear()
        self.title.setText("Select a drive or partition")
