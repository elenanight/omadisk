import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from omadisk import details as details_module
from omadisk.benchmark_overlay import BenchmarkOverlay
from omadisk.details import DetailsPane
from omadisk.drives import Drive, Partition
from omadisk.history import BenchmarkHistory
from omadisk.smart import SmartHealth, SmartReport
from omadisk.theme import Theme
from omadisk.topbar import TopBar


@pytest.fixture(scope="module")
def app():
    instance = QApplication.instance() or QApplication([])
    instance.setStyleSheet(Theme().stylesheet())
    return instance


def partition(name="sda1", label="Games"):
    return Partition(
        name=name,
        size="1.8T",
        fstype="ext4",
        mountpoint="/mnt/games",
        path=f"/dev/{name}",
        label=label,
    )


class TestBenchmarkOverlay:
    def test_path_picker_and_history_follow_selection(self, app, tmp_path):
        history = BenchmarkHistory(tmp_path / "history.json")
        history.record("/dev/sda1", "Games", 125.0, 2048)
        history.record("/dev/nvme0n1p2", "Linux", 900.0, 2048)
        host = QWidget()
        host.resize(1100, 640)
        host.show()
        overlay = BenchmarkOverlay(host)
        parts = [partition(), partition("nvme0n1p2", "Linux")]
        overlay.show_over(
            QRect(0, 0, 1100, 640), parts, selected=parts[1], history=history
        )
        assert overlay.isVisible()
        assert overlay.chosen_partition().name == "nvme0n1p2"
        assert "Linux" in overlay.path_box.currentText()
        assert "/dev/nvme0n1p2" in overlay.path_box.currentText()
        # History follows the chosen path only.
        assert overlay.table.rowCount() == 1
        assert overlay.table.item(0, 1).text() == "/dev/nvme0n1p2"
        # All devices widens the same table.
        overlay.all_devices.setChecked(True)
        assert overlay.table.rowCount() == 2
        assert "2 runs across 2 devices" in overlay.summary.text()
        # Switching path re-filters.
        overlay.all_devices.setChecked(False)
        overlay.path_box.setCurrentIndex(0)
        assert overlay.table.rowCount() == 1
        assert overlay.table.item(0, 1).text() == "/dev/sda1"
        overlay.close()
        host.close()

    def test_run_emits_chosen_partition_and_closes(self, app, tmp_path):
        host = QWidget()
        overlay = BenchmarkOverlay(host)
        parts = [partition()]
        overlay.show_over(
            QRect(0, 0, 1100, 640),
            parts,
            history=BenchmarkHistory(tmp_path / "history.json"),
        )
        assert "No benchmark runs" in overlay.summary.text()
        picked = []
        overlay.run_requested.connect(picked.append)
        overlay.run_button.click()
        assert [part.name for part in picked] == ["sda1"]
        assert not overlay.isVisible()
        host.close()

    def test_no_paths_disables_run(self, app, tmp_path):
        host = QWidget()
        host.show()
        overlay = BenchmarkOverlay(host)
        overlay.show_over(
            QRect(0, 0, 1100, 640),
            [],
            history=BenchmarkHistory(tmp_path / "history.json"),
        )
        assert not overlay.run_button.isEnabled()
        assert not overlay.path_box.isEnabled()
        assert overlay.no_paths.isVisible()
        overlay.close()
        host.close()


class TestTopBarBenchmark:
    def test_benchmark_stays_live_without_selection(self, app):
        bar = TopBar()
        assert bar.benchmark_button.isEnabled()
        bar.set_actions_enabled(False)
        assert not bar.actions_button.isEnabled()
        assert bar.benchmark_button.isEnabled()
        bar.close()


class TestDetailsPane:
    def test_smart_verdict_is_the_button(self, app, monkeypatch):
        report = SmartReport(
            health=SmartHealth(False, 42.0, 14700),
            failed_in_past=1,
        )
        monkeypatch.setattr(
            details_module.SmartReader,
            "read_detail",
            lambda self, serial: report,
        )
        opened = []

        class FakeDialog:
            def __init__(self, parent, drive_words, given_report):
                opened.append((drive_words, given_report))

            def exec(self):
                return 0

        monkeypatch.setattr(details_module, "SmartDetailDialog", FakeDialog)
        pane = DetailsPane()
        pane.show_drive(
            Drive(
                name="sda",
                model="Seagate HDD",
                size="2T",
                serial="SERIAL",
                rotational=True,
            )
        )
        button = pane.smart_status_button
        assert button is not None
        assert "Warning" in button.text()
        assert button.property("verdict") == "warning"
        assert button.objectName() == "smartStatus"
        assert "Open SMART health" in button.accessibleName()
        labels = [b.text() for b in pane.findChildren(QPushButton)]
        assert not any("SMART detail" in label for label in labels)
        button.click()
        assert opened and opened[0][1] is report
        pane.close()

    def test_partition_shows_last_benchmark_without_button(
        self, app, tmp_path, monkeypatch
    ):
        path = tmp_path / "history.json"
        BenchmarkHistory(path).record("/dev/sda1", "Games", 125.0, 2048)
        monkeypatch.setattr(
            BenchmarkHistory, "default_path", staticmethod(lambda: path)
        )
        pane = DetailsPane()
        pane.show_partition(partition())
        labels = [label.text() for label in pane.findChildren(QLabel)]
        assert any("125 MB/s" in label for label in labels)
        buttons = [b.text() for b in pane.findChildren(QPushButton)]
        assert not any("Benchmark history" in text for text in buttons)
        pane.close()
