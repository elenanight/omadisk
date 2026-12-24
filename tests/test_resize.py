import os
import subprocess

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from omadisk.drives import Partition
from omadisk.resize import ResizeWorker


def test_offline_ext4_repairs_before_resize(monkeypatch):
    QApplication.instance() or QApplication([])
    part = Partition(
        name="sda1",
        size="1.8T",
        fstype="ext4",
        mountpoint=None,
        label="Games",
        parent_name="sda",
        number=1,
        path="/dev/sda1",
    )
    calls = []

    def fake_run(args, **kw):
        calls.append(args[6])  # busctl method
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr("omadisk.resize.subprocess.run", fake_run)
    worker = ResizeWorker(part, 1700.0, offline=True)
    messages = []
    worker.finished_ok.connect(messages.append)
    worker.failed.connect(messages.append)
    worker.run()
    assert calls[0] == "Repair"
    assert "Resize" in calls
    assert messages and "resized" in messages[0]
