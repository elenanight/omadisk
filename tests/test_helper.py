import io
import json

from omadisk.helper import PrivilegedHelper


class TestHelper:
    def test_unknown_action_refused(self, monkeypatch, capsys):
        plan = {"steps": [{"name": "Nope", "action": "rm_rf"}]}
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(plan)))
        assert PrivilegedHelper.run() == 1
        report = json.loads(capsys.readouterr().out)
        assert report == {
            "step": "Nope",
            "ok": False,
            "message": "Unknown action rm_rf.",
        }


class TestUnmountDrive:
    def test_unmounts_and_remembers(self, monkeypatch):
        calls = []
        monkeypatch.setattr(
            PrivilegedHelper, "_command",
            classmethod(lambda cls, args, stdin=None: calls.append(args) or (True, "")),
        )
        state = {}
        ok, _ = PrivilegedHelper._do_unmount_drive(
            {"mounts": [{"device": "/dev/sdb1", "mountpoint": "/run/media/elena/test"}]},
            state,
        )
        assert ok
        assert calls == [["umount", "/run/media/elena/test"]]
        assert state["restore_mounts"][0]["device"] == "/dev/sdb1"

    def test_system_mount_refused(self):
        ok, message = PrivilegedHelper._do_unmount_drive(
            {"mounts": [{"device": "/dev/nvme0n1p2", "mountpoint": "/"}]}, {}
        )
        assert not ok
        assert "system mount" in message
