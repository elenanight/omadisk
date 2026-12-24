import subprocess
from dataclasses import dataclass
from typing import ClassVar

from omadisk.drives import Drive, Partition


class LabelGuard:
    """Decides whether a partition's label may change."""

    MAX_LENGTHS: ClassVar[dict[str, int]] = {
        "ext4": 16,
        "btrfs": 256,
        "exfat": 15,
        "vfat": 11,
        "ntfs": 32,
        "xfs": 12,
    }

    def rename_refusal(self, part: Partition, new_label: str) -> str | None:
        if part.fstype not in self.MAX_LENGTHS:
            return f"{part.fstype or 'This filesystem'} labels cannot be renamed here."
        if not new_label.strip():
            return "A label cannot be empty."
        limit = self.MAX_LENGTHS[part.fstype]
        if len(new_label) > limit:
            return f"{part.fstype} labels hold at most {limit} characters."
        mountpoints = part.mountpoints or ([part.mountpoint] if part.mountpoint else [])
        if mountpoints and part.fstype in ("exfat", "vfat"):
            return "Unmount it before renaming — FAT labels change offline."
        return None


class ResizeGuard:
    """Decides whether a partition may resize, and which direction."""

    def resize_refusal(self, part: Partition, new_size_gib: float) -> str | None:
        if part.fstype == "crypto_LUKS":
            return "Resize the unlocked volume inside, not the container."
        if part.fstype not in ("btrfs", "ext4", "xfs", "exfat", "vfat", "ntfs"):
            return f"{part.fstype or 'This filesystem'} cannot be resized here."
        mountpoints = part.mountpoints or ([part.mountpoint] if part.mountpoint else [])
        current_gib = self._size_gib(part.size)
        shrinking = new_size_gib < current_gib
        if part.free and new_size_gib < self.minimum_gib(part):
            return (
                f"Too small. Used space plus a 15% safety buffer "
                f"needs at least {self.minimum_gib(part):.1f} GiB."
            )
        if shrinking and part.fstype == "xfs":
            return "xfs can grow but never shrink."
        if shrinking and part.fstype in ("ntfs", "vfat", "exfat"):
            return (
                f"{part.fstype} shrink is not safe here yet — "
                "the filesystem must shrink before its partition, "
                "and that tool is not wired up."
            )
        if mountpoints and part.fstype in ("exfat", "vfat", "ntfs"):
            return "Unmount it before resizing — this filesystem resizes offline."
        if mountpoints and shrinking and part.fstype == "ext4":
            return "ext4 shrinks only while unmounted. Unmount it first."
        return None

    def _size_gib(self, size: str) -> float:
        units = {"K": 1 / 1024**2, "M": 1 / 1024, "G": 1.0, "T": 1024.0}
        return float(size[:-1]) * units.get(size[-1], 1.0)

    def minimum_gib(self, part: Partition, buffer_percent: int = 15) -> float:
        used = self._size_gib(part.size) - self._size_gib(part.free or "0G")
        return used * (1 + buffer_percent / 100)


class DriveGuard:
    """Decides whether a whole drive may eject or power off."""

    def eject_refusal(self, drive: Drive) -> str | None:
        if not drive.removable:
            return "This is an internal drive. It stays."
        for part in drive.partitions:
            refusal = self._partition_refusal(part)
            if refusal is not None:
                return refusal
        return None

    def _partition_refusal(self, part: Partition) -> str | None:
        mountpoints = part.mountpoints or ([part.mountpoint] if part.mountpoint else [])
        if any(m in MountGuard.SYSTEM_MOUNTPOINTS for m in mountpoints):
            return "This drive holds part of the running system."
        if mountpoints:
            return (
                f"/dev/{part.name} is still mounted at {mountpoints[0]}. "
                "Unmount it before ejecting."
            )
        for child in part.children:
            refusal = self._partition_refusal(child)
            if refusal is not None:
                return refusal
        return None


