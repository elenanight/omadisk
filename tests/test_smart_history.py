import json
import os
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from omadisk.health_dialogs import SmartDetailDialog
from omadisk.history import BenchmarkHistory
from omadisk.smart import (
    SmartAttribute,
    SmartHealth,
    SmartReader,
    SmartReport,
    attribute_status,
)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


ATA_ROWS = [
    [5, "reallocated-sector-count", 51, 100, 100, 36, 0, 3, {}],
    [9, "power-on-hours", 50, 84, 84, 0, 52_920_000_000, 2, {}],
    [194, "temperature-celsius-2", 34, 42, 64, 0, 315_150, 4, {}],
    [197, "current-pending-sector", 18, 100, 100, 0, 3, 3, {}],
]

NVME_DATA = {
    "avail_spare": {"type": "y", "data": 100},
    "spare_thresh": {"type": "y", "data": 10},
    "percent_used": {"type": "y", "data": 7},
    "total_data_written": {"type": "t", "data": 28_432_494_592_000},
    "media_errors": {"type": "t", "data": 0},
    "temp_sensors": {"type": "aq", "data": [314, 332, 0, 0]},
}


class TestAttributeStatus:
    def test_value_at_threshold_is_failing(self):
        assert attribute_status(5, 36, 36, 36, 0) == "failing"

    def test_watch_raw_count_warns(self):
        assert attribute_status(197, 100, 100, 0, 3) == "warning"
        assert attribute_status(197, 100, 100, 0, 0) == "ok"

    def test_worst_at_threshold_warns(self):
        assert attribute_status(1, 80, 6, 6, 0) == "warning"

    def test_healthy_is_ok(self):
        assert attribute_status(4, 98, 98, 20, 2860) == "ok"


class TestSmartParsing:
    def test_ata_rows_become_plain_attributes(self, monkeypatch):
        reader = SmartReader()
        monkeypatch.setattr(reader, "_busctl_attributes", lambda path, iface: ATA_ROWS)
        attrs = reader._ata_attributes("/org/example")
        assert attrs[0].plain_name == "Reallocated sector count"
        assert attrs[0].raw == "0 sectors"
        assert attrs[1].raw == "14,700 hours"
        assert attrs[2].raw == "42°C"
        # Pending sectors above zero warn even at value 100.
        assert attrs[3].status == "warning"

    def test_nvme_rows(self, monkeypatch):
        reader = SmartReader()
        monkeypatch.setattr(reader, "_busctl_attributes", lambda path, iface: NVME_DATA)
        attrs = reader._nvme_attributes("/org/example")
        names = [a.name for a in attrs]
        assert "available-spare" in names
        assert "percent-used" in names
        written = next(a for a in attrs if a.name == "total-data-written")
        assert written.raw == "28.43 TB"
        temp = next(a for a in attrs if a.name == "temperature")
        assert temp.raw == "59°C warmest sensor"

    def test_nvme_spare_at_threshold_fails(self, monkeypatch):
        reader = SmartReader()
        data = dict(NVME_DATA)
        data["avail_spare"] = {"type": "y", "data": 10}
        monkeypatch.setattr(reader, "_busctl_attributes", lambda path, iface: data)
        attrs = reader._nvme_attributes("/org/example")
        spare = next(a for a in attrs if a.name == "available-spare")
        assert spare.status == "failing"

    def test_drive_path_matches_serial_in_memory(self):
        dump = (
            "/org/freedesktop/UDisks2/drives/AAA111:\n"
            "  org.freedesktop.UDisks2.Drive:\n"
            "    Serial:                       AAA111\n"
            "\n"
            "/org/freedesktop/UDisks2/drives/BBB222:\n"
            "  org.freedesktop.UDisks2.Drive:\n"
            "    Serial:                       BBB222\n"
        )
        reader = SmartReader()
        assert reader._drive_path(dump, "BBB222").endswith("BBB222")
        assert reader._drive_path(dump, "NOPE") is None


class TestVerdict:
    def _report(self, **kwargs):
        return SmartReport(health=SmartHealth(False, 42.0, 14700), **kwargs)

    def test_passing(self):
        assert self._report().verdict == "passing"

    def test_warning_from_failed_in_past(self):
        assert self._report(failed_in_past=1).verdict == "warning"

    def test_failing_attribute_wins(self):
        attr = SmartAttribute(5, "x", 36, 36, 36, "0", "failing")
        assert self._report(attributes=[attr]).verdict == "failing"

    def test_failing_health_wins(self):
        report = SmartReport(health=SmartHealth(True, None, None))
        assert report.verdict == "failing"
        assert "Back up now" in report.verdict_words


