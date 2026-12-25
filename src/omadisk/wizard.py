import getpass
import json
import shutil
import subprocess
from pathlib import Path
from typing import ClassVar

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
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
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from omadisk.chains import Chain, ChainStep
from omadisk.drives import DriveReader
from omadisk.icons import Icons
from omadisk.move_format import DiskLayout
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
        self.pages = QStackedWidget()
        layout.addWidget(self.pages)
        page_recipe = QWidget()
        recipe_layout = QVBoxLayout(page_recipe)
        recipe_layout.addWidget(QLabel("Step 1 of 4 — I want a…"))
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
        recipe_layout.addLayout(recipe_grid)
        recipe_layout.addStretch()
        self.pages.addWidget(page_recipe)

        page_drive = QWidget()
        drive_layout = QVBoxLayout(page_drive)
        drive_header = QHBoxLayout()
        drive_header.addWidget(QLabel("Step 2 of 4 — On which drive?"))
        drive_header.addStretch()
        refresh = QPushButton(Icons.REFRESH)
        refresh.setObjectName("topbarGlyph")
        refresh.setToolTip("Refresh drives")
        refresh.setAccessibleName("Refresh drives")
        refresh.setFixedWidth(36)
        refresh.clicked.connect(self._refresh_drives)
        drive_header.addWidget(refresh)
        drive_layout.addLayout(drive_header)
        self.drive_group = QButtonGroup(self)
        self.drive_group.setExclusive(True)
        self.drive_grid = QGridLayout()
        drive_layout.addLayout(self.drive_grid)
        best_free = self._fill_drives()
        form = QFormLayout()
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
        drive_layout.addLayout(form)
        drive_layout.addStretch()
        self.pages.addWidget(page_drive)

        page_details = QWidget()
        details_layout = QVBoxLayout(page_details)
        details_layout.addWidget(QLabel("Step 3 of 4 — The details"))
        details_form = QFormLayout()
        self.label = QLineEdit("Games")
        details_form.addRow("Label:", self.label)
        self.mountpoint = QLineEdit("/mnt/games")
        details_form.addRow("Mount point:", self.mountpoint)
        details_layout.addLayout(details_form)
        details_layout.addWidget(QLabel("Filesystem:"))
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
            if shutil.which(f"mkfs.{fstype}") is None:
                card.setEnabled(False)
                card.setText(f"{glyph}\n{fstype}\nNot installed")
                card.setToolTip(f"Install the {fstype} tools to use this")
            if fstype == "ext4":
                card.setChecked(True)
            self.fstype_group.addButton(card)
            fstype_grid.addWidget(card, index // 4, index % 4)
        details_layout.addLayout(fstype_grid)
        self.fstab = QCheckBox("Mount at boot (write fstab entry)")
        self.fstab.setObjectName("fstabCheck")
        self.fstab.setAccessibleName("Mount at boot, write fstab entry")
        self.fstab.setToolTip("Add an fstab entry so this mounts at boot")
        self.fstab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fstab.setMinimumHeight(38)
        self.fstab.setChecked(True)
        details_layout.addWidget(self.fstab)
        details_layout.addStretch()
        self.pages.addWidget(page_details)

        page_plot = QWidget()
        plot_layout = QVBoxLayout(page_plot)
        plot_layout.addWidget(
            QLabel("Step 4 of 4 — The plot, every step before anything runs:")
        )
        self.plot = QListWidget()
        self.plot.setWordWrap(True)
        self.plot.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        plot_layout.addWidget(self.plot)
        self.pages.addWidget(page_plot)

        nav = QHBoxLayout()
        self.previous_button = QPushButton("Previous")
        self.previous_button.clicked.connect(self._previous_page)
        nav.addWidget(self.previous_button)
        nav.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        nav.addWidget(cancel)
        self.next_button = QPushButton("Next")
        self.next_button.clicked.connect(self._next_page)
        nav.addWidget(self.next_button)
        layout.addLayout(nav)
        self._update_nav()

        self.recipe_group.buttonClicked.connect(
            lambda button: self._recipe_changed(button.property("recipe"))
        )
        self.fstype_group.buttonClicked.connect(lambda button: self._refresh_plot())
        self.drive_group.buttonClicked.connect(lambda button: self._drive_changed())
        self.size.valueChanged.connect(self._refresh_plot)
        self.size_slider.valueChanged.connect(self._slider_changed)
        self.label.textChanged.connect(self._refresh_plot)
        self.mountpoint.textChanged.connect(self._refresh_plot)
        self.fstab.toggled.connect(self._refresh_plot)
        self._refresh_plot()

    def _drive_changed(self) -> None:
        """Clamp size to the newly picked drive's free space."""
        checked = self.drive_group.checkedButton()
        drive_name = checked.property("drive") if checked else None
        if drive_name:
            gaps = DiskLayout(drive_name).free_segments()
            free_mib = max((gap[1] for gap in gaps), default=0) // (1024 * 1024)
            max_gib = max(0.1, (free_mib - 2) / 1024)
            if self.size.value() > max_gib:
                self.size.blockSignals(True)
                self.size.setValue(max_gib)
                self.size.blockSignals(False)
            self._slider_changed(self.size_slider.value())
            return
        self._refresh_plot()

    def _slider_changed(self, percent: int) -> None:
        recipe = self.recipe_group.checkedButton().property("recipe")
        if recipe.startswith("Test disk"):
            self.size.blockSignals(True)
            self.size.setValue(max(0.1, 4 * percent / 100))
            self.size.blockSignals(False)
            self._refresh_plot()
            return
        checked = self.drive_group.checkedButton()
        drive_name = checked.property("drive") if checked else None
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
        for button in list(self.drive_group.buttons()):
            self.drive_group.removeButton(button)
            button.deleteLater()
        while self.drive_grid.count():
            item = self.drive_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        best_card = None
        best_free = -1
        for index, drive in enumerate(self.drives):
            layout = DiskLayout(drive.name)
            gaps = layout.free_segments()
            free_mib = max((gap[1] for gap in gaps), default=0) // (1024 * 1024)
            table = (layout.table_type or "blank").upper()
            glyph = "\U000f0553" if drive.removable else "\U000f02ca"
            card = QPushButton(
                f"{glyph}\n{DriveNames.friendly(drive)}\n{table} — {free_mib} MiB free"
            )
            card.setObjectName("formatCard")
            card.setCheckable(True)
            card.setMinimumHeight(84)
            card.setProperty("drive", drive.name)
            self.drive_group.addButton(card)
            self.drive_grid.addWidget(card, index // 3, index % 3)
            if free_mib > best_free:
                best_free = free_mib
                best_card = card
        if best_card is not None:
            best_card.setChecked(True)
        return best_free

    def _update_nav(self) -> None:
        page = self.pages.currentIndex()
        self.previous_button.setEnabled(page > 0)
        self.next_button.setText("Build" if page == self.pages.count() - 1 else "Next")

    def _next_page(self) -> None:
        if self.pages.currentIndex() == self.pages.count() - 1:
            self._accept()
            return
        self.pages.setCurrentIndex(self.pages.currentIndex() + 1)
        self._update_nav()

    def _previous_page(self) -> None:
        self.pages.setCurrentIndex(max(0, self.pages.currentIndex() - 1))
        self._update_nav()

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
        if virtual and self.size.value() < 0.5:
            self.size.setValue(1)
        for button in self.drive_group.buttons():
            button.setEnabled(not virtual and not keeper)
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
        checked = self.drive_group.checkedButton()
        drive_name = checked.property("drive") if checked else None
        if not drive_name:
            return None
        mountpoint = self.mountpoint.text().strip().rstrip("/") or "/"
        self.plot_reason = None
        if mountpoint:
            from omadisk.mounts import MountGuard

            guard = MountGuard()
            free = guard.free_mount_name(mountpoint, self.drives)
            if free != mountpoint:
                mountpoint = free
                self.mountpoint.blockSignals(True)
                self.mountpoint.setText(free)
                self.mountpoint.blockSignals(False)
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
        stream = None

        def step_runner(name: str):
            def run() -> tuple[bool, str]:
                nonlocal stream
                if stream is None:
                    from omadisk.helper import PlanStream

                    stream = PlanStream(plan_steps)
                return stream.wait_step(name)

            return run

        drive = next((d for d in self.drives if d.name == drive_name), None)
        mounts = [
            {"device": f"/dev/{part.name}", "mountpoint": mountpoint}
            for part in (drive.partitions if drive else [])
            for mountpoint in (part.mountpoints or [])
        ]
        if mounts:
            plan_steps.append(
                {
                    "name": "Unmount existing partitions",
                    "action": "unmount_drive",
                    "drive": drive_name,
                    "mounts": mounts,
                }
            )
            detail = ", ".join(f"{m['device']} from {m['mountpoint']}" for m in mounts)
            steps.append(
                ChainStep(
                    "Unmount existing partitions",
                    f"unmount {detail} so sfdisk can change the table",
                    step_runner("Unmount existing partitions"),
                )
            )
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
        if mounts:
            plan_steps.append(
                {
                    "name": "Mount existing partitions back",
                    "action": "remount_drive",
                    "drive": drive_name,
                }
            )
            steps.append(
                ChainStep(
                    "Mount existing partitions back",
                    "put the partitions that were mounted back where they were",
                    step_runner("Mount existing partitions back"),
                )
            )
        return Chain(recipe, steps)

    def _virtual_chain(self, size_mib: int, label: str, fstype: str) -> Chain:
        path = Path.home() / f"{label.lower() or 'test'}.qcow2"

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

        def attach_and_build() -> tuple[bool, str]:
            from omadisk.helper import run_privileged

            plan = {
                "steps": [
                    {
                        "name": "Attach and build",
                        "action": "build_virtual",
                        "path": str(path),
                        "size_mib": size_mib,
                        "fstype": fstype,
                        "label": label,
                    },
                    {
                        "name": "Mount",
                        "action": "setup_mount",
                        "mountpoint": f"/run/media/{getpass.getuser()}/{label}",
                        "fstype": fstype,
                        "fstab": False,
                        "owner": getpass.getuser(),
                    },
                ]
            }
            result = run_privileged(plan)
            messages = []
            for line in result.stdout.splitlines():
                try:
                    report = json.loads(line)
                except json.JSONDecodeError:
                    continue
                messages.append(report["message"])
                if not report["ok"]:
                    return False, report["message"]
            if result.returncode != 0 or not messages:
                lines = (result.stderr or "Helper failed.").strip().splitlines()
                return False, lines[-1] if lines else "Helper failed."
            return True, " ".join(messages)

        return Chain(
            "Test disk (virtual)",
            [
                ChainStep(
                    "Create virtual disk",
                    f"{path} — {size_mib} MiB qcow2, grows as used",
                    create_file,
                ),
                ChainStep(
                    "Attach, partition, format",
                    f"nbd device, {fstype} labeled {label}",
                    attach_and_build,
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
                getattr(self, "plot_reason", None)
                or "No free space that size on the chosen drive — "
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
