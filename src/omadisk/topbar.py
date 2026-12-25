from importlib.metadata import version

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QFontMetrics, QKeySequence
from PySide6.QtWidgets import (
    QLabel,
    QMenu,
    QSizePolicy,
    QStyle,
    QStyleOptionToolButton,
    QStylePainter,
    QToolBar,
    QToolButton,
    QWidget,
)

from omadisk.icons import Icons
from omadisk.theme import Theme


class MnemonicToolButton(QToolButton):
    """Top-bar button, old-days style: the Alt-key letter wears
    the accent color and an underline, so the keybind is visible
    in the label itself. The QAction keeps the plain text, the
    shortcut, and the checked/enabled state; this only paints.
    """

    def __init__(self, action: QAction, mnemonic: str, theme: Theme) -> None:
        super().__init__()
        self.setDefaultAction(action)
        self.label = action.text()
        self.mnemonic = mnemonic.upper()
        self.mnemonic_index = self.label.upper().index(self.mnemonic)
        self._theme = theme
        shortcut = action.shortcut().toString()
        self.setAccessibleName(f"{self.label} ({shortcut})")
        if not action.toolTip() or shortcut not in action.toolTip():
            action.setToolTip(f"{self.label} ({shortcut})")

    def paintEvent(self, event) -> None:
        option = QStyleOptionToolButton()
        option.initFrom(self)
        if self.isChecked():
            # initFrom does not carry the checked state into the
            # style option; without State_On the checked fill
            # never paints and Details looks dull/flat.
            option.state |= QStyle.StateFlag.State_On
        option.text = ""
        option.toolButtonStyle = Qt.ToolButtonStyle.ToolButtonTextOnly
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option)
        rect = self.rect()
        font = self.font()
        metrics = QFontMetrics(font)
        before = self.label[: self.mnemonic_index]
        letter = self.label[self.mnemonic_index]
        after = self.label[self.mnemonic_index + 1 :]
        width = metrics.horizontalAdvance(self.label)
        x = rect.x() + max(0, (rect.width() - width) // 2)
        baseline = (
            rect.y() + (rect.height() + metrics.ascent() - metrics.descent()) // 2
        )
        if not self.isEnabled():
            plain = accent = QColor(self._theme.muted)
        elif self.isChecked():
            # Checked buttons sit on the derived checked fill; the
            # letter keeps its underline and takes the readable
            # on-checked color with the rest, whatever the theme.
            plain = accent = QColor(self._theme.on_checked)
        else:
            plain = QColor(self._theme.foreground)
            accent = QColor(self._theme.mnemonic_accent)
        painter.setFont(font)
        painter.setPen(plain)
        painter.drawText(x, baseline, before)
        x += metrics.horizontalAdvance(before)
        letter_font = self.font()
        letter_font.setUnderline(True)
        letter_font.setBold(True)
        painter.setFont(letter_font)
        painter.setPen(accent)
        painter.drawText(x, baseline, letter)
        x += metrics.horizontalAdvance(letter)
        painter.setFont(font)
        painter.setPen(plain)
        painter.drawText(x, baseline, after)
        painter.end()


class TopBar(QToolBar):
    """Title, Actions, Wizard and Benchmark centered, Details right."""

    refresh_requested = Signal()
    actions_requested = Signal()
    benchmark_requested = Signal()
    wizard_requested = Signal()
    details_toggled = Signal(bool)
    update_check_requested = Signal()
    release_notes_requested = Signal()
    polkit_install_requested = Signal()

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

        self._theme = Theme.load()
        self.mnemonic_buttons: dict[str, MnemonicToolButton] = {}

        self.actions_button = QAction("Actions", self)
        self.actions_button.setShortcut("Alt+A")
        self.actions_button.setEnabled(False)
        self.actions_button.setToolTip("Actions for the selection (Alt+A)")
        self.actions_button.triggered.connect(
            lambda checked=False: self.actions_requested.emit()
        )
        self._add_mnemonic(self.actions_button, "A")

        wizard_button = QAction("Wizard", self)
        wizard_button.setShortcut("Alt+W")
        wizard_button.setToolTip("Plot a whole drive setup (Alt+W)")
        wizard_button.triggered.connect(
            lambda checked=False: self.wizard_requested.emit()
        )
        self.wizard_button = wizard_button
        self._add_mnemonic(wizard_button, "W")

        self.benchmark_button = QAction("Benchmark", self)
        self.benchmark_button.setShortcut("Alt+B")
        self.benchmark_button.setToolTip(
            "Pick a path, run a read-only speed test, see history. (Alt+B)"
        )
        self.benchmark_button.triggered.connect(
            lambda checked=False: self.benchmark_requested.emit()
        )
        self._add_mnemonic(self.benchmark_button, "B")

        self.addWidget(self._spacer())

        self.toggle_details = QAction("Details", self)
        self.toggle_details.setShortcut("Alt+D")
        self.toggle_details.setCheckable(True)
        self.toggle_details.setChecked(True)
        self.toggle_details.setToolTip("Toggle details pane (Alt+D)")
        self.toggle_details.toggled.connect(self.details_toggled.emit)
        self._add_mnemonic(self.toggle_details, "D")

        menu_button = QToolButton(self)
        menu_button.setText(Icons.MENU)
        menu_button.setObjectName("topbarGlyph")
        menu_button.setToolTip("Menu: updates, release notes, helper (Alt+M)")
        menu_button.setAccessibleName("Menu, updates, release notes and helper (Alt+M)")
        menu_button.setShortcut("Alt+M")
        menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(menu_button)
        check_updates = QAction("Check for updates", menu)
        check_updates.triggered.connect(
            lambda checked=False: self.update_check_requested.emit()
        )
        menu.addAction(check_updates)
        release_notes = QAction("Release notes", menu)
        release_notes.triggered.connect(
            lambda checked=False: self.release_notes_requested.emit()
        )
        menu.addAction(release_notes)
        install_helper = QAction("Install privileged helper…", menu)
        install_helper.triggered.connect(
            lambda checked=False: self.polkit_install_requested.emit()
        )
        menu.addAction(install_helper)
        # Benchmark history lives in the Benchmark overlay, not
        # here — Elena: it shouldn't be a menu option.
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

    def _add_mnemonic(self, action: QAction, letter: str) -> None:
        button = MnemonicToolButton(action, letter, self._theme)
        self.mnemonic_buttons[letter] = button
        self.addWidget(button)

    def _spacer(self) -> QWidget:
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        return spacer

    def set_actions_enabled(self, enabled: bool) -> None:
        self.actions_button.setEnabled(enabled)
        # Benchmark stays live: its overlay carries the path picker,
        # so it never needs a selection first.

    def set_details_checked(self, checked: bool) -> None:
        self.toggle_details.blockSignals(True)
        self.toggle_details.setChecked(checked)
        self.toggle_details.blockSignals(False)
