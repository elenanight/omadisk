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

    @classmethod
    def resize_partition(cls, drive: str, number: int, size_bytes: int):
        return cls.run_plan(
            [
                {
                    "name": "Resize partition",
                    "action": "resize_partition",
                    "drive": drive,
                    "number": number,
                    "size_bytes": size_bytes,
                }
            ]
        )

    @classmethod
    def delete_partition(cls, drive: str, number: int, uuid: str = ""):
        return cls.run_plan(
            [
                {
                    "name": "Delete partition",
                    "action": "delete_partition",
                    "drive": drive,
                    "number": number,
                    "uuid": uuid,
                }
            ]
        )

    @classmethod
    def cleanup_fstab(cls, known_uuids: list[str]):
        return cls.run_plan(
            [
                {
                    "name": "Clean stale fstab entries",
                    "action": "cleanup_fstab",
                    "known_uuids": known_uuids,
                }
            ]
        )

    @classmethod
    def format_partition(cls, device: str, fstype: str, label: str = ""):
        return cls.run_plan(
            [
                {
                    "name": "Format partition",
                    "action": "format_partition",
                    "device": device,
                    "fstype": fstype,
                    "label": label,
                }
            ]
        )

    @classmethod
    def eject_drive(cls, drive: str):
        return cls.run_plan(
            [
                {
                    "name": "Eject drive",
                    "action": "eject_drive",
                    "drive": drive,
                }
            ]
        )

    @classmethod
    def set_label(cls, device: str, fstype: str, label: str):
        return cls.run_plan(
            [
                {
                    "name": "Set label",
                    "action": "set_label",
                    "device": device,
                    "fstype": fstype,
                    "label": label,
                }
            ]
        )

    @staticmethod
    def session_active() -> bool:
        return HelperSession.active() is not None
