import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from omadisk.operations import OperationsStrip
from omadisk.runner import ActionRunner


def test_jobs_stack_in_order():
    QApplication.instance() or QApplication([])
    strip = OperationsStrip()
    runner = ActionRunner(strip, lambda m: None, lambda m: None)
    ran = []
    runner._enqueue("first", lambda: ran.append("first"))
    runner._enqueue("second", lambda: ran.append("second"))
    runner._enqueue("third", lambda: ran.append("third"))
    assert ran == []
    assert strip.start_button.isEnabled()
    assert "first" in strip.queue_label.text()
    runner.start_queue()
    assert ran == ["first"]
    assert not strip.start_button.isEnabled()
    runner._job_finished()
    assert ran == ["first", "second"]
    runner._job_finished()
    assert ran == ["first", "second", "third"]
    runner._job_finished()
    assert runner._busy is False
    assert strip.queue_label.text() == ""


def test_polkit_policy_keeps_authorization():
    import xml.etree.ElementTree as ET
    from pathlib import Path

    root = ET.parse(
        Path(__file__).parent.parent / "packaging/org.omadisk.policy"
    ).getroot()
    action = root.find("action")
    assert action.get("id") == "org.omadisk.run-queue"
    assert action.find("defaults/allow_active").text == "auth_admin_keep"
