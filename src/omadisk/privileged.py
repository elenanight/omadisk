from omadisk.helper import HelperSession, run_privileged


class PrivilegedOps:
    """Every privileged action, one door.

    Actions build a named-step plan and send it through the active
    HelperSession — one authorization per queue run. Outside a queue
    run, run_privileged falls back to a one-shot pkexec.
    """

    @staticmethod
    def run_plan(steps: list[dict], on_step=None):
        return run_privileged({"steps": steps}, on_step=on_step)

    @classmethod
    def resize_filesystem(cls, device: str, fstype: str, size_bytes: int):
        return cls.run_plan(
            [
                {
                    "name": "Resize filesystem",
                    "action": "resize_filesystem",
                    "device": device,
                    "fstype": fstype,
                    "size_bytes": size_bytes,
                }
            ]
        )

    @classmethod
    def mount(cls, device: str, mountpoint: str):
        return cls.run_plan(
            [
                {
                    "name": "Mount",
                    "action": "mount_device",
                    "device": device,
                    "mountpoint": mountpoint,
                }
            ]
        )

    @classmethod
    def unmount(cls, mountpoint: str):
        return cls.run_plan(
            [
                {
                    "name": "Unmount",
                    "action": "unmount_device",
                    "mountpoint": mountpoint,
                }
            ]
        )

    @staticmethod
    def session_active() -> bool:
        return HelperSession.active() is not None
