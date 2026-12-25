import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QWidget

from omadisk.release_notes import ReleaseNotesDialog
from omadisk.theme import Theme
from omadisk.topbar import TopBar
from omadisk.update_ui import UpdateBanner, UpdateController
from omadisk.updates import Release, UpdateChecker, Version


@pytest.fixture(scope="module")
def app():
    instance = QApplication.instance() or QApplication([])
    instance.setStyleSheet(Theme().stylesheet())
    return instance


def _release(body="## What's new\n\n- **SMART detail** view\n- Benchmark history"):
    return Release(
        version=Version("0.1.3"),
        tag="v0.1.3",
        url="https://example.test/releases/v0.1.3",
        name="omadisk 0.1.3",
        body=body,
    )


class TestReleaseNotesDialog:
    def test_markdown_renders_in_app(self, app):
        dialog = ReleaseNotesDialog(None, _release())
        assert dialog.windowTitle() == "Release notes — omadisk 0.1.3"
        text = dialog.body.toPlainText()
        assert "What's new" in text
        assert "SMART detail" in text
        assert "**" not in text  # rendered, not raw markdown
        assert dialog.github_button.text() == "Open on GitHub"
        assert dialog.close_button.text() == "Close"
        assert dialog.close_button.isDefault()
        dialog.close()

    def test_missing_body_plain_fallback(self, app):
        dialog = ReleaseNotesDialog(None, _release(body=""))
        assert "could not be loaded" in dialog.body.toPlainText()
        assert dialog.github_button.text() == "Open on GitHub"
        dialog.close()

    def test_offline_no_release_fallback(self, app):
        dialog = ReleaseNotesDialog(None, None)
        assert "could not be loaded" in dialog.body.toPlainText()
        dialog.close()


class TestBannerNotes:
    def test_banner_keeps_three_buttons_and_emits(self, app):
        banner = UpdateBanner()
        assert banner.upgrade_button.text() == "Upgrade"
        assert banner.notes_button.text() == "Release notes"
        assert banner.dismiss_button.text() == "Dismiss"
        seen = []
        banner.notes_clicked.connect(lambda: seen.append(True))
        banner.show_release(_release(), "0.1.2")
        banner.notes_button.click()
        assert seen == [True]
        banner.close()


class TestMenuNotes:
    def test_release_notes_buried_in_menu(self, app):
        bar = TopBar()
        labels = [action.text() for action in bar.menu.actions()]
        assert labels == [
            "Check for updates",
            "Release notes",
            "Install privileged helper…",
        ]
        seen = []
        bar.release_notes_requested.connect(lambda: seen.append(True))
        bar.menu.actions()[1].trigger()
        assert seen == [True]
        bar.close()


class TestControllerNotes:
    def _controller(self, app, checker):
        window = QWidget()
        banner = UpdateBanner()
        controller = UpdateController(
            window, banner, lambda message: None, checker=checker
        )
        return window, banner, controller

    def test_menu_offline_uses_cached_release(self, app, monkeypatch):
        checker = UpdateChecker(fetch=lambda: (_ for _ in ()).throw(OSError()))
        window, _banner, controller = self._controller(app, checker)
        controller.latest_release = _release()
        shown = []
        monkeypatch.setattr(
            ReleaseNotesDialog,
            "show_notes",
            classmethod(lambda cls, parent, release: shown.append(release)),
        )
        controller._start = lambda work, done: done(work())
        controller.show_release_notes()
        assert shown == [controller.latest_release]
        window.close()

    def test_menu_fetches_quietly_then_falls_back(self, app, monkeypatch):
        checker = UpdateChecker(fetch=lambda: (_ for _ in ()).throw(OSError()))
        window, _banner, controller = self._controller(app, checker)
        shown = []
        monkeypatch.setattr(
            ReleaseNotesDialog,
            "show_notes",
            classmethod(lambda cls, parent, release: shown.append(release)),
        )
        # Run the background job inline for the test.
        controller._start = lambda work, done: done(work())
        controller.show_release_notes()
        assert shown == [None]  # offline fallback dialog
        window.close()