class MountGuard:
    """Decides whether a partition may mount or unmount, in plain words."""

    SYSTEM_MOUNTPOINTS: ClassVar[frozenset[str]] = frozenset(
        {"/", "/boot", "/boot/efi"}
    )

    def __init__(self, fstab_path: str = "/etc/fstab") -> None:
        self.fstab = self._read_fstab(fstab_path)

    def _read_fstab(self, path: str) -> dict[str, str]:
        entries: dict[str, str] = {}
        try:
            with open(path) as handle:
                for line in handle:
                    fields = line.split()
                    if len(fields) < 2 or line.lstrip().startswith("#"):
                        continue
                    source, mountpoint = fields[0], fields[1]
                    if source.startswith("UUID="):
                        entries[source.removeprefix("UUID=")] = mountpoint
                    elif source.startswith("/dev/"):
                        entries[source.removeprefix("/dev/")] = mountpoint
        except OSError:
            pass
        return entries

    def fstab_mountpoint(self, part: Partition) -> str | None:
        if part.uuid and part.uuid in self.fstab:
            return self.fstab[part.uuid]
        return self.fstab.get(part.name)

    def unmount_refusal(self, part: Partition) -> str | None:
        if part.mountpoint is None:
            return "This partition is not mounted."
        mountpoints = part.mountpoints or [part.mountpoint]
        for mountpoint in mountpoints:
            if mountpoint in self.SYSTEM_MOUNTPOINTS:
                return (
                    f"{mountpoint} is part of the running system. "
                    "It cannot unmount while Omarchy is running."
                )
        return None

    def mount_refusal(self, part: Partition) -> str | None:
        if part.mountpoint is not None:
            return f"Already mounted at {part.mountpoint}."
        if part.fstype == "crypto_LUKS":
            return "This is an encrypted volume. Unlock it first, then mount."
        if part.fstype in (None, "swap"):
            return "There is no filesystem here to mount."
        return None

    def free_mount_name(self, wanted: str, drives: list | None = None) -> str:
        """First free variant: /mnt/projects, then projects1, projects2…"""
        if self.mount_name_refusal(wanted, drives) is None:
            return wanted
        for number in range(1, 100):
            candidate = f"{wanted}{number}"
            if self.mount_name_refusal(candidate, drives) is None:
                return candidate
        return wanted

    def mount_name_refusal(
        self, new: str, drives: list | None = None, except_uuid: str | None = None
    ) -> str | None:
        """Is this mount point name free — fstab and live mounts both."""
        if not new.startswith("/"):
            return "A mount point is a full path, like /mnt/games."
        if any(char.isspace() for char in new):
            return "Mount points with spaces are not supported yet."
        if new in self.SYSTEM_MOUNTPOINTS or new in ("/home", "/usr", "/var", "/etc"):
            return f"{new} is part of the running system. Pick another name."
        for uuid, mountpoint in self.fstab.items():
            if mountpoint == new and uuid != except_uuid:
                return f"{new} is already used in fstab by another drive."
        for drive in drives or []:
            for part in drive.partitions:
                for mountpoint in part.mountpoints or []:
                    if mountpoint == new and part.uuid != except_uuid:
                        return (
                            f"{new} is already used — "
                            f"{part.label or part.name} is mounted there."
                        )
                for child in part.children:
                    if new in (child.mountpoints or []) and child.uuid != except_uuid:
                        return f"{new} is already used by {child.label or child.name}."
        return None

    def mountpoint_refusal(self, part: Partition, new: str) -> str | None:
        if part.fstype in (None, "swap", "crypto_LUKS"):
            return "There is no filesystem here to name a mount point for."
        if not new.startswith("/"):
            return "A mount point is a full path, like /mnt/games."
        if any(char.isspace() for char in new):
            return "Mount points with spaces are not supported yet."
        if new in self.SYSTEM_MOUNTPOINTS or new in ("/home", "/usr", "/var", "/etc"):
            return f"{new} is part of the running system. Pick another name."
        current = self.fstab_mountpoint(part) or part.mountpoint
        if new == current:
            return f"It already mounts at {new}."
        return self.mount_name_refusal(new, except_uuid=part.uuid)

    def lock_refusal(self, part: Partition) -> str | None:
        if part.fstype != "crypto_LUKS":
            return "This partition is not encrypted."
        if not part.children:
            return "Already locked."
        for child in part.children:
            mountpoints = child.mountpoints or (
                [child.mountpoint] if child.mountpoint else []
            )
            if any(m in self.SYSTEM_MOUNTPOINTS for m in mountpoints):
                return (
                    "The unlocked volume holds the running system. "
                    "It cannot lock while Omarchy is running."
                )
            if mountpoints:
                return (
                    f"The unlocked volume is mounted at {mountpoints[0]}. "
                    "Unmount it before locking."
                )
        return None


@dataclass
class MountResult:
    ok: bool
    message: str


