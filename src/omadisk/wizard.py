import getpass
import json
import subprocess
import sys
from pathlib import Path
from typing import ClassVar

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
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
        self.setMinimumWidth(620)
        self.chain: Chain | None = None
        self.drives = DriveReader().read()

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("I want a…"))
        recipe_faces = {
            "Games drive": ("\U000f0297", "Games", "Straight ext4, real disk"),
            "Dev drive": ("\uf121", "Dev", "Code lives here"),
            "Projects drive": ("\uf07b", "Projects", "Work in progress"),
            "Test disk (virtual)": ("\U000f061a", "Test disk", "qcow2, grows as used"),
            "Keeper vault — coming soon": (
                "\U000f033e",
                "Keeper",
                "Vault — coming soon",
            ),
        }
        self.recipe_group = QButtonGroup(self)
        self.recipe_group.setExclusive(True)
        recipe_grid = QGridLayout()
        for index, recipe in enumerate(WizardRecipes.RECIPES):
            glyph, title, hint = recipe_faces[recipe]
            card = QPushButton(f"{glyph}\n{title}\n{hint}")
            card.setObjectName("formatCard")
            card.setCheckable(True)
            card.setMinimumHeight(84)
            card.setProperty("recipe", recipe)
            if index == 0:
                card.setChecked(True)
            self.recipe_group.addButton(card)
            recipe_grid.addWidget(card, index // 3, index % 3)
        layout.addLayout(recipe_grid)

        form = QFormLayout()
        self.drive = QComboBox()
        best_free = self._fill_drives()
        drive_row = QHBoxLayout()
        drive_row.addWidget(self.drive, stretch=1)
        refresh = QPushButton("⟳")
        refresh.setToolTip("Refresh drives")
        refresh.setFixedWidth(36)
        refresh.clicked.connect(self._refresh_drives)
        drive_row.addWidget(refresh)
        form.addRow("On drive:", drive_row)
        self.size = QDoubleSpinBox()
        self.size.setRange(0.1, 4096)
        self.size.setDecimals(3)
        self.size.setValue(max(0.1, min(10, (best_free - 2) / 1024)))
        self.size.setSuffix(" GiB")
        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(1, 100)
        self.size_slider.setValue(100)
        size_row = QHBoxLayout()
        size_row.addWidget(self.size_slider, stretch=1)
        size_row.addWidget(self.size)
        form.addRow("Size:", size_row)
        self.label = QLineEdit("Games")
        form.addRow("Label:", self.label)
        self.mountpoint = QLineEdit("/mnt/games")
        form.addRow("Mount point:", self.mountpoint)
        layout.addLayout(form)
        layout.addWidget(QLabel("Filesystem:"))
        fstype_faces = {
            "ext4": ("\uf17c", "Linux workhorse"),
            "btrfs": ("\U000f024b", "Snapshots, checksums"),
            "xfs": ("\U000f061a", "Big files, fast"),
            "exfat": ("\U000f0553", "USB, Windows + Linux"),
        }
        self.fstype_group = QButtonGroup(self)
        self.fstype_group.setExclusive(True)
        fstype_grid = QGridLayout()
        for index, (fstype, (glyph, hint)) in enumerate(fstype_faces.items()):
            card = QPushButton(f"{glyph}\n{fstype}\n{hint}")
            card.setObjectName("formatCard")
            card.setCheckable(True)
            card.setMinimumHeight(84)
            card.setProperty("fstype", fstype)
            if fstype == "ext4":
                card.setChecked(True)
            self.fstype_group.addButton(card)
            fstype_grid.addWidget(card, index // 4, index % 4)
        layout.addLayout(fstype_grid)
        form = QFormLayout()
        self.fstab = QCheckBox("Mount at boot (write fstab entry)")
        self.fstab.setChecked(True)
        form.addRow("", self.fstab)
        layout.addLayout(form)

        layout.addWidget(QLabel("The plot — every step, before anything runs:"))
        self.plot = QListWidget()
        self.plot.setWordWrap(True)
        self.plot.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.plot)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        DialogButtons.theme(buttons, "Build")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.recipe_group.buttonClicked.connect(
            lambda button: self._recipe_changed(button.property("recipe"))
        )
        self.fstype_group.buttonClicked.connect(lambda button: self._refresh_plot())
        self.drive.currentIndexChanged.connect(self._refresh_plot)
        self.size.valueChanged.connect(self._refresh_plot)
        self.size_slider.valueChanged.connect(self._slider_changed)
        self.label.textChanged.connect(self._refresh_plot)
        self.mountpoint.textChanged.connect(self._refresh_plot)
        self.fstab.toggled.connect(self._refresh_plot)
        self._refresh_plot()

    def _slider_changed(self, percent: int) -> None:
        drive_name = self.drive.currentData()
        if not drive_name:
            return
        gaps = DiskLayout(drive_name).free_segments()
        free_mib = max((gap[1] for gap in gaps), default=0) // (1024 * 1024)
        size_gib = max(0.1, (free_mib - 2) * percent / 100 / 1024)
        self.size.blockSignals(True)
        self.size.setValue(size_gib)
        self.size.blockSignals(False)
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
        for button in self.fstype_group.buttons():
            button.setChecked(button.property("fstype") == fstype)
        virtual = recipe.startswith("Test disk")
        keeper = recipe.startswith("Keeper")
        self.drive.setEnabled(not virtual and not keeper)
        self.mountpoint.setEnabled(not virtual and not keeper)
        self.fstab.setEnabled(not virtual and not keeper)
        self._refresh_plot()

    def _build_chain(self) -> Chain | None:
        recipe = self.recipe_group.checkedButton().property("recipe")
        if recipe.startswith("Keeper"):
            return None
        size_mib = int(self.size.value() * 1024)
        label = self.label.text().strip()
        fstype = self.fstype_group.checkedButton().property("fstype")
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
        plan_steps: list[dict] = []
        steps: list[ChainStep] = []
        results: dict[str, tuple[bool, str]] = {}

        def run_helper() -> None:
            """One password prompt executes the whole plotted plan."""
            if results:
                return
            code = (
                "from omadisk.helper import PrivilegedHelper; "
                "raise SystemExit(PrivilegedHelper.run())"
            )
            result = subprocess.run(
                ["pkexec", sys.executable, "-c", code],
                input=json.dumps({"steps": plan_steps}),
                capture_output=True,
                text=True,
                check=False,
            )
            for line in result.stdout.splitlines():
                try:
                    report = json.loads(line)
                except json.JSONDecodeError:
                    continue
                results[report["step"]] = (report["ok"], report["message"])
            if not results:
                message = (result.stderr or "Authorization cancelled.").strip()
                for step in plan_steps:
                    results[step["name"]] = (False, message)

        def step_runner(name: str):
            def run() -> tuple[bool, str]:
                run_helper()
                return results.get(name, (False, f"{name} did not report."))

            return run

        if not layout.table_type:
            plan_steps.append(
                {
                    "name": "Initialize partition table",
                    "action": "initialize_gpt",
                    "drive": drive_name,
                }
            )
            steps.append(
                ChainStep(
                    "Initialize partition table",
                    f"GPT on /dev/{drive_name} (blank drive)",
                    step_runner("Initialize partition table"),
                )
            )
        plan_steps.append(
            {
                "name": "Create partition",
                "action": "create_partition",
                "drive": drive_name,
                "offset_bytes": offset,
                "size_bytes": size_mib * 1024 * 1024,
                "table_type": layout.table_type or "gpt",
                "fstype": fstype,
                "label": label,
            }
        )
        steps.append(
            ChainStep(
                "Create partition",
                f"{size_mib} MiB {fstype} labeled {label} on /dev/{drive_name} "
                "— one password prompt for the whole plot",
                step_runner("Create partition"),
            )
        )
        if mountpoint:
            plan_steps.append(
                {
                    "name": "Set up mount",
                    "action": "setup_mount",
                    "mountpoint": mountpoint,
                    "fstype": fstype,
                    "fstab": self.fstab.isChecked(),
                    "owner": getpass.getuser(),
                }
            )
            detail = f"make {mountpoint}, mount there, own it"
            if self.fstab.isChecked():
                detail = (
                    f"make {mountpoint}; back up /etc/fstab; append "
                    f"UUID=<read after create> {mountpoint} {fstype} "
                    "defaults,nofail,x-systemd.device-timeout=10,noatime 0 2; "
                    "mount; own it"
                )
            steps.append(ChainStep("Set up mount", detail, step_runner("Set up mount")))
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
        if self.recipe_group.checkedButton().property("recipe").startswith("Keeper"):
            self.plot.addItem("Keeper vault — coming soon.")
            return
        if self.chain is None:
            self.plot.addItem(
                "No free space that size on the chosen drive — "
                "shrink something or pick another drive."
            )
            return
        for line in self.chain.plot():
            item = QListWidgetItem(line)
            self.plot.addItem(item)

    def _accept(self) -> None:
        if self.chain is None:
            return
        self.accept()
