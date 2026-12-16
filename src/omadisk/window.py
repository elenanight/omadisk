from importlib.metadata import version

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QFormLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from omadisk.benchmark import BenchmarkWorker
from omadisk.drives import Drive, DriveReader, Partition
from omadisk.icons import Icons
from omadisk.mounts import MountGuard, MountManager
from omadisk.operations import OperationsStrip
from omadisk.settings import Settings
from omadisk.smart import SmartReader
from omadisk.viewport import Viewport
from omadisk.watcher import DriveWatcher


class DetailsPane(QWidget):
    def __init__(self, on_action=None, on_benchmark=None) -> None:
        super().__init__()
        self.on_action = on_action
        self.on_benchmark = on_benchmark
        self.guard = MountGuard()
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

    def show_partition(self, part: Partition) -> None:
        self._clear()
        self.title.setText(f"/dev/{part.name}")
        self.form.addRow("Size", QLabel(part.size))
        self.form.addRow("Filesystem", QLabel(part.fstype or "—"))
        self.form.addRow("Label", QLabel(part.label or "—"))
        self.form.addRow("UUID", QLabel(part.uuid or "—"))
        self.form.addRow("Mounted at", QLabel(part.mountpoint or "—"))
        if part.used_percent:
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(int(part.used_percent.rstrip("%")))
            bar.setTextVisible(True)
            bar.setFormat(f"{part.used_percent} used")
            self.form.addRow("Usage", bar)
        if part.mountpoint is not None:
            action = "unmount"
            refusal = self.guard.unmount_refusal(part)
        else:
            action = "mount"
            refusal = self.guard.mount_refusal(part)

        button = QPushButton(action.capitalize())
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if refusal is not None:
            button.setEnabled(False)
            reason = QLabel(refusal)
            reason.setWordWrap(True)
            self.form.addRow("Action", button)
            self.form.addRow("", reason)
        else:
            button.clicked.connect(
                lambda: self.on_action(part, action) if self.on_action else None
            )
            self.form.addRow("Action", button)

        benchmark = QPushButton("Benchmark")
        benchmark.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        benchmark.setToolTip("Read-only speed test. Nothing is written.")
        benchmark.clicked.connect(
            lambda: self.on_benchmark(part) if self.on_benchmark else None
        )
        self.form.addRow("", benchmark)

    def _clear(self) -> None:
        while self.form.rowCount() > 1:
            row = self.form.takeRow(1)
            for item in (row.labelItem, row.fieldItem):
                if item is not None and item.widget() is not None:
                    item.widget().deleteLater()

    def clear(self) -> None:
        self._clear()
        self.title.setText("Select a drive or partition")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"omadisk {version('omadisk')}")

        self.resize(1100, 640)
        self.setMinimumSize(820, 480)

        self.details_pinned: bool | None = None

        self.status = self.statusBar()

        self.tree = QTreeWidget()
        self.tree.setMinimumWidth(520)
        self.tree.setHeaderLabels(
            ["Device", "Size", "Free", "Filesystem", "Mounted at"]
        )
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, 5):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.currentItemChanged.connect(self._on_select)

        self.details = DetailsPane(
            on_action=self._on_mount_action,
            on_benchmark=self._on_benchmark,
        )
        self.details_scroll = QScrollArea()
        self.details_scroll.setWidget(self.details)
        self.details_scroll.setWidgetResizable(True)
        self.details_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.details_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.details_scroll.setMinimumWidth(280)
        self.details_scroll.setMaximumWidth(420)

        self.operations = OperationsStrip()
        self.benchmark: BenchmarkWorker | None = None
        self.operations.pause_clicked.connect(self._toggle_benchmark_pause)
        self.operations.cancel_clicked.connect(self._cancel_benchmark)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        left_layout.addWidget(self.tree, 1)
        left_layout.addWidget(self.operations, 0)

        self.splitter = QSplitter()
        self.splitter.addWidget(left)
        self.splitter.addWidget(self.details_scroll)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setCollapsible(0, False)
        self.splitter.setCollapsible(1, False)
        self.setCentralWidget(self.splitter)

        width = self.width()
        self.splitter.setSizes([width * 3 // 4, width // 4])

        self.refresh()
        self.watcher = DriveWatcher(self)
        self.watcher.changed.connect(self.refresh)

        toolbar = self.addToolBar("Main")
        toolbar.setMovable(False)

        refresh_action = QAction("Refresh", self)
        refresh_action.setShortcut(QKeySequence.StandardKey.Refresh)
        refresh_action.triggered.connect(self.refresh)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        title_label = QLabel(f"omadisk {version('omadisk')}")
        title_font = title_label.font()
        title_font.setBold(True)
        title_label.setFont(title_font)
        toolbar.addWidget(title_label)

        toolbar.addWidget(spacer)
        toolbar.addAction(refresh_action)
        self.addAction(refresh_action)

        toggle_details = QAction("Toggle Details", self)
        toggle_details.setShortcut("Alt+D")
        toggle_details.triggered.connect(self._toggle_details)
        self.addAction(toggle_details)

        toggle_ops = QAction("Toggle Operations", self)
        toggle_ops.setShortcut("Alt+O")
        toggle_ops.triggered.connect(
            lambda: self.operations.setVisible(not self.operations.isVisible())
        )
        self.addAction(toggle_ops)

    def refresh(self) -> None:
        selected = self._selected_name()
        self.details.clear()
        self.tree.clear()
        drives = DriveReader().read()
        for drive in drives:
            label = drive.model or drive.name
            top = QTreeWidgetItem(
                [
                    f"{Icons.for_drive(drive)}  {label}  (/dev/{drive.name})",
                    drive.size,
                    "",
                    "",
                    "",
                ]
            )
            top.setData(0, Qt.ItemDataRole.UserRole, drive)
            for part in drive.partitions:
                self._add_partition(top, part)
            self.tree.addTopLevelItem(top)
            top.setExpanded(True)
        self.tree.resizeColumnToContents(0)

        def count(parts: list[Partition]) -> int:
            return sum(1 + count(part.children) for part in parts)

        partitions = sum(count(drive.partitions) for drive in drives)
        self.status.showMessage(
            f"{len(drives)} drives · {partitions} partitions · Alt+D toggles details"
        )

        if selected:
            self._reselect(selected)

    def _add_partition(self, parent: QTreeWidgetItem, part: Partition) -> None:
        free = part.free or "—"
        if part.used_percent:
            free = f"{free}  ({part.used_percent} used)"
        name = f"{Icons.for_partition(part)}  /dev/{part.name}"
        if part.label:
            name = f"{Icons.for_partition(part)}  {part.label}  /dev/{part.name}"
        item = QTreeWidgetItem(
            [
                name,
                part.size,
                free,
                part.fstype or "—",
                part.mountpoint or "—",
            ]
        )
        item.setData(0, Qt.ItemDataRole.UserRole, part)
        parent.addChild(item)
        item.setExpanded(True)
        for child in part.children:
            self._add_partition(item, child)

    def _selected_name(self) -> str | None:
        current = self.tree.currentItem()
        if current is None:
            return None
        data = current.data(0, Qt.ItemDataRole.UserRole)
        return data.name if data is not None else None

    def _reselect(self, name: str) -> None:
        def walk(item: QTreeWidgetItem) -> bool:
            data = item.data(0, Qt.ItemDataRole.UserRole)
            if data is not None and data.name == name:
                self.tree.setCurrentItem(item)
                return True
            return any(walk(item.child(i)) for i in range(item.childCount()))

        for index in range(self.tree.topLevelItemCount()):
            if walk(self.tree.topLevelItem(index)):
                return

    def _set_details_visible(self, visible: bool) -> None:
        self.details_scroll.setVisible(visible)
        QTimer.singleShot(0, lambda: self._apply_split(visible))

    def _apply_split(self, visible: bool) -> None:
        if self.splitter.orientation() is Qt.Orientation.Vertical:
            height = self.splitter.height()
            self.splitter.setSizes([height * 2 // 3, height // 3])
            return
        width = self.splitter.width()
        if visible:
            tree_share, details_share = Viewport.from_width(self.width()).split
            total = tree_share + details_share
            self.splitter.setSizes(
                [width * tree_share // total, width * details_share // total]
            )
        else:
            self.splitter.setSizes([width, 0])

    def _toggle_details(self) -> None:
        self.details_pinned = not self.details_scroll.isVisible()
        self._set_details_visible(self.details_pinned)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        viewport = Viewport.from_width(event.size().width())
        orientation = (
            Qt.Orientation.Vertical if viewport.stacked else Qt.Orientation.Horizontal
        )
        if self.splitter.orientation() is not orientation:
            self.splitter.setOrientation(orientation)
            if viewport.stacked:
                self.details_scroll.setMinimumWidth(0)
                self.details_scroll.setMaximumWidth(16777215)
            else:
                self.details_scroll.setMinimumWidth(280)
                self.details_scroll.setMaximumWidth(420)
            QTimer.singleShot(0, lambda: self._apply_split(True))
        if self.details_pinned is None:
            self._set_details_visible(viewport.show_details)

        self.tree.setColumnHidden(2, viewport.stacked)
        self.tree.setColumnHidden(3, viewport.stacked)

    def _on_select(self, current: QTreeWidgetItem | None, _previous) -> None:
        if current is None:
            return
        data = current.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(data, Drive):
            self.details.show_drive(data)
        elif isinstance(data, Partition):
            self.details.show_partition(data)

    def _on_mount_action(self, part: Partition, action: str) -> None:
        result = MountManager().run(part, action)
        self.refresh()
        self.status.showMessage(result.message)

    def _on_benchmark(self, part: Partition) -> None:
        if self.benchmark is not None:
            self.status.showMessage("A benchmark is already running.")
            return
        self.benchmark = BenchmarkWorker(part.path or f"/dev/{part.name}", self)
        self.benchmark.progress.connect(self.operations.set_progress)
        self.benchmark.finished_ok.connect(self._benchmark_done)
        self.benchmark.failed.connect(self._benchmark_done)
        self.operations.show_job(f"Benchmarking /dev/{part.name} (read-only)")
        self.benchmark.start()

    def _toggle_benchmark_pause(self) -> None:
        if self.benchmark is None:
            return
        if self.benchmark.paused:
            self.benchmark.resume()
            self.operations.set_paused(False)
        else:
            self.benchmark.pause()
            self.operations.set_paused(True)

    def _cancel_benchmark(self) -> None:
        if self.benchmark is not None:
            self.benchmark.cancel()

    def _benchmark_done(self, message: str) -> None:
        self.operations.show_result(message)
        self.status.showMessage(message)
        if self.benchmark is not None:
            self.benchmark.wait()
            self.benchmark.deleteLater()
            self.benchmark = None
        if "cancelled" in message:
            QTimer.singleShot(4000, self._idle_if_no_job)

    def _idle_if_no_job(self) -> None:
        if self.benchmark is None:
            self.operations.show_idle()