class MountManager:
    """Runs mount/unmount through udisks2 and translates its answers."""

    def run(self, part: Partition, action: str) -> MountResult:
        from omadisk.privileged import PrivilegedOps

        if PrivilegedOps.session_active():
            mountpoint = MountGuard().fstab_mountpoint(part) or part.mountpoint
            if action == "mount" and mountpoint:
                result = PrivilegedOps.mount(f"/dev/{part.name}", mountpoint)
            elif action == "unmount" and mountpoint:
                result = PrivilegedOps.unmount(mountpoint)
            else:
                result = None
            if result is not None:
                import json as _json

                message = ""
                for line in result.stdout.splitlines():
                    try:
                        message = _json.loads(line)["message"]
                    except ValueError, KeyError:
                        continue
                return MountResult(result.returncode == 0, message or "Done.")
        fstab_mount = MountGuard().fstab_mountpoint(part)
        if fstab_mount is not None:
            command = "mount" if action == "mount" else "umount"
            result = subprocess.run(
                ["pkexec", command, fstab_mount],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode == 0:
                verb = "Mounted" if action == "mount" else "Unmounted"
                return MountResult(True, f"{verb} {fstab_mount} (fstab).")
            return MountResult(False, (result.stderr or result.stdout).strip())
        result = subprocess.run(
            ["udisksctl", action, "-b", f"/dev/{part.name}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            verb = "Mounted" if action == "mount" else "Unmounted"
            return MountResult(True, f"{verb} /dev/{part.name}.")
        return MountResult(False, self._translate(result.stderr))

    def _translate(self, stderr: str) -> str:
        text = stderr.strip()
        if "DeviceBusy" in text or "target is busy" in text:
            return (
                "Something is still using this partition — "
                "open files or a running program. Close them and try again."
            )
        if "NotAuthorized" in text or "authentication" in text.lower():
            return "Administrator approval was not given, so the mount did not happen."
        if "AlreadyMounted" in text:
            return "This partition is already mounted."
        if "NotMounted" in text:
            return "This partition is not mounted."
        return text or "udisks2 refused, without saying why."


class MoveGuard:
    """Decides whether a partition may move."""

    def move_refusal(self, part: Partition, shift_mib: int) -> str | None:
        mountpoints = part.mountpoints or ([part.mountpoint] if part.mountpoint else [])
        if any(m in MountGuard.SYSTEM_MOUNTPOINTS for m in mountpoints):
            return "This partition holds the running system. It cannot move."
        if part.fstype == "crypto_LUKS" and part.children:
            return "Lock it before moving the encrypted container."
        if (
            part.parent_name is None
            or part.number is None
            or part.start_sectors is None
        ):
            return "This is not a partition on a disk, so it cannot move."
        if shift_mib == 0:
            return "Choose how far to move it."
        if part.start_sectors + shift_mib * 2048 < 2048:
            return "That would move it into the partition table."
        return None


class FormatGuard:
    """Decides whether a partition may be formatted."""

    FILESYSTEMS: ClassVar[tuple[str, ...]] = (
        "ext4",
        "btrfs",
        "xfs",
        "exfat",
        "vfat",
        "ntfs",
    )

    def format_refusal(self, part: Partition, fstype: str) -> str | None:
        mountpoints = part.mountpoints or ([part.mountpoint] if part.mountpoint else [])
        if mountpoints:
            return "Unmount it before formatting."
        if part.fstype == "crypto_LUKS" and part.children:
            return "Lock it before formatting the encrypted container."
        if fstype not in self.FILESYSTEMS:
            return f"{fstype} cannot be created here."
        return None


class DeleteGuard:
    """Decides whether a partition may be deleted."""

    def delete_refusal(self, part: Partition) -> str | None:
        mountpoints = part.mountpoints or ([part.mountpoint] if part.mountpoint else [])
        system = [m for m in mountpoints if m in MountGuard.SYSTEM_MOUNTPOINTS]
        if system:
            return (
                f"{system[0]} is part of the running system. "
                "It cannot be deleted while Omarchy is running."
            )
        if part.fstype == "crypto_LUKS" and part.children:
            child_mounts = [m for child in part.children for m in child.mountpoints]
            if any(m in MountGuard.SYSTEM_MOUNTPOINTS for m in child_mounts):
                return (
                    "The unlocked volume holds the running system. "
                    "It cannot be deleted while Omarchy is running."
                )
            return "Lock it before deleting the encrypted container."
        if part.parent_name is None or part.number is None:
            return "This volume lives inside another partition. Delete the container instead."
        return None
