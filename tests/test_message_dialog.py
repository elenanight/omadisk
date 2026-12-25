import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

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
        assert bar.menu_button.accessibleName() == "Updates and helper menu (Alt+M)"
        labels = [action.text() for action in bar.menu.actions()]
        assert labels == [
            "Check for updates",
            "Install privileged helper…",
            "",
            "Benchmark history",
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
