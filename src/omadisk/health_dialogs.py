from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from omadisk.history import BenchmarkHistory
from omadisk.icons import Icons
from omadisk.smart import SmartReport


class _HealthDialog(QDialog):
    """Shared shape: glyph, bold title, verdict line, table, Close."""

    def __init__(self, parent: QWidget | None, title: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.resize(720, 520)
        self.setMinimumSize(560, 380)

        glyph = QLabel(Icons.DIALOG)
        glyph.setObjectName("dialogGlyph")
        glyph.setAlignment(Qt.AlignmentFlag.AlignTop)
        glyph.setAccessibleName("omadisk")

        heading = QLabel(title)
        heading.setObjectName("dialogTitle")
        heading.setWordWrap(True)

        self.summary = QLabel()
        self.summary.setObjectName("dialogBody")
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        words = QVBoxLayout()
        words.setSpacing(6)
        words.addWidget(heading)
        words.addWidget(self.summary)

        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(glyph)
        top.addLayout(words, 1)

        self.table = QTableWidget()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)

        close = QPushButton("Close")
        close.setObjectName("dialogCancel")
        close.clicked.connect(self.accept)
        close.setDefault(True)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addWidget(self.table, 1)
        layout.addLayout(buttons)

    def _fill(self, headers: list[str], rows: list[list[str]]) -> None:
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column, text in enumerate(row):
                item = QTableWidgetItem(text)
                if column > 0:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row_index, column, item)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, len(headers)):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.table.resizeRowsToContents()


class SmartDetailDialog(_HealthDialog):
    """Every SMART attribute for one drive, verdict first."""

    def __init__(
        self,
        parent: QWidget | None,
        drive_words: str,
        report: SmartReport | None,
    ) -> None:
        super().__init__(parent, f"SMART detail — {drive_words}")
        if report is None:
            self.summary.setText(
                "SMART is not reported by this drive. "
                "Some USB bridges and virtual disks stay silent; "
                "that alone does not mean trouble."
            )
            self._fill(["Attribute"], [])
            return
        health = report.health
        facts = [report.verdict_words]
        if health.temperature_c is not None:
            facts.append(f"Temperature {health.temperature_c:.0f}°C.")
        if health.power_on_hours is not None:
            facts.append(f"Power-on {health.power_on_hours:,} hours.")
        if report.selftest_status:
            facts.append(f"Last self-test: {report.selftest_status}.")
        if report.bad_sectors:
            facts.append(f"Bad sectors: {report.bad_sectors:,}.")
        if not report.attributes:
            facts.append("The drive reports a summary but no attribute table.")
        self.summary.setText(" ".join(facts))
        rows = [
            [
                attr.plain_name,
                _number(attr.value),
                _number(attr.worst),
                _number(attr.threshold),
                attr.raw,
                attr.status.capitalize(),
            ]
            for attr in report.attributes
        ]
        self._fill(
            ["Attribute", "Value", "Worst", "Threshold", "Raw", "Status"],
            rows,
        )


class BenchmarkHistoryDialog(_HealthDialog):
    """Recorded benchmark runs, newest first, with a trend line."""

    def __init__(
        self,
        parent: QWidget | None,
        history: BenchmarkHistory | None = None,
        device: str | None = None,
    ) -> None:
        title = f"Benchmark history — {device}" if device else "Benchmark history"
        super().__init__(parent, title)
        history = history or BenchmarkHistory()
        runs = history.runs(device)
        if device:
            self.summary.setText(BenchmarkHistory.trend_words(runs))
        elif runs:
            devices = sorted({run.device for run in runs})
            self.summary.setText(
                f"{len(runs)} runs across {len(devices)} devices. "
                "Newest first. History keeps device, label, date, "
                "and speed — never serials or UUIDs."
            )
        else:
            self.summary.setText(
                "No benchmark runs recorded yet. "
                "Run Benchmark on a partition and it lands here."
            )
        rows = [
            [
                run.name or run.device,
                run.device,
                run.when_words,
                f"{run.mbps:.0f} MB/s",
                f"{run.mib:,} MiB {run.kind}",
            ]
            for run in runs
        ]
        self._fill(["Name", "Device", "When", "Speed", "Sample"], rows)


def _number(value: int | None) -> str:
    return "—" if value is None else str(value)
