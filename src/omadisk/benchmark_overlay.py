from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from omadisk.drives import Partition
from omadisk.history import BenchmarkHistory


class BenchmarkOverlay(QWidget):
    """One door for benchmarks: pick a path, run it, see history.

    The top-bar Benchmark button opens this overlay instead of
    firing a run at whatever happens to be selected. The history
    history shows all devices by default; unchecking
    "All devices" narrows it to the chosen path.
    """

    run_requested = Signal(object)  # the chosen Partition

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("benchmarkOverlay")
        self.setVisible(False)
        self._history = BenchmarkHistory()
        self.on_close = None

        panel = QWidget(self)
        panel.setObjectName("benchmarkPanel")
        panel.setFixedWidth(680)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        title = QLabel("Benchmark")
        title.setObjectName("actionsTitle")
        title_font = title.font()
        title_font.setPointSize(15)
        title_font.setBold(True)
        title.setFont(title_font)
        layout.addWidget(title)

        subtitle = QLabel(
            "Read-only speed test. Nothing is written. "
            "Pick a path, run it, and the result lands in the history below."
        )
        subtitle.setObjectName("dialogBody")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        path_label = QLabel("Benchmark path")
        self.path_box = QComboBox()
        self.path_box.setAccessibleName("Benchmark path")
        self.path_box.setToolTip("Partition to benchmark")
        self.path_box.currentIndexChanged.connect(self._refresh_history)
        self.run_button = QPushButton("Run benchmark")
        self.run_button.setObjectName("dialogOk")
        self.run_button.setAccessibleName("Run benchmark")
        self.run_button.clicked.connect(self._run)
        path_row.addWidget(path_label)
        path_row.addWidget(self.path_box, 1)
        path_row.addWidget(self.run_button)
        layout.addLayout(path_row)

        self.no_paths = QLabel(
            "No partitions found to benchmark. "
            "Attach a drive or refresh, then try again."
        )
        self.no_paths.setObjectName("dialogBody")
        self.no_paths.setWordWrap(True)
        self.no_paths.setVisible(False)
        layout.addWidget(self.no_paths)

        history_row = QHBoxLayout()
        history_row.setSpacing(8)
        history_title = QLabel("Benchmark history")
        history_font = history_title.font()
        history_font.setBold(True)
        history_title.setFont(history_font)
        self.all_devices = QCheckBox("All devices")
        self.all_devices.setObjectName("allDevicesCheck")
        self.all_devices.setAccessibleName("Show history for all devices")
        self.all_devices.setToolTip("Show benchmark history for every device")
        self.all_devices.setCursor(Qt.CursorShape.PointingHandCursor)
        self.all_devices.setMinimumHeight(38)
        self.all_devices.setChecked(True)
        self.all_devices.toggled.connect(self._refresh_history)
        history_row.addWidget(history_title, 1)
        history_row.addWidget(self.all_devices)
        layout.addLayout(history_row)

        self.summary = QLabel()
        self.summary.setObjectName("dialogBody")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        self.table = QTableWidget()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(180)
        layout.addWidget(self.table, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close = QPushButton("Close")
        close.setObjectName("dialogCancel")
        close.setAccessibleName("Close benchmark overlay")
        close.clicked.connect(self._close)
        buttons.addWidget(close)
        layout.addLayout(buttons)

        self.panel = panel
        self.close_button = close

    # -- showing ---------------------------------------------------

    def show_over(
        self,
        area,
        partitions: list[Partition],
        selected: Partition | None = None,
        history: BenchmarkHistory | None = None,
        all_devices: bool = True,
    ) -> None:
        if history is not None:
            self._history = history
        self.all_devices.blockSignals(True)
        self.all_devices.setChecked(all_devices)
        self.all_devices.blockSignals(False)

        self.path_box.blockSignals(True)
        self.path_box.clear()
        chosen = -1
        for index, part in enumerate(partitions):
            self.path_box.addItem(self._path_words(part), part)
            if selected is not None and part.name == selected.name:
                chosen = index
        if chosen >= 0:
            self.path_box.setCurrentIndex(chosen)
        self.path_box.blockSignals(False)

        has_paths = bool(partitions)
        self.path_box.setEnabled(has_paths)
        self.run_button.setEnabled(has_paths)
        self.no_paths.setVisible(not has_paths)

        self._refresh_history()
        self.setGeometry(area)
        self._place_panel(area)
        self.setVisible(True)
        self.raise_()
        if has_paths:
            self.path_box.setFocus()
        else:
            self.close_button.setFocus()

    def reposition(self, area) -> None:
        self.setGeometry(area)
        self._place_panel(area)

    def _place_panel(self, area) -> None:
        self.panel.adjustSize()
        width = min(680, max(320, area.width() - 32))
        height = min(self.panel.sizeHint().height(), max(320, area.height() - 32))
        self.panel.resize(width, height)
        self.panel.move(
            (area.width() - width) // 2,
            (area.height() - height) // 2,
        )

    # -- pieces ----------------------------------------------------

    @staticmethod
    def _path_words(part: Partition) -> str:
        path = part.path or f"/dev/{part.name}"
        words = f"{part.label} · {path}" if part.label else path
        if part.size:
            words = f"{words} · {part.size}"
        if part.mountpoint:
            words = f"{words} · {part.mountpoint}"
        return words

    def chosen_partition(self) -> Partition | None:
        part = self.path_box.currentData()
        return part if isinstance(part, Partition) else None

    def _refresh_history(self) -> None:
        part = self.chosen_partition()
        device = None
        if not self.all_devices.isChecked() and part is not None:
            device = part.path or f"/dev/{part.name}"
        runs = self._history.runs(device)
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
                "No benchmark runs recorded yet. Run one above and it lands here."
            )
        headers = ["Name", "Device", "When", "Speed", "Sample"]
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

    def _run(self) -> None:
        part = self.chosen_partition()
        if part is None:
            return
        self._close()
        self.run_requested.emit(part)

    def _close(self) -> None:
        self.setVisible(False)
        if self.on_close is not None:
            self.on_close()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._close()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if not self.panel.geometry().contains(event.position().toPoint()):
            self._close()
