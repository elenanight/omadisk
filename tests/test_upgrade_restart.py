import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QWidget

from omadisk.message_dialog import CountdownDialog, MessageDialog
from omadisk.runner import ActionRunner
from omadisk.theme import Theme
from omadisk.update_ui import UpdateBanner, UpdateController
from omadisk.updates import Relauncher, Release, UpdateChecker, Version


@pytest.fixture(scope="module")
def app():
    instance = QApplication.instance() or QApplication([])
    instance.setStyleSheet(Theme().stylesheet())
    return instance


def _release():
    return Release(
        version=Version("0.1.4"),
        tag="v0.1.4",
        url="https://example.test/releases/v0.1.4",
        body="Notes",
    )


class TestRelauncher:
    def test_uv_tool_entry_point_relaunches_itself(self):
        relauncher = Relauncher(
            argv=["/home/x/.local/share/uv/tools/omadisk/bin/omadisk"]
        )
        assert relauncher.command() == [
            "/home/x/.local/share/uv/tools/omadisk/bin/omadisk"
        ]

    def test_checkout_entry_point_keeps_args(self):
        relauncher = Relauncher(argv=[".venv/bin/omadisk", "list"])
        assert relauncher.command() == [".venv/bin/omadisk", "list"]

    def test_module_invocation_falls_back_to_path(self):
        relauncher = Relauncher(
            argv=["python3", "-m", "omadisk"],
            which=lambda name: "/usr/local/bin/omadisk",
        )
        assert relauncher.command()[0] == "/usr/local/bin/omadisk"

    def test_failed_launch_keeps_old_copy_message(self):
        def spawn(command):
            raise OSError("no such file")

        ok, message = Relauncher(argv=["omadisk"], spawn=spawn).relaunch()
        assert not ok
        assert "stays" in message and "by hand" in message


class TestTimers:
    def test_progress_dialog_elapsed_ticks(self, app):
        dialog = MessageDialog.progress(None, "Upgrading", "Working.")
        assert dialog.elapsed_label.text() == "Elapsed 0:00"
        dialog._tick_elapsed()
        dialog._tick_elapsed()
        assert dialog.elapsed_label.text() == "Elapsed 0:02"
        dialog.close()

    def test_countdown_counts_then_accepts(self, app):
        dialog = CountdownDialog(None, "Restarting", seconds=3)
        assert dialog.count_label.text() == "3"
        dialog._tick()
        assert dialog.count_label.text() == "2"
        dialog._tick()
        assert dialog.count_label.text() == "1"
        dialog._tick()
        assert dialog.result() == CountdownDialog.DialogCode.Accepted
        dialog.close()


class _FakeOperations:
    def __init__(self):
        self.paused_states = []

    def set_paused(self, paused):
        self.paused_states.append(paused)


class _FakeWorker:
    def __init__(self):
        self.paused = False

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False


def _runner():
    return ActionRunner(_FakeOperations(), lambda *a: None, lambda *a: None)


class TestQueueGuard:
    def test_idle_queue_no_blockers(self):
        runner = _runner()
        assert runner.upgrade_blocker() is None
        assert runner.restart_blocker() is None

    def test_running_disk_op_defers_upgrade(self):
        runner = _runner()
        runner._busy = True  # disk op, no pausable worker
        assert "cannot pause safely" in runner.upgrade_blocker()
        assert "will not restart over them" in runner.restart_blocker()

    def test_pausable_op_pauses_for_upgrade_but_blocks_restart(self):
        runner = _runner()
        runner._busy = True
        runner.benchmark_worker = _FakeWorker()
        assert runner.upgrade_blocker() is None
        assert runner.pause_pausable()
        assert runner.benchmark_worker.paused
        assert runner.restart_blocker() is not None
        assert runner.resume_pausable()
        assert not runner.benchmark_worker.paused

    def test_waiting_queue_blocks_restart_not_upgrade(self):
        runner = _runner()
        runner._queue.append(("Resize Games", lambda: None))
        assert runner.upgrade_blocker() is None
        assert "cannot ride across a restart" in runner.restart_blocker()


class _FakeRunner:
    def __init__(self, upgrade_block=None, restart_block=None):
        self._upgrade_block = upgrade_block
        self._restart_block = restart_block
        self.paused = False
        self.resumed = False

    def upgrade_blocker(self):
        return self._upgrade_block

    def restart_blocker(self):
        return self._restart_block

    def pause_pausable(self):
        self.paused = True
        return True

    def resume_pausable(self):
        self.resumed = True
        return True


def _controller(app, runner=None, relauncher=None):
    window = QWidget()
    banner = UpdateBanner()
    banner.show_release(_release(), "0.1.3")
    checker = UpdateChecker(fetch=lambda: (_ for _ in ()).throw(OSError()))
    controller = UpdateController(
        window,
        banner,
        lambda message: None,
        checker=checker,
        relauncher=relauncher,
        runner=runner,
    )
    controller._start = lambda work, done: done(work())
    return window, banner, controller


class TestRestartOffer:
    def test_success_offers_restart_and_relaunches(self, app, monkeypatch):
        launched = []
        relauncher = Relauncher(
            argv=["omadisk"], spawn=lambda command: launched.append(command)
        )
        window, _banner, controller = _controller(
            app, runner=_FakeRunner(), relauncher=relauncher
        )
        monkeypatch.setattr(
            MessageDialog, "confirm", classmethod(lambda cls, *a, **k: True)
        )
        monkeypatch.setattr(
            CountdownDialog,
            "countdown",
            classmethod(lambda cls, *a, **k: True),
        )
        closed = []
        window.close = lambda: closed.append(True)
        controller._offer_restart(_release(), "Upgrade finished.")
        assert launched == [["omadisk"]]
        assert closed == [True]

    def test_later_keeps_copy_open_and_resumes_ops(self, app, monkeypatch):
        runner = _FakeRunner()
        window, _banner, controller = _controller(app, runner=runner)
        monkeypatch.setattr(
            MessageDialog, "confirm", classmethod(lambda cls, *a, **k: False)
        )
        controller._offer_restart(_release(), "Upgrade finished.")
        assert runner.resumed
        window.close()

    def test_busy_queue_defers_restart_and_resumes(self, app, monkeypatch):
        runner = _FakeRunner(restart_block="Operations are still running.")
        window, _banner, controller = _controller(app, runner=runner)
        informed = []
        monkeypatch.setattr(
            MessageDialog,
            "inform",
            classmethod(lambda cls, parent, title, text: informed.append(text)),
        )
        controller._offer_restart(_release(), "Upgrade finished.")
        assert runner.resumed
        assert "still running" in informed[0]
        window.close()

    def test_upgrade_blocker_stops_before_anything(self, app, monkeypatch):
        runner = _FakeRunner(upgrade_block="A disk operation is running.")
        window, _banner, controller = _controller(app, runner=runner)
        informed = []
        monkeypatch.setattr(
            MessageDialog,
            "inform",
            classmethod(lambda cls, parent, title, text: informed.append(text)),
        )
        controller._confirm_upgrade()
        assert informed == ["A disk operation is running."]
        assert not runner.paused
        window.close()
