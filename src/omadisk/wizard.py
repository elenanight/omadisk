import getpass
import subprocess
from pathlib import Path
from typing import ClassVar

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)

from omadisk.chains import Chain, ChainStep
from omadisk.dialog_buttons import DialogButtons
from omadisk.drives import DriveReader
from omadisk.move_format import CreatePartitionWorker, DiskLayout
from omadisk.names import DriveNames


class WizardRecipes:
    """Named setups a person would say, plotted as chains."""

    RECIPES: ClassVar[dict[str, tuple[str, str, str]]] = {
        "Games drive": ("Games", "/mnt/games", "ext4"),
        "Dev drive": ("Dev", "/mnt/dev", "ext4"),
        "Projects drive": ("Projects", "/mnt/projects", "ext4"),
        "Test disk (virtual)": ("Test", "", "ext4"),
        "Keeper vault — coming soon": ("Keeper", "", "ext4"),
    }


class WizardDialog(QDialog):
    """Pick a recipe; see every step plotted before anything runs."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Wizard")
        self.setMinimumWidth(560)
        self.chain: Chain | None = None
        self.drives = DriveReader().read()

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("I want a…"))
        self.recipe = QComboBox()
        self.recipe.addItems(list(WizardRecipes.RECIPES))
        layout.addWidget(self.recipe)

        form = QFormLayout()
        self.drive = QComboBox()
        best_free = self._fill_drives()
        form.addRow("On drive:", self.drive)
        refresh = QPushButton("Refresh drives")
        refresh.clicked.connect(self._refresh_drives)
        form.addRow("", refresh)
        self.size = QDoubleSpinBox()
        self.size.setRange(0.1, 4096)
        self.size.setDecimals(3)
        self.size.setValue(max(0.1, min(10, (best_free - 2) / 1024)))
        self.size.setSuffix(" GiB")
        form.addRow("Size:", self.size)
        self.label = QLineEdit("Games")
        form.addRow("Label:", self.label)
        self.mountpoint = QLineEdit("/mnt/games")
        form.addRow("Mount point:", self.mountpoint)
        self.fstype = QComboBox()
        self.fstype.addItems(["ext4", "btrfs", "xfs", "exfat"])
        form.addRow("Filesystem:", self.fstype)
        self.fstab = QCheckBox("Mount at boot (write fstab entry)")
        self.fstab.setChecked(True)
        form.addRow("", self.fstab)
        layout.addLayout(form)

        layout.addWidget(QLabel("The plot — every step, before anything runs:"))
        self.plot = QListWidget()
        layout.addWidget(self.plot)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        DialogButtons.theme(buttons, "Build")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.recipe.currentTextChanged.connect(self._recipe_changed)
        for widget in (self.drive, self.fstype):
            widget.currentIndexChanged.connect(self._refresh_plot)
        self.size.valueChanged.connect(self._refresh_plot)
        self.label.textChanged.connect(self._refresh_plot)
        self.mountpoint.textChanged.connect(self._refresh_plot)
        self.fstab.toggled.connect(self._refresh_plot)
        self._refresh_plot()

    def _fill_drives(self) -> int:
        self.drives = DriveReader().read()
        self.drive.blockSignals(True)
        self.drive.clear()
        best_index = 0
        best_free = -1
        for index, drive in enumerate(self.drives):
            layout = DiskLayout(drive.name)
            gaps = layout.free_segments()
            free_mib = max((gap[1] for gap in gaps), default=0) // (1024 * 1024)
            table = (layout.table_type or "blank").upper()
            self.drive.addItem(
                f"{DriveNames.friendly(drive)} — {table} — {free_mib} MiB free",
                drive.name,
            )
            if free_mib > best_free:
                best_free = free_mib
                best_index = index
        self.drive.setCurrentIndex(best_index)
        self.drive.blockSignals(False)
        return best_free

    def _refresh_drives(self) -> None:
        self._fill_drives()
        self._refresh_plot()

    def _recipe_changed(self, recipe: str) -> None:
        label, mountpoint, fstype = WizardRecipes.RECIPES[recipe]
        self.label.setText(label)
        self.mountpoint.setText(mountpoint)
        self.fstype.setCurrentText(fstype)
        virtual = recipe.startswith("Test disk")
        keeper = recipe.startswith("Keeper")
        self.drive.setEnabled(not virtual and not keeper)
        self.mountpoint.setEnabled(not virtual and not keeper)
        self.fstab.setEnabled(not virtual and not keeper)
        self._refresh_plot()

    def _build_chain(self) -> Chain | None:
        recipe = self.recipe.currentText()
        if recipe.startswith("Keeper"):
            return None
        size_mib = int(self.size.value() * 1024)
        label = self.label.text().strip()
        fstype = self.fstype.currentText()
        if recipe.startswith("Test disk"):
            return self._virtual_chain(size_mib, label, fstype)
        drive_name = self.drive.currentData()
        if not drive_name:
            return None
        mountpoint = self.mountpoint.text().strip()
        layout = DiskLayout(drive_name)
        if layout.table_type == "dos" and layout.size_bytes > 2 * 1024**4:
            return None  # MBR cannot address past 2 TiB
        gaps = layout.free_segments()
        if not gaps:
            return None
        offset, free_bytes = max(gaps, key=lambda gap: gap[1])
        if size_mib * 1024 * 1024 > free_bytes:
            return None
        state: dict[str, str] = {}

        def create() -> tuple[bool, str]:
            worker = CreatePartitionWorker(
                drive_name,
                offset,
                size_mib * 1024 * 1024,
                layout.table_type or "gpt",
                fstype,
                label,
            )
            outcome: dict[str, tuple[bool, str]] = {}
            worker.finished_ok.connect(lambda m: outcome.update(r=(True, m)))
            worker.failed.connect(lambda m: outcome.update(r=(False, m)))
            worker.run()
            ok, message = outcome.get("r", (False, "Create did not report."))
            if ok:
                # MBR has no partition names, and the format label does
                # not always land — find the new partition by its drive.
                for drive in DriveReader().read():
                    if drive.name != drive_name:
                        continue
                    for part in drive.partitions:
                        if part.uuid:
                            state["uuid"] = part.uuid
                            state["device"] = f"/dev/{part.name}"
                            state["label"] = part.label or ""
            return ok, message

        def ensure_label() -> tuple[bool, str]:
            if state.get("label") == label:
                return True, f"Label {label} in place."
            from omadisk.labels import LabelManager

            device = state.get("device", "").removeprefix("/dev/")
            for drive in DriveReader().read():
                for part in drive.partitions:
                    if part.name == device:
                        result = LabelManager().rename(part, label)
                        return result.ok, result.message
            return False, "New partition not found for labeling."

        def unmount() -> tuple[bool, str]:
            device = state.get("device", "")
            result = subprocess.run(
                ["udisksctl", "unmount", "-b", device, "--no-user-interaction"],
                capture_output=True,
                text=True,
                check=False,
            )
            return result.returncode == 0, (
                f"Unmounted {device}."
                if result.returncode == 0
                else (result.stderr or result.stdout).strip()
            )

        def mkdir() -> tuple[bool, str]:
            result = subprocess.run(
                ["pkexec", "mkdir", "-p", mountpoint],
                capture_output=True,
                text=True,
                check=False,
            )
            return result.returncode == 0, (
                f"Mount point {mountpoint} ready."
                if result.returncode == 0
                else (result.stderr or result.stdout).strip()
            )

        def write_fstab() -> tuple[bool, str]:
            uuid = state.get("uuid", "")
            if not uuid:
                return False, "Could not read the new partition UUID."
            line = (
                f"UUID={uuid} {mountpoint} {fstype} "
                "defaults,nofail,x-systemd.device-timeout=10,noatime 0 2"
            )
            backup = subprocess.run(
                ["pkexec", "cp", "/etc/fstab", "/etc/fstab.omadisk-backup"],
                capture_output=True,
                text=True,
                check=False,
            )
            if backup.returncode != 0:
                return False, (backup.stderr or backup.stdout).strip()
            result = subprocess.run(
                ["pkexec", "tee", "-a", "/etc/fstab"],
                input=line + "\n",
                capture_output=True,
                text=True,
                check=False,
            )
            return result.returncode == 0, (
                f"fstab entry written: {line}"
                if result.returncode == 0
                else (result.stderr or result.stdout).strip()
            )

        def mount() -> tuple[bool, str]:
            result = subprocess.run(
                ["pkexec", "mount", mountpoint],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                return False, (result.stderr or result.stdout).strip()
            owner = getpass.getuser()
            subprocess.run(
                ["pkexec", "chown", f"{owner}:{owner}", mountpoint],
                capture_output=True,
                text=True,
                check=False,
            )
            return True, f"Mounted at {mountpoint}, owned by {owner}."

        steps = []
        if not layout.table_type:

            def initialize() -> tuple[bool, str]:
                from omadisk.udisks import UDisks

                path = UDisks.object_path(drive_name)
                result = subprocess.run(
                    [
                        "busctl",
                        "call",
                        "org.freedesktop.UDisks2",
                        path,
                        "org.freedesktop.UDisks2.Block",
                        "Format",
                        "sa{sv}",
                        "gpt",
                        "0",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                return result.returncode == 0, (
                    f"Initialized /dev/{drive_name} with a GPT table."
                    if result.returncode == 0
                    else (result.stderr or result.stdout).strip()
                )

            steps.append(
                ChainStep(
                    "Initialize partition table",
                    f"GPT on /dev/{drive_name} (blank drive)",
                    initialize,
                )
            )
        steps += [
            ChainStep(
                "Create partition",
                f"{size_mib} MiB {fstype} labeled {label} on /dev/{drive_name}",
                create,
            ),
            ChainStep(
                "Ensure label",
                f"{label} (MBR partitions carry no name)",
                ensure_label,
            ),
        ]
        if mountpoint:
            steps.append(
                ChainStep("Unmount", "free it from the temporary mount", unmount)
            )
            steps.append(ChainStep("Make mount point", mountpoint, mkdir))
            if self.fstab.isChecked():
                steps.append(
                    ChainStep(
                        "Write fstab entry",
                        f"UUID=<read after create> {mountpoint} {fstype} "
                        "defaults,nofail,x-systemd.device-timeout=10,noatime 0 2 "
                        "(backup: /etc/fstab.omadisk-backup)",
                        write_fstab,
                    )
                )
            steps.append(ChainStep("Mount", f"at {mountpoint}", mount))
        return Chain(recipe, steps)

    def _virtual_chain(self, size_mib: int, label: str, fstype: str) -> Chain:
        path = Path.home() / f"{label.lower() or 'test'}.qcow2"
        state: dict[str, str] = {}

        def create_file() -> tuple[bool, str]:
            if path.exists():
                return False, f"{path} already exists."
            result = subprocess.run(
                ["qemu-img", "create", "-f", "qcow2", str(path), f"{size_mib}M"],
                capture_output=True,
                text=True,
                check=False,
            )
            return result.returncode == 0, (
                f"Created {path} ({size_mib} MiB, grows as used)."
                if result.returncode == 0
                else (result.stderr or result.stdout).strip()
            )

        def attach() -> tuple[bool, str]:
            result = subprocess.run(
                ["udisksctl", "loop-setup", "-f", str(path)],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                return False, (result.stderr or result.stdout).strip()
            for word in result.stdout.split():
                if word.startswith("/dev/loop"):
                    state["device"] = word.rstrip(".")
            return True, f"Attached {path} as {state.get('device', 'loop device')}."

        def format_and_mount() -> tuple[bool, str]:
            device = state.get("device", "")
            if not device:
                return False, "Loop device not found after attach."
            name = device.removeprefix("/dev/")
            layout = DiskLayout(name)
            worker = CreatePartitionWorker(
                name,
                1024 * 1024,
                (size_mib - 2) * 1024 * 1024,
                layout.table_type or "gpt",
                fstype,
                label,
            )
            outcome: dict[str, tuple[bool, str]] = {}
            worker.finished_ok.connect(lambda m: outcome.update(r=(True, m)))
            worker.failed.connect(lambda m: outcome.update(r=(False, m)))
            worker.run()
            return outcome.get("r", (False, "Format did not report."))

        return Chain(
            "Test disk (virtual)",
            [
                ChainStep(
                    "Create virtual disk",
                    f"{path} — {size_mib} MiB qcow2, grows as used",
                    create_file,
                ),
                ChainStep("Attach", "loop device, like plugging in a drive", attach),
                ChainStep(
                    "Partition, format, mount",
                    f"{fstype} labeled {label}",
                    format_and_mount,
                ),
            ],
        )

    def _refresh_plot(self) -> None:
        self.chain = self._build_chain()
        self.plot.clear()
        if self.recipe.currentText().startswith("Keeper"):
            self.plot.addItem("Keeper vault — coming soon.")
            return
        if self.chain is None:
            self.plot.addItem(
                "No free space that size on the chosen drive — "
                "shrink something or pick another drive."
            )
            return
        self.plot.addItems(self.chain.plot())

    def _accept(self) -> None:
        if self.chain is None:
            return
        self.accept()
