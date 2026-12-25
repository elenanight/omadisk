from omadisk.helper import PrivilegedHelper
from omadisk.privileged import PrivilegedOps


class TestPrivilegedOpsPlans:
    def test_resize_plan_shape(self, monkeypatch):
        sent = {}
        monkeypatch.setattr(
            "omadisk.privileged.run_privileged",
            lambda plan, on_step=None: sent.update(plan) or plan,
        )
        PrivilegedOps.resize_filesystem("/dev/sda2", "ext4", 7 * 1024**3)
        step = sent["steps"][0]
        assert step["action"] == "resize_filesystem"
        assert step["device"] == "/dev/sda2"

    def test_mount_unmount_plans(self, monkeypatch):
        plans = []
        monkeypatch.setattr(
            "omadisk.privileged.run_privileged",
            lambda plan, on_step=None: plans.append(plan),
        )
        PrivilegedOps.mount("/dev/sda2", "/mnt/dev")
        PrivilegedOps.unmount("/mnt/dev")
        assert plans[0]["steps"][0]["action"] == "mount_device"
        assert plans[1]["steps"][0]["action"] == "unmount_device"


class TestHelperActions:
    def test_system_mount_refused(self):
        ok, message = PrivilegedHelper._do_unmount_device({"mountpoint": "/"}, {})
        assert not ok and "system" in message

    def test_resize_runs_check_then_resize(self, monkeypatch):
        calls = []
        checks = []
        monkeypatch.setattr(
            PrivilegedHelper,
            "_command",
            classmethod(lambda cls, args, stdin=None: calls.append(args) or (True, "")),
        )
        monkeypatch.setattr(
            PrivilegedHelper,
            "_command_rc",
            classmethod(
                lambda cls, args, stdin=None: checks.append(args) or (0, "clean")
            ),
        )
        ok, _ = PrivilegedHelper._do_resize_filesystem(
            {"device": "/dev/sda2", "fstype": "ext4", "size_bytes": 7 * 1024**3}, {}
        )
        assert ok
        assert "e2fsck" in [c[0] for c in checks]
        assert calls[-1][0] == "resize2fs"

    def test_resize_refuses_non_ext4(self):
        ok, message = PrivilegedHelper._do_resize_filesystem(
            {"device": "/dev/sdb2", "fstype": "xfs", "size_bytes": 1}, {}
        )
        assert not ok and "ext4" in message


