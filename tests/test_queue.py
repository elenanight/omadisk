import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from omadisk.operations import OperationsStrip
from omadisk.runner import ActionRunner


def test_jobs_stack_in_order(monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(
        "omadisk.helper.HelperSession",
        lambda: type("S", (), {"close": lambda self: None})(),
    )
    monkeypatch.setattr(
        "omadisk.privileged.PrivilegedOps.cleanup_fstab",
        classmethod(lambda cls, uuids: None),
    )
    strip = OperationsStrip()
    runner = ActionRunner(strip, lambda m: None, lambda m: None)
    ran = []
    runner._enqueue("first", lambda: ran.append("first"))
    runner._enqueue("second", lambda: ran.append("second"))
    runner._enqueue("third", lambda: ran.append("third"))
    assert ran == []
    assert strip.start_button.isEnabled()
    assert "3 waiting" in strip.queue_label.text()
    runner.start_queue()
    assert ran == ["first"]  # cleanup auto-job ran before it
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


def test_helper_session_many_plans_one_process(monkeypatch):
    import io
    import json
    import subprocess

    from omadisk.helper import HelperSession

    class FakeProcess:
        def __init__(self):
            self.args = ["pkexec", "helper"]
            self.stderr = io.StringIO("")
            self.stdin = io.StringIO()
            self.stdout = iter(
                [
                    json.dumps({"step": "A", "ok": True, "message": "done a"})
                    + chr(10),
                    json.dumps({"done": True}) + chr(10),
                    json.dumps({"step": "B", "ok": True, "message": "done b"})
                    + chr(10),
                    json.dumps({"done": True}) + chr(10),
                ]
            )

        def poll(self):
            return None

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: FakeProcess())
    session = HelperSession()
    assert session.run_plan({"steps": []}).returncode == 0
    assert session.run_plan({"steps": []}).returncode == 0
    session.close()
    assert HelperSession.active() is None
