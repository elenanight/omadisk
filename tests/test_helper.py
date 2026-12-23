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


class TestPlanStream:
    def test_each_step_waits_for_its_own_report(self, monkeypatch):
        import time

        from omadisk import helper

        def fake_run(plan, on_step=None):
            for step in plan["steps"]:
                time.sleep(0.05)
                on_step({"step": step["name"], "ok": True, "message": step["name"]})
            return helper.subprocess.CompletedProcess([], 0, stdout="", stderr="")

        monkeypatch.setattr(helper, "run_privileged", fake_run)
        stream = helper.PlanStream([{"name": "One"}, {"name": "Two"}])
        started = time.monotonic()
        assert stream.wait_step("One") == (True, "One")
        first = time.monotonic() - started
        assert stream.wait_step("Two") == (True, "Two")
        assert first < 0.09  # step one returned before step two finished


class TestChangeMountpoint:
    def test_rewrite_existing_fstab_line(self):
        text = "UUID=abc /mnt/games ext4 defaults,nofail 0 2\nUUID=xyz /mnt/dev ext4 defaults 0 2\n"
        out = PrivilegedHelper.rewrite_fstab(text, "abc", "/dev/sdb1", "/mnt/games3", "ext4")
        assert "UUID=abc /mnt/games3 ext4 defaults,nofail 0 2" in out
        assert "/mnt/dev" in out

    def test_adds_line_when_missing(self):
        out = PrivilegedHelper.rewrite_fstab("", "abc", "/dev/sdb1", "/mnt/games", "ext4")
        assert out.startswith("UUID=abc /mnt/games ext4")


class TestMovePartition:
    def test_unmounts_moves_with_force_and_restores(self, monkeypatch):
        import subprocess as sp

        order = []
        monkeypatch.setattr(PrivilegedHelper, "_drive_mounts", classmethod(lambda cls, drive: []))
        monkeypatch.setattr(
            PrivilegedHelper, "_do_unmount_drive",
            classmethod(lambda cls, step, state: order.append("unmount") or (True, "")),
        )
        monkeypatch.setattr(
            PrivilegedHelper, "_restore_mounts",
            classmethod(lambda cls, state: order.append("restore") or (True, "back")),
        )
        monkeypatch.setattr(
            PrivilegedHelper, "_command",
            classmethod(lambda cls, args, stdin=None: (True, "")),
        )
        seen = {}
        def fake_run(args, **kwargs):
            seen["args"] = args
            seen["input"] = kwargs.get("input")
            order.append("sfdisk")
            return sp.CompletedProcess(args, 0, "", "")
        monkeypatch.setattr("omadisk.helper.subprocess.run", fake_run)
        ok, _message = PrivilegedHelper._do_move_partition(
            {"drive": "sdb", "number": 2, "new_start": 409600}, {}
        )
        assert ok
        assert order == ["unmount", "sfdisk", "restore"]
        assert "--force" in seen["args"] and "--move-data" in seen["args"]
        assert seen["input"] == "409600,\n"

    def test_failed_move_still_restores_mounts(self, monkeypatch):
        import subprocess as sp

        monkeypatch.setattr(
            PrivilegedHelper, "_do_unmount_drive",
            classmethod(lambda cls, step, state: (True, "")),
        )
        restored = []
        monkeypatch.setattr(PrivilegedHelper, "_drive_mounts", classmethod(lambda cls, drive: []))
        monkeypatch.setattr(
            PrivilegedHelper, "_restore_mounts",
            classmethod(lambda cls, state: restored.append(True) or (True, "back")),
        )
        monkeypatch.setattr(
            PrivilegedHelper, "_command",
            classmethod(lambda cls, args, stdin=None: (True, "")),
        )
        monkeypatch.setattr(
            "omadisk.helper.subprocess.run",
            lambda args, **kw: sp.CompletedProcess(args, 1, "", "sfdisk: nope"),
        )
        ok, message = PrivilegedHelper._do_move_partition(
            {"drive": "sdb", "number": 2, "new_start": 409600}, {}
        )
        assert not ok and restored and "nope" in message


class TestDriveMounts:
    def test_discovers_mounted_partitions(self, monkeypatch):
        import subprocess as sp
        payload = "{\"blockdevices\":[{\"name\":\"sdb\",\"mountpoints\":[null],\"children\":[{\"name\":\"sdb1\",\"mountpoints\":[\"/run/media/elena/Projects\"]},{\"name\":\"sdb2\",\"mountpoints\":[\"/mnt/games3\"]}]}]}"
        monkeypatch.setattr(
            "omadisk.helper.subprocess.run",
            lambda args, **kw: sp.CompletedProcess(args, 0, payload, ""),
        )
        assert PrivilegedHelper._drive_mounts("sdb") == [
            {"device": "/dev/sdb1", "mountpoint": "/run/media/elena/Projects"},
            {"device": "/dev/sdb2", "mountpoint": "/mnt/games3"},
        ]
