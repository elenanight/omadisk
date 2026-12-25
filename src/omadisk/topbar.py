from importlib.metadata import version

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QLabel,
    QMenu,
    QSizePolicy,
    QToolBar,
    QToolButton,
    QWidget,
)

from omadisk.icons import Icons


class TopBar(QToolBar):
    """Title, Actions, Wizard and Benchmark centered, Details right."""

    refresh_requested = Signal()
    actions_requested = Signal()
    benchmark_requested = Signal()
    wizard_requested = Signal()
    details_toggled = Signal(bool)
    update_check_requested = Signal()
    polkit_install_requested = Signal()
    benchmark_history_requested = Signal()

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

        menu_button = QToolButton(self)
        menu_button.setText(Icons.MENU)
        menu_button.setObjectName("topbarGlyph")
        menu_button.setToolTip("Updates and helper")
        menu_button.setAccessibleName("Updates and helper menu")
        menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(menu_button)
        check_updates = QAction("Check for updates", menu)
        check_updates.triggered.connect(
            lambda checked=False: self.update_check_requested.emit()
        )
        menu.addAction(check_updates)
        install_helper = QAction("Install privileged helper…", menu)
        install_helper.triggered.connect(
            lambda checked=False: self.polkit_install_requested.emit()
        )
        menu.addAction(install_helper)
        menu.addSeparator()
        history = QAction("Benchmark history", menu)
        history.triggered.connect(
            lambda checked=False: self.benchmark_history_requested.emit()
        )
        menu.addAction(history)
        menu_button.setMenu(menu)
        self.addWidget(menu_button)
        self.menu_button = menu_button
        self.menu = menu

        refresh_action = QAction(Icons.REFRESH, self)
        refresh_action.setToolTip("Refresh (F5)")
        refresh_action.setStatusTip("Refresh drives (F5)")
        refresh_action.setShortcut(QKeySequence.StandardKey.Refresh)
        refresh_action.triggered.connect(
            lambda checked=False: self.refresh_requested.emit()
        )
        self.addAction(refresh_action)
        self.refresh_action = refresh_action
        refresh_button = self.widgetForAction(refresh_action)
        if refresh_button is not None:
            refresh_button.setObjectName("topbarGlyph")
            refresh_button.setAccessibleName("Refresh drives")
            refresh_button.setToolTip("Refresh (F5)")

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
