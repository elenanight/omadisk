import json
import time
from importlib.metadata import version

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QScrollArea,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from omadisk.actions_overlay import ActionsOverlay
from omadisk.benchmark_overlay import BenchmarkOverlay
from omadisk.crypto import CryptoManager
from omadisk.details import DetailsPane
from omadisk.dialog_buttons import DialogButtons
from omadisk.drives import Drive, DriveReader, Partition
from omadisk.eject import EjectManager
from omadisk.icons import Icons
from omadisk.keybinds import KeybindsOverlay
from omadisk.mounts import DriveGuard, MountGuard, MountManager
from omadisk.names import DriveNames
from omadisk.operations import OperationsStrip
from omadisk.runner import ActionRunner
from omadisk.topbar import TopBar
from omadisk.update_ui import UpdateBanner, UpdateController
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
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_right_click)
        self.tree.installEventFilter(self)
        self.tree.viewport().installEventFilter(self)

        self.details = DetailsPane()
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
        self._known_partitions: set[str] | None = None
        self.selected_drive: Drive | None = None

        self.operations = OperationsStrip()
        self.runner = ActionRunner(
            self.operations,
            self.refresh,
            self.status.showMessage,
            parent=self,
        )
        self.operations.start_clicked.connect(self.runner.start_queue)
        self.operations.queue_remove.connect(self.runner._queue_remove)
        self.operations.queue_move.connect(self.runner._queue_move)
        self.operations.pause_clicked.connect(self.runner.toggle_benchmark_pause)
        self.operations.cancel_clicked.connect(self.runner.cancel_benchmark)
        self.operations.cancel_clicked.connect(self.runner.cancel_queue)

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
        self.update_banner = UpdateBanner()
        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(self.update_banner)
        central_layout.addWidget(self.splitter, 1)
        self.setCentralWidget(central)

        width = self.width()
        self.splitter.setSizes([width * 3 // 4, width // 4])

        self.actions_overlay = ActionsOverlay(self)
        self.actions_overlay.on_close = self._overlay_closed
        self.benchmark_overlay = BenchmarkOverlay(self)
        self.benchmark_overlay.on_close = self._overlay_closed
        self.benchmark_overlay.run_requested.connect(self.runner.benchmark)
        self._refresh_pending = False
        self.keybinds = KeybindsOverlay(self)

        self.refresh()
        self.watcher = DriveWatcher(self)
        self.watcher.changed.connect(self._on_drives_changed)

        self.topbar = TopBar(self)
        self.addToolBar(self.topbar)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.topbar.refresh_requested.connect(self.refresh)
        self.topbar.actions_requested.connect(self._show_actions)
        self.topbar.benchmark_requested.connect(self._benchmark_selected)
        self.topbar.wizard_requested.connect(self.runner.wizard)
        self.topbar.details_toggled.connect(self._details_toggled)
        self.addAction(self.topbar.actions_button)
        self.addAction(self.topbar.benchmark_button)
        self.addAction(self.topbar.toggle_details)
        self.addAction(self.topbar.refresh_action)

        toggle_ops = QAction("Toggle Operations", self)
        toggle_ops.setShortcut("Alt+O")
        toggle_ops.triggered.connect(
            lambda: self.operations.setVisible(not self.operations.isVisible())
        )
        self.addAction(toggle_ops)

        self.updates = UpdateController(
            self, self.update_banner, self.status.showMessage
        )
        self.topbar.update_check_requested.connect(
            lambda: self.updates.check_for_updates()
        )
        self.topbar.polkit_install_requested.connect(self.updates.install_polkit)
        self.topbar.benchmark_history_requested.connect(self._benchmark_history)
        # Quiet startup work, after the window is on screen. The
        # offscreen platform is the test suite: no network, no
        # dialogs there.
        from PySide6.QtWidgets import QApplication

        if QApplication.platformName() != "offscreen":
            QTimer.singleShot(800, self.updates.startup)

        toggle_keybinds = QAction("Keybinds", self)
        toggle_keybinds.setShortcuts(["Alt+K", "?"])
        toggle_keybinds.triggered.connect(self._toggle_keybinds)
        self.addAction(toggle_keybinds)

    def _on_drives_changed(self) -> None:
        drives = DriveReader().read()
        current = {part.name for drive in drives for part in drive.partitions}
        if self._known_partitions is not None:
            for drive in drives:
                if not drive.removable:
                    continue
                for part in drive.partitions:
                    if (
                        part.name not in self._known_partitions
                        and part.fstype
                        and part.fstype != "crypto_LUKS"
                        and not part.mountpoint
                        and MountGuard().mount_refusal(part) is None
                    ):
                        result = MountManager().run(part, "mount")
                        if result.ok:
                            self.status.showMessage(result.message)
        self._known_partitions = current
        self.refresh()

    def _overlay_closed(self) -> None:
        if self._refresh_pending:
            self._refresh_pending = False
            self.refresh()

    def refresh(self, message: str | None = None) -> None:
        if self.actions_overlay.isVisible() or self.benchmark_overlay.isVisible():
            self._refresh_pending = True
            return
        selected = self._selected_name()
        scroll = self.tree.verticalScrollBar().value()
        self.details.clear()
        self.tree.clear()
        drives = DriveReader().read()
        if self._known_partitions is None:
            self._known_partitions = {
                part.name for drive in drives for part in drive.partitions
            }
        for drive in drives:
            label = DriveNames.short(drive)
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
        self.tree.verticalScrollBar().setValue(scroll)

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
        self.topbar.set_details_checked(visible)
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
        if self.benchmark_overlay.isVisible():
            self.benchmark_overlay.reposition(self.rect())

    def _on_select(self, current: QTreeWidgetItem | None, _previous) -> None:
        if current is None:
            return
        data = current.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(data, Drive):
            self.details.show_drive(data)
            self.selected_drive = data
            self._update_context(None)
            self.topbar.set_actions_enabled(True)
        elif isinstance(data, Partition):
            self.details.show_partition(data)
            self.selected_drive = None
            self._update_context(data)

    def eventFilter(self, watched, event) -> bool:
        if (
            watched in (self.tree, self.tree.viewport())
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Menu)
            and self.tree.currentItem() is not None
        ):
            self._show_actions()
            return True
        return super().eventFilter(watched, event)

    def _on_right_click(self, position) -> None:
        # Signal position is already in viewport coordinates;
        # mapping it again lands a row high (the selection hiccup).
        item = self.tree.itemAt(position)
        if item is None:
            return
        self.tree.setCurrentItem(item)
        self._show_actions()

    def _update_context(self, part: Partition | None) -> None:
        self.selected_part = part
        self.topbar.set_actions_enabled(part is not None)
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
        refusal = DriveGuard().eject_refusal(drive)
        if refusal is not None and "Unmount" in refusal:
            mounted = [
                part for part in drive.partitions if part.mountpoints or part.mountpoint
            ]
            names = ", ".join(part.label or f"/dev/{part.name}" for part in mounted)
            if not self.runner._confirm(
                "Unmount and eject",
                f"Unmount {names} and eject {drive.model or '/dev/' + drive.name}?",
                "Eject",
            ):
                return
            for part in mounted:
                result = MountManager().run(part, "unmount")
                if not result.ok:
                    self.status.showMessage(result.message)
                    return
            refusal = None
        if refusal is not None:
            self.status.showMessage(refusal)
            return
        result = EjectManager().eject(drive)
        self.refresh(result.message)
        QTimer.singleShot(600, lambda: self.refresh(result.message))

    def _on_detach(self, drive: Drive, delete_file: bool) -> None:
        mounted = [
            part for part in drive.partitions if part.mountpoints or part.mountpoint
        ]
        mountpoints = [
            point
            for part in mounted
            for point in (part.mountpoints or [part.mountpoint])
            if point
        ]
        if delete_file and not self.runner._confirm(
            "Detach and delete file",
            f"Unmount, detach /dev/{drive.name}, and delete its qcow2 file? "
            "The file is the whole disk.",
            "Detach and delete",
        ):
            return
        from omadisk.helper import run_privileged

        plan = {
            "steps": [
                {
                    "name": "Detach virtual disk",
                    "action": "detach_virtual",
                    "drive": drive.name,
                    "mountpoints": mountpoints,
                    "delete_file": delete_file,
                }
            ]
        }
        result = run_privileged(plan)
        message = "Detached."
        for line in result.stdout.splitlines():
            try:
                message = json.loads(line)["message"]
            except json.JSONDecodeError:
                message = line
        self.refresh(message)
        QTimer.singleShot(600, lambda: self.refresh(message))

    def _on_mount_action(self, part: Partition, action: str) -> None:
        if action == "unlock":
            dialog = QDialog(self)
            dialog.setWindowTitle(f"Unlock /dev/{part.name}")
            dialog.setMinimumWidth(360)
            layout = QVBoxLayout(dialog)
            layout.addWidget(QLabel("Passphrase:"))
            entry = QLineEdit()
            entry.setEchoMode(QLineEdit.EchoMode.Password)
            layout.addWidget(entry)
            buttons = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Cancel
                | QDialogButtonBox.StandardButton.Ok
            )
            DialogButtons.theme(buttons, "Unlock")
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            passphrase = entry.text()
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

    def _all_partitions(self) -> list[Partition]:
        partitions: list[Partition] = []

        def walk(part: Partition) -> None:
            partitions.append(part)
            for child in part.children:
                walk(child)

        for drive in DriveReader().read():
            for part in drive.partitions:
                walk(part)
        return partitions

    def _benchmark_selected(self) -> None:
        self.benchmark_overlay.show_over(
            self.rect(),
            self._all_partitions(),
            selected=getattr(self, "selected_part", None),
        )
        self.status.showMessage("Benchmark — pick a path. Esc closes.")

    def _benchmark_history(self) -> None:
        self.benchmark_overlay.show_over(
            self.rect(),
            self._all_partitions(),
            selected=getattr(self, "selected_part", None),
            all_devices=True,
        )
        self.status.showMessage("Benchmark history. Esc closes.")

    def _show_actions(self) -> None:
        # Re-read the selection fresh: mount state may have changed
        # since it was clicked, and the verb must tell the truth.
        current = self.tree.currentItem()
        if current is not None:
            data = current.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(data, Partition):
                for drive in DriveReader().read():
                    fresh = next(
                        (p for p in drive.partitions if p.name == data.name), None
                    )
                    if fresh is not None:
                        self.selected_part = fresh
                        self._update_context(fresh)
                        break
        part = self.selected_part
        if part is None:
            drive = self.selected_drive
            if drive is None:
                return
            entries = [
                (
                    "Create partition",
                    lambda: self.runner.create_partition(drive),
                    None,
                ),
            ]
            if drive.removable:
                entries.append(("Eject", lambda: self._on_eject(drive), None))
            if drive.name.startswith("nbd"):
                entries.append(("Detach", lambda: self._on_detach(drive, False), None))
                entries.append(
                    (
                        "Detach and delete file",
                        lambda: self._on_detach(drive, True),
                        None,
                    )
                )
            name = DriveNames.friendly(drive)
            self.actions_overlay.show_actions(
                self.rect(),
                f"Actions · {name}",
                entries,
                chips=["\U000f0553  USB"] if drive.removable else None,
            )
            return
        entries = [
            (
                self.context_verb.capitalize(),
                lambda: self._on_mount_action(part, self.context_verb),
                self.context_refusal,
            ),
            (
                "Rename label",
                lambda: self.runner.rename(part),
                "Act on the unlocked volume inside, not the container."
                if part.fstype == "crypto_LUKS"
                else None,
            ),
            (
                "Resize",
                lambda: self.runner.resize(part),
                "Resize the unlocked volume inside, not the container."
                if part.fstype == "crypto_LUKS"
                else None,
            ),
            (
                "Move",
                lambda: self.runner.move(part),
                "Move the container instead — this volume lives inside "
                "another partition."
                if part.parent_name is None
                or not part.name.startswith(part.parent_name)
                else None,
            ),
            (
                "Format",
                lambda: self.runner.format(part),
                "Lock it before formatting the encrypted container."
                if part.fstype == "crypto_LUKS" and part.children
                else None,
            ),
            ("Delete", lambda: self.runner.delete(part), None),
        ]
        if MountGuard().fstab_mountpoint(part) is not None or part.mountpoint:
            entries.insert(
                3,
                (
                    "Change mount point",
                    lambda: self.runner.change_mountpoint(part),
                    None,
                ),
            )
        if MountGuard().fstab_mountpoint(part) is not None:
            entries.append(
                (
                    "Release from fstab",
                    lambda: self.runner.release_fstab(part),
                    None,
                )
            )
        name = part.label or f"/dev/{part.name}"
        chips = []
        if MountGuard().fstab_mountpoint(part) is not None:
            chips.append("\uf0ce  FSTAB")
        drives = DriveReader().read()
        owner = next(
            (
                drive
                for drive in drives
                if any(p.name == part.name for p in drive.partitions)
                or drive.name == part.parent_name
                or any(p.name == part.parent_name for p in drive.partitions)
            ),
            None,
        )
        parent = None
        if owner is not None:
            parent = next(
                (p for p in owner.partitions if p.name == part.parent_name),
                None,
            )
        if part.fstype == "crypto_LUKS" or (
            parent is not None and parent.fstype == "crypto_LUKS"
        ):
            chips.append("\U000f033e  ENCRYPTED")
        if owner is not None and owner.removable:
            chips.append("\U000f0553  USB")
        self.actions_overlay.show_actions(
            self.rect(), f"Actions · {name}", entries, chips=chips or None
        )
