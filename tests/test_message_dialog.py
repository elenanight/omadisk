import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from typing import ClassVar

import pytest
from PySide6.QtWidgets import QApplication, QProgressBar

from omadisk.icons import Icons
from omadisk.message_dialog import MessageDialog
from omadisk.theme import Theme
from omadisk.topbar import TopBar


@pytest.fixture(scope="module")
def app():
    instance = QApplication.instance() or QApplication([])
    instance.setStyleSheet(Theme().stylesheet())
    return instance


class TestMessageDialog:
    def test_confirm_has_verbs_not_yes_no(self, app):
        dialog = MessageDialog(
            None,
            "Install the privileged helper?",
            "One password for the whole run.",
            confirm_text="Install",
        )
        assert dialog.confirm_button.text() == "Install"
        assert dialog.confirm_button.objectName() == "dialogOk"
        assert dialog.confirm_button.isDefault()
        assert dialog.cancel_button.text() == "Not now"
        assert dialog.cancel_button.objectName() == "dialogCancel"
        dialog.close()

    def test_inform_has_one_close(self, app):
        dialog = MessageDialog(None, "Upgrade", "Done.")
        assert dialog.confirm_button is None
        assert dialog.cancel_button.text() == "Close"
        assert dialog.cancel_button.isDefault()
        dialog.close()

    def test_progress_has_bar_and_no_cancel(self, app):
        dialog = MessageDialog.progress(None, "Working", "One moment.")
        bars = dialog.findChildren(QProgressBar)
        assert len(bars) == 1
        assert bars[0].minimum() == bars[0].maximum() == 0
        assert not dialog.cancel_button.isVisible()
        dialog.close()


class TestTopBarGlyphs:
    def test_refresh_and_menu_glyphs(self, app):
        bar = TopBar()
        assert bar.refresh_action.text() == Icons.REFRESH
        assert bar.refresh_action.toolTip() == "Refresh (F5)"
        refresh_button = bar.widgetForAction(bar.refresh_action)
        assert refresh_button.accessibleName() == "Refresh drives"
        assert refresh_button.objectName() == "topbarGlyph"
        assert bar.menu_button.text() == Icons.MENU
        assert bar.menu_button.accessibleName() == (
            "Menu, updates, release notes and helper (Alt+M)"
        )
        labels = [action.text() for action in bar.menu.actions()]
        assert labels == [
            "Check for updates",
            "Release notes",
            "Install privileged helper…",
        ]
        bar.close()


class TestTopBarMnemonics:
    def test_letters_shortcuts_and_tooltips(self, app):
        bar = TopBar()
        expected = {
            "A": ("Actions", "Alt+A"),
            "W": ("Wizard", "Alt+W"),
            "B": ("Benchmark", "Alt+B"),
            "D": ("Details", "Alt+D"),
        }
        assert set(bar.mnemonic_buttons) == set(expected)
        shortcuts = []
        for letter, (label, shortcut) in expected.items():
            button = bar.mnemonic_buttons[letter]
            action = button.defaultAction()
            assert button.label == label
            assert label[button.mnemonic_index].upper() == letter
            assert action.text() == label  # plain, no & markup
            assert action.shortcut().toString() == shortcut
            assert shortcut in action.toolTip()
            assert shortcut in button.accessibleName()
            shortcuts.append(shortcut)
        assert len(shortcuts) == len(set(shortcuts))
        # Glyph buttons keep their own binds, no letter needed.
        assert bar.menu_button.shortcut().toString() == "Alt+M"
        assert "Alt+M" in bar.menu_button.toolTip()
        assert bar.refresh_action.shortcut().toString() == "F5"
        bar.close()

    def test_mnemonic_buttons_track_action_state(self, app):
        bar = TopBar()
        bar.show()
        app.processEvents()
        assert not bar.mnemonic_buttons["A"].isEnabled()
        bar.set_actions_enabled(True)
        assert bar.mnemonic_buttons["A"].isEnabled()
        assert bar.mnemonic_buttons["B"].isEnabled()
        assert bar.mnemonic_buttons["D"].isChecked()
        bar.set_details_checked(False)
        assert not bar.mnemonic_buttons["D"].isChecked()
        # Painting every state must not blow up offscreen.
        for button in bar.mnemonic_buttons.values():
            assert not button.grab().isNull()
        bar.close()


