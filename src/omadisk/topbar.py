from importlib.metadata import version

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QLabel, QSizePolicy, QToolBar, QWidget


class TopBar(QToolBar):
    """Title, Actions, Wizard and Benchmark centered, Details right."""

    refresh_requested = Signal()
    actions_requested = Signal()
    benchmark_requested = Signal()
    wizard_requested = Signal()
    details_toggled = Signal(bool)

    def __init__(self, parent=None) -> None:
        super().__init__("Main", parent)
        self.setMovable(False)
        self.setFloatable(False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.toggleViewAction().setEnabled(False)

        title_label = QLabel(f"omadisk {version('omadisk')}")
        title_font = title_label.font()
        title_font.setBold(True)
        title_label.setFont(title_font)
        self.addWidget(title_label)
        self.addWidget(self._spacer())

        self.actions_button = QAction("Actions", self)
        self.actions_button.setShortcut("Alt+A")
        self.actions_button.setEnabled(False)
        self.actions_button.triggered.connect(
            lambda checked=False: self.actions_requested.emit()
        )
        self.addAction(self.actions_button)

        wizard_button = QAction("Wizard", self)
        wizard_button.setShortcut("Alt+W")
        wizard_button.setToolTip("Plot a whole drive setup (Alt+W)")
        wizard_button.triggered.connect(
            lambda checked=False: self.wizard_requested.emit()
        )
        self.addAction(wizard_button)

        self.benchmark_button = QAction("Benchmark", self)
        self.benchmark_button.setShortcut("Alt+B")
        self.benchmark_button.setEnabled(False)
        self.benchmark_button.setToolTip(
            "Read-only speed test. Nothing is written. (Alt+B)"
        )
        self.benchmark_button.triggered.connect(
            lambda checked=False: self.benchmark_requested.emit()
        )
        self.addAction(self.benchmark_button)

        self.addWidget(self._spacer())

        self.toggle_details = QAction("Details", self)
        self.toggle_details.setShortcut("Alt+D")
        self.toggle_details.setCheckable(True)
        self.toggle_details.setChecked(True)
        self.toggle_details.setToolTip("Toggle details pane (Alt+D)")
        self.toggle_details.toggled.connect(self.details_toggled.emit)
        self.addAction(self.toggle_details)

        refresh_action = QAction("⟳", self)
        refresh_action.setToolTip("Refresh (F5)")
        refresh_action.setShortcut(QKeySequence.StandardKey.Refresh)
        refresh_action.triggered.connect(
            lambda checked=False: self.refresh_requested.emit()
        )
        self.addAction(refresh_action)
        self.refresh_action = refresh_action

    def _spacer(self) -> QWidget:
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        return spacer

    def set_actions_enabled(self, enabled: bool) -> None:
        self.actions_button.setEnabled(enabled)
        self.benchmark_button.setEnabled(enabled)

    def set_details_checked(self, checked: bool) -> None:
        self.toggle_details.blockSignals(True)
        self.toggle_details.setChecked(checked)
        self.toggle_details.blockSignals(False)