class TestBenchmarkHistory:
    def test_round_trip_newest_first(self, tmp_path):
        history = BenchmarkHistory(tmp_path / "history.json")
        base = datetime(2026, 12, 24, 10, 0)
        history.record("/dev/sda1", "Games", 125.0, 2048, when=base)
        history.record(
            "/dev/sda1",
            "Games",
            131.0,
            2048,
            when=base + timedelta(days=1),
        )
        runs = history.runs("/dev/sda1")
        assert [run.mbps for run in runs] == [131.0, 125.0]
        assert runs[0].when_words == "2026-12-25 10:00"

    def test_no_serial_or_uuid_stored(self, tmp_path):
        path = tmp_path / "history.json"
        BenchmarkHistory(path).record("/dev/sda1", "Games", 125.0, 2048)
        text = path.read_text()
        assert "serial" not in text.lower()
        assert "uuid" not in text.lower()
        entry = json.loads(text)[0]
        assert set(entry) == {"device", "name", "when", "mbps", "mib", "kind"}

    def test_caps(self, tmp_path, monkeypatch):
        monkeypatch.setattr(BenchmarkHistory, "MAX_PER_DEVICE", 3)
        monkeypatch.setattr(BenchmarkHistory, "MAX_RUNS", 4)
        history = BenchmarkHistory(tmp_path / "history.json")
        base = datetime(2026, 12, 24, 10, 0)
        for index in range(6):
            history.record(
                "/dev/sda1",
                "Games",
                100.0 + index,
                2048,
                when=base + timedelta(minutes=index),
            )
        history.record("/dev/nvme0n1p2", "Linux", 900.0, 2048, when=base)
        assert len(history.runs("/dev/sda1")) == 3
        assert len(history.runs()) == 4
        assert history.runs("/dev/sda1")[0].mbps == 105.0

    def test_corrupt_file_reads_empty(self, tmp_path):
        path = tmp_path / "history.json"
        path.write_text("not json {")
        assert BenchmarkHistory(path).runs() == []

    def test_trend_words(self, tmp_path):
        history = BenchmarkHistory(tmp_path / "history.json")
        assert "No benchmark" in BenchmarkHistory.trend_words([])
        base = datetime(2026, 12, 24, 10, 0)
        history.record("/dev/sda1", "Games", 100.0, 2048, when=base)
        history.record(
            "/dev/sda1",
            "Games",
            150.0,
            2048,
            when=base + timedelta(days=1),
        )
        words = BenchmarkHistory.trend_words(history.runs("/dev/sda1"))
        assert "2 runs" in words
        assert "best 150 MB/s" in words
        assert "latest 150 MB/s" in words


class TestDialogs:
    def test_smart_detail_dialog(self, app):
        report = SmartReport(
            health=SmartHealth(False, 42.0, 14700),
            attributes=[
                SmartAttribute(
                    5,
                    "reallocated-sector-count",
                    100,
                    100,
                    36,
                    "0 sectors",
                    "ok",
                )
            ],
            kind="ata",
        )
        dialog = SmartDetailDialog(None, "Games drive", report)
        assert dialog.table.rowCount() == 1
        assert "Passing" in dialog.summary.text()
        dialog.close()

    def test_smart_detail_empty_state(self, app):
        dialog = SmartDetailDialog(None, "USB stick", None)
        assert "not reported" in dialog.summary.text()
        dialog.close()


class TestCliFlags:
    def test_benchmark_history_flag(self, tmp_path, monkeypatch, capsys):
        from omadisk.cli import Cli

        path = tmp_path / "history.json"
        BenchmarkHistory(path).record("/dev/sda1", "Games", 125.0, 2048)
        monkeypatch.setattr(
            BenchmarkHistory, "default_path", staticmethod(lambda: path)
        )
        assert Cli.run(["benchmark", "--history"]) == 0
        out = capsys.readouterr().out
        assert "125 MB/s" in out
        assert "Games" in out

    def test_benchmark_without_device_refuses(self, capsys):
        from omadisk.cli import Cli

        assert Cli.run(["benchmark"]) == 1
        assert "--history" in capsys.readouterr().err

    def test_benchmark_history_subcommand_same_output(
        self, tmp_path, monkeypatch, capsys
    ):
        from omadisk.cli import Cli

        path = tmp_path / "history.json"
        BenchmarkHistory(path).record("/dev/sda1", "Games", 125.0, 2048)
        monkeypatch.setattr(
            BenchmarkHistory, "default_path", staticmethod(lambda: path)
        )
        assert Cli.run(["benchmark", "history"]) == 0
        subcommand_out = capsys.readouterr().out
        assert Cli.run(["benchmark", "--history"]) == 0
        flag_out = capsys.readouterr().out
        assert subcommand_out == flag_out
        assert "125 MB/s" in subcommand_out

    def test_benchmark_history_both_forms_with_device(
        self, tmp_path, monkeypatch, capsys
    ):
        from omadisk.cli import Cli
        from omadisk.drives import Partition

        path = tmp_path / "history.json"
        BenchmarkHistory(path).record("/dev/sda1", "Games", 125.0, 2048)
        BenchmarkHistory(path).record("/dev/nvme0n1p2", "Linux", 900.0, 2048)
        monkeypatch.setattr(
            BenchmarkHistory, "default_path", staticmethod(lambda: path)
        )
        part = Partition(
            name="sda1",
            size="1.8T",
            fstype="ext4",
            mountpoint="/mnt/games",
            path="/dev/sda1",
            label="Games",
        )
        monkeypatch.setattr(Cli, "_find", classmethod(lambda cls, device: (None, part)))
        assert Cli.run(["benchmark", "history", "sda1"]) == 0
        subcommand_out = capsys.readouterr().out
        assert Cli.run(["benchmark", "--history", "sda1"]) == 0
        flag_out = capsys.readouterr().out
        assert subcommand_out == flag_out
        assert "125 MB/s" in subcommand_out
        assert "900 MB/s" not in subcommand_out

    def test_benchmark_help_shows_both_history_forms(self, capsys):
        from omadisk.cli import Cli

        with pytest.raises(SystemExit) as exit_info:
            Cli.run(["benchmark", "--help"])
        assert exit_info.value.code == 0
        out = capsys.readouterr().out
        assert "benchmark history [device]" in out
        assert "benchmark --history [device]" in out