class TestHamburgerMenu:
    """Elena: the extra menu should wear a hamburger glyph,
    and benchmark history shouldn't be an option in it —
    history lives in the Benchmark overlay."""

    def test_menu_glyph_is_bars_not_ellipsis(self, app):
        assert Icons.MENU == "\uf0c9"  # Font Awesome bars
        bar = TopBar()
        assert bar.menu_button.text() == "\uf0c9"
        assert bar.menu_button.shortcut().toString() == "Alt+M"
        assert "benchmark" not in bar.menu_button.toolTip().lower()
        assert "benchmark" not in bar.menu_button.accessibleName().lower()
        labels = [action.text() for action in bar.menu.actions()]
        assert "Benchmark history" not in labels
        assert not hasattr(bar, "benchmark_history_requested")
        bar.close()


class TestThemeContrast:
    """Elena changed theme and the checked Details button went
    dull: derived colors must stay readable on any tokens."""

    THEMES: ClassVar[list[Theme]] = [
        Theme(),  # stock dark blue accent
        Theme(  # Omarchy Matte Black, Elena's dull-Details theme
            accent="#e68e0d",
            selection="#2a2a2a",
            muted="#333333",
            background="#121212",
            dark_background="#0d0d0d",
            lighter_background="#1e1e1e",
            foreground="#bebebe",
            dark_foreground="#555555",
            light_foreground="#8a8a8d",
        ),
        Theme(
            accent="#333333",
            background="#121212",
            dark_background="#0d0d0d",
            foreground="#bebebe",
        ),  # dull
        Theme(
            accent="#2a2a2a", background="#1a1b26", foreground="#c0caf5"
        ),  # accent on the background
        Theme(
            mode="light",
            accent="#dddddd",
            background="#ffffff",
            dark_background="#eeeeee",
            foreground="#222222",
        ),
        Theme(
            mode="light",
            accent="#f5f5f5",
            background="#fafafa",
            dark_background="#ffffff",
            foreground="#333333",
        ),
    ]

    def test_checked_colors_readable_on_every_theme(self):
        for theme in self.THEMES:
            assert Theme.contrast(theme.checked_background, theme.background) >= 3.0
            assert Theme.contrast(theme.on_checked, theme.checked_background) >= 4.5
            assert Theme.contrast(theme.mnemonic_accent, theme.background) >= 4.5

    def test_good_accent_passes_through_untouched(self):
        # Matte Black: orange accent stays orange, dark text on it.
        theme = Theme(
            accent="#e68e0d",
            background="#121212",
            dark_background="#0d0d0d",
            foreground="#bebebe",
        )
        assert theme.checked_background == "#e68e0d"
        assert theme.mnemonic_accent == "#e68e0d"
        assert theme.on_checked == "#0d0d0d"

    def test_stylesheet_carries_derived_checked_colors(self):
        theme = Theme(accent="#333333", background="#121212")
        sheet = theme.stylesheet()
        assert theme.checked_background in sheet
        assert theme.on_checked in sheet
        assert "$checked_background" not in sheet
        assert "$on_checked" not in sheet

    def test_labels_have_no_highlight_background(self):
        # Banner/dialog text sits on its panel, not a painted rectangle:
        # the global QWidget background must not fill labels.
        sheet = Theme().stylesheet()
        assert "QLabel {" in sheet
        assert "#updateBanner QLabel {" in sheet
        banner_rule = sheet.split("#updateBanner QLabel {", 1)[1].split("}", 1)[0]
        assert "background: transparent" in banner_rule
