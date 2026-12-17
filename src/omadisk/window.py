import time
from importlib.metadata import version

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QDialog,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from omadisk.actions_overlay import ActionsOverlay
from omadisk.benchmark import BenchmarkWorker
from omadisk.crypto import CryptoManager
from omadisk.details import DetailsPane
from omadisk.drives import Drive, DriveReader, Partition
from omadisk.eject import EjectManager
from omadisk.icons import Icons
from omadisk.keybinds import KeybindsOverlay
from omadisk.labels import LabelManager
from omadisk.mounts import LabelGuard, MountGuard, MountManager, ResizeGuard
from omadisk.operations import OperationsStrip
from omadisk.resize import ResizeWorker
from omadisk.resize_dialog import ResizeDialog
from omadisk.viewport import Viewport
from omadisk.watcher import DriveWatcher


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"omadisk {version('omadisk')}")

        self.resize(1100, 640)
        self.setMinimumSize(820, 480)

        self.details_pinned: bool | None = None

        self.status = self.statusBar()
        self._status_hold_until = 0.0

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
            on_eject=self._on_eject,
            on_rename=self._on_rename,
            on_resize=self._on_resize,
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

        self.context_verb = "mount"

        self.operations = OperationsStrip()
        self.benchmark: BenchmarkWorker | None = None
        self.resize_worker: ResizeWorker | None = None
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

        self.actions_overlay = ActionsOverlay(self)
        self.keybinds = KeybindsOverlay(self)

        self.refresh()
        self.watcher = DriveWatcher(self)
        self.watcher.changed.connect(self.refresh)

        toolbar = self.addToolBar("Main")
        toolbar.setMovable(False)

        refresh_action = QAction("⟳", self)
        refresh_action.setToolTip("Refresh (F5)")
        refresh_action.setShortcut(QKeySequence.StandardKey.Refresh)
        refresh_action.triggered.connect(lambda checked=False: self.refresh())

        self.toggle_details = QAction("Details", self)
        self.toggle_details.setShortcut("Alt+D")
        self.toggle_details.setCheckable(True)
        self.toggle_details.setChecked(True)
        self.toggle_details.setToolTip("Toggle details pane (Alt+D)")
        self.toggle_details.toggled.connect(self._details_toggled)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        title_label = QLabel(f"omadisk {version('omadisk')}")
        title_font = title_label.font()
        title_font.setBold(True)
        title_label.setFont(title_font)
        toolbar.addWidget(title_label)

        left_spacer = QWidget()
        left_spacer.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        toolbar.addWidget(left_spacer)

        self.actions_button = QAction("Actions", self)
        self.actions_button.setShortcut("Alt+A")
        self.actions_button.setEnabled(False)
        self.actions_button.triggered.connect(self._show_actions)
        toolbar.addAction(self.actions_button)
        self.addAction(self.actions_button)

        wizard_button = QAction("Wizard", self)
        wizard_button.setEnabled(False)
        wizard_button.setToolTip("Coming soon: plot a whole drive setup")
        toolbar.addAction(wizard_button)

        toolbar.addWidget(spacer)
        toolbar.addAction(self.toggle_details)
        toolbar.addAction(refresh_action)
        self.addAction(refresh_action)
        self.addAction(self.toggle_details)

        toggle_ops = QAction("Toggle Operations", self)
        toggle_ops.setShortcut("Alt+O")
        toggle_ops.triggered.connect(
            lambda: self.operations.setVisible(not self.operations.isVisible())
        )
        self.addAction(toggle_ops)

        toggle_keybinds = QAction("Keybinds", self)
        toggle_keybinds.setShortcuts(["Alt+K", "?"])
        toggle_keybinds.triggered.connect(self._toggle_keybinds)
        self.addAction(toggle_keybinds)

    def refresh(self, message: str | None = None) -> None:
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
        self.tree.expandAll()
        self.tree.resizeColumnToContents(0)

        def count(parts: list[Partition]) -> int:
            return sum(1 + count(part.children) for part in parts)

        partitions = sum(count(drive.partitions) for drive in drives)
        if message is not None:
            self._status_hold_until = time.monotonic() + 8
            self.status.showMessage(message)
        elif time.monotonic() >= self._status_hold_until:
            self.status.showMessage(f"{len(drives)} drives · {partitions} partitions")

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
        self.toggle_details.blockSignals(True)
        self.toggle_details.setChecked(visible)
        self.toggle_details.blockSignals(False)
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

    def _details_toggled(self, checked: bool) -> None:
        self.details_pinned = checked
        self._set_details_visible(checked)
        self.status.showMessage(
            "Details pane shown." if checked else "Details pane hidden."
        )

    def _toggle_keybinds(self) -> None:
        if self.keybinds.isVisible():
            self.keybinds.setVisible(False)
        else:
            self.keybinds.show_over(self.rect())
            self.status.showMessage("Keybinds shown. Esc closes.")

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
        if self.keybinds.isVisible():
            self.keybinds.show_over(self.rect())

    def _on_select(self, current: QTreeWidgetItem | None, _previous) -> None:
        if current is None:
            return
        data = current.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(data, Drive):
            self.details.show_drive(data)
            self._update_context(None)
        elif isinstance(data, Partition):
            self.details.show_partition(data)
            self._update_context(data)

    def _update_context(self, part: Partition | None) -> None:
        self.selected_part = part
        self.actions_button.setEnabled(part is not None)
        if part is None:
            return
        guard = MountGuard()
        if part.fstype == "crypto_LUKS":
            verb = "lock" if part.children else "unlock"
            refusal = guard.lock_refusal(part) if part.children else None
        elif part.mountpoint is not None:
            verb = "unmount"
            refusal = guard.unmount_refusal(part)
        else:
            verb = "mount"
            refusal = guard.mount_refusal(part)
        self.context_verb = verb
        self.context_refusal = refusal

    def _context_primary(self) -> None:
        if self.selected_part is not None:
            self._on_mount_action(self.selected_part, self.context_verb)

    def _on_eject(self, drive: Drive) -> None:
        result = EjectManager().eject(drive)
        self.refresh(result.message)
        QTimer.singleShot(600, lambda: self.refresh(result.message))

    def _on_rename(self, part: Partition) -> None:
        new_label, accepted = QInputDialog.getText(
            self,
            f"Rename /dev/{part.name}",
            "New label:",
            QLineEdit.EchoMode.Normal,
            part.label or "",
        )
        if not accepted:
            return
        refusal = LabelGuard().rename_refusal(part, new_label)
        if refusal is not None:
            self.status.showMessage(refusal)
            return
        result = LabelManager().rename(part, new_label)
        self.operations.setVisible(True)
        self.operations.show_result(result.message)
        self.operations.bar.setValue(100 if result.ok else 0)
        self.operations.bar.setFormat("Done" if result.ok else "Failed")
        QTimer.singleShot(4000, self._idle_if_no_job)
        self.refresh(result.message)

    def _on_resize(self, part: Partition) -> None:
        dialog = ResizeDialog(part, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_size = dialog.new_size_gib
        refusal = ResizeGuard().resize_refusal(part, new_size)
        if refusal is not None:
            self.status.showMessage(refusal)
            return
        self.resize_worker = ResizeWorker(part, new_size, self)
        self.resize_worker.finished_ok.connect(self._resize_done)
        self.resize_worker.failed.connect(self._resize_done)
        self.operations.setVisible(True)
        self.operations.show_job(
            f"Resizing {part.label or part.name} to {new_size:.1f} GiB"
        )
        self.operations.bar.setRange(0, 0)
        self.operations.bar.setFormat("Working…")
        self.resize_worker.start()

    def _resize_done(self, message: str) -> None:
        self.operations.bar.setRange(0, 100)
        self.operations.bar.setValue(100)
        self.operations.bar.setFormat("Done")
        self.operations.show_result(message)
        QTimer.singleShot(4000, self._idle_if_no_job)
        if self.resize_worker is not None:
            self.resize_worker.wait()
            self.resize_worker.deleteLater()
            self.resize_worker = None
        self.refresh(message)

    def _on_mount_action(self, part: Partition, action: str) -> None:
        if action == "unlock":
            passphrase, accepted = QInputDialog.getText(
                self,
                f"Unlock /dev/{part.name}",
                "Passphrase:",
                QLineEdit.EchoMode.Password,
            )
            if not accepted:
                return
            if not passphrase:
                self.status.showMessage("No passphrase entered.")
                return
            result = CryptoManager().unlock(part, passphrase)
        elif action == "lock":
            result = CryptoManager().lock(part)
        else:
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
        QTimer.singleShot(4000, self._idle_if_no_job)

    def _idle_if_no_job(self) -> None:
        if self.benchmark is None:
            self.operations.show_idle()

    def _show_actions(self) -> None:
        part = self.selected_part
        if part is None:
            return
        entries = [
            (
                self.context_verb.capitalize(),
                lambda: self._on_mount_action(part, self.context_verb),
                self.context_refusal,
            ),
            ("Rename label", lambda: self._on_rename(part), None),
            ("Resize", lambda: self._on_resize(part), None),
            ("Benchmark", lambda: self._on_benchmark(part), None),
        ]
        name = part.label or f"/dev/{part.name}"
        self.actions_overlay.show_actions(self.rect(), f"Actions · {name}", entries)
