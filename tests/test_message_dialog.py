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
        assert bar.menu_button.accessibleName() == "Updates and helper menu"
        labels = [action.text() for action in bar.menu.actions()]
        assert labels == [
            "Check for updates",
            "Install privileged helper…",
            "",
            "Benchmark history",
        ]
        bar.close()
