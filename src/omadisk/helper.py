import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import ClassVar


class PrivilegedHelper:
    """Runs a plotted wizard plan as root, authorized once.

    The GUI plots every step and shows it before anything runs.
    This helper receives that exact plan as JSON on stdin, executes
    it in order, and reports each step as a JSON line. It accepts
    only the named actions below — never arbitrary commands.
    """

    FILESYSTEMS: ClassVar[dict[str, list[str]]] = {
        "ext4": ["mkfs.ext4", "-F", "-L"],
        "btrfs": ["mkfs.btrfs", "-f", "-L"],
        "xfs": ["mkfs.xfs", "-f", "-L"],
        "exfat": ["mkfs.exfat", "-n"],
        "vfat": ["mkfs.vfat", "-n"],
        "ntfs": ["mkfs.ntfs", "-F", "-L"],
    }

    @classmethod
    def run(cls) -> int:
        if "--session" in sys.argv:
            return cls.run_session()
        plan = json.load(sys.stdin)
        return cls.run_plan(plan)

    @classmethod
    def run_session(cls) -> int:
        """One authorization, many plans: read plan lines until EOF.

        Each plan reports its steps, then a {"done": ok} marker.
        The session ends when stdin closes or after 15 idle minutes.
        """
        import select

        while True:
            ready, _, _ = select.select([sys.stdin], [], [], 900)
            if not ready:
                return 0
            line = sys.stdin.readline()
            if not line:
                return 0
            try:
                plan = json.loads(line)
            except json.JSONDecodeError:
                print(json.dumps({"done": False}), flush=True)
                continue
            ok = cls.run_plan(plan) == 0
            print(json.dumps({"done": ok}), flush=True)

    @classmethod
    def run_plan(cls, plan: dict) -> int:
        state: dict[str, str] = {}
        for step in plan["steps"]:
            action = step["action"]
            handler = getattr(cls, f"_do_{action}", None)
            if handler is None:
                cls._report(step["name"], False, f"Unknown action {action}.")
                return 1
            ok, message = handler(step, state)
            if not ok and state.get("restore_mounts"):
                restored, restore_message = cls._restore_mounts(state)
                if restored:
                    message = f"{message} Existing partitions mounted back."
                else:
                    message = f"{message} {restore_message}"
            cls._report(step["name"], ok, message)
            if not ok:
                return 1
        return 0

    @staticmethod
    def _report(name: str, ok: bool, message: str) -> None:
        print(json.dumps({"step": name, "ok": ok, "message": message}), flush=True)

    @staticmethod
    def _command(args: list[str], stdin: str | None = None) -> tuple[bool, str]:
        try:
            result = subprocess.run(
                args, input=stdin, capture_output=True, text=True, check=False
            )
        except FileNotFoundError:
            return False, f"{args[0]} is not installed on this system."
        output = (result.stderr or result.stdout).strip()
        return result.returncode == 0, output

    SYSTEM_MOUNTPOINTS: ClassVar[frozenset[str]] = frozenset(
        {"/", "/boot", "/boot/efi", "/home", "/usr", "/var", "/etc"}
    )

    @classmethod
    def _do_unmount_drive(cls, step: dict, state: dict) -> tuple[bool, str]:
        mounts = step.get("mounts", [])
        for mount in mounts:
            if mount["mountpoint"] in cls.SYSTEM_MOUNTPOINTS:
                return False, (
                    f"{mount['device']} is mounted at {mount['mountpoint']}, "
                    "a system mount. Refusing to unmount it."
                )
        state["restore_mounts"] = list(mounts)
        for mount in mounts:
            ok, output = cls._command(["umount", mount["mountpoint"]])
            if not ok:
                return False, (
                    f"Could not unmount {mount['device']} from "
                    f"{mount['mountpoint']}. Close anything using it, "
                    f"then try again. {output}"
                ).strip()
        if not mounts:
            return True, "Nothing on the drive was mounted."
        names = ", ".join(mount["device"] for mount in mounts)
        return True, f"Unmounted {names} so the partition table can change."

    @classmethod
    def _restore_mounts(cls, state: dict) -> tuple[bool, str]:
        mounts = state.pop("restore_mounts", [])
        for mount in mounts:
            device, mountpoint = mount["device"], mount["mountpoint"]
            current = subprocess.run(
                ["findmnt", "-rn", "-o", "TARGET", "--source", device],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.splitlines()
            if mountpoint in current:
                continue
            Path(mountpoint).mkdir(parents=True, exist_ok=True)
            ok, output = cls._command(["mount", device, mountpoint])
            if not ok:
                return False, (
                    f"Could not mount {device} back at {mountpoint}. {output}"
                ).strip()
        return True, "Existing partitions mounted back."

    @classmethod
    def _do_remount_drive(cls, step: dict, state: dict) -> tuple[bool, str]:
        if not state.get("restore_mounts"):
            return True, "Nothing needed mounting back."
        return cls._restore_mounts(state)

    @classmethod
    def _do_initialize_gpt(cls, step: dict, state: dict) -> tuple[bool, str]:
        drive = step["drive"]
        ok, output = cls._command(
            ["sfdisk", "--label", "gpt", f"/dev/{drive}"],
            stdin="label: gpt\n",
        )
        return ok, output or f"Initialized /dev/{drive} with a GPT table."

    @classmethod
    def _do_create_partition(cls, step: dict, state: dict) -> tuple[bool, str]:
        drive = step["drive"]
        start = int(step["offset_bytes"]) // 512
        size = int(step["size_bytes"]) // 512
        part_type = (
            "0FC63DAF-8483-4772-8E79-3D69D8477DE4"
            if step.get("table_type") == "gpt"
            else "83"
        )
        name = step["label"] if step.get("table_type") == "gpt" else ""
        line = f"start={start}, size={size}, type={part_type}"
        if name:
            line += f', name="{name}"'
        ok, output = cls._command(
            ["sfdisk", "--append", f"/dev/{drive}"], stdin=line + "\n"
        )
        if not ok:
            return False, output
        cls._command(["partprobe", f"/dev/{drive}"])
        cls._command(["udevadm", "settle", "--timeout=10"])
        device = cls._partition_at(drive, start)
        if not device:
            return False, "Partition created but its device did not appear."
        state["device"] = device
        # Automount may grab the fresh partition before mkfs runs.
        cls._command(["umount", device])
        cls._command(["wipefs", "-a", device])
        mkfs = cls.FILESYSTEMS.get(step["fstype"])
        if mkfs is None:
            return False, f"Unknown filesystem {step['fstype']}."
        ok, output = cls._command([*mkfs, step["label"], device])
        if not ok:
            return False, output
        cls._command(["udevadm", "settle", "--timeout=10"])
        uuid = subprocess.run(
            ["blkid", "-s", "UUID", "-o", "value", device],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        state["uuid"] = uuid
        return True, (f"Created {device}, {step['fstype']} labeled {step['label']}.")

    @staticmethod
    def _partition_at(drive: str, start_sectors: int) -> str:
        for _ in range(20):
            result = subprocess.run(
                [
                    "lsblk",
                    "--json",
                    "-o",
                    "NAME,START,TYPE",
                    f"/dev/{drive}",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            try:
                disk = json.loads(result.stdout)["blockdevices"][0]
            except json.JSONDecodeError, KeyError, IndexError:
                disk = {}
            for child in disk.get("children", []):
                if child.get("type") == "part" and child.get("start") == start_sectors:
                    return f"/dev/{child['name']}"
            time.sleep(0.25)
        return ""

    @classmethod
    def _do_build_virtual(cls, step: dict, state: dict) -> tuple[bool, str]:
        path = step["path"]
        cls._command(["modprobe", "nbd", "max_part=8"])
        device = None
        for index in range(16):
            candidate = f"/dev/nbd{index}"
            if not Path(candidate).exists():
                continue
            size = Path(f"/sys/block/nbd{index}/size")
            if size.exists() and size.read_text().strip() == "0":
                device = candidate
                break
        if device is None:
            return False, "No free nbd device for the virtual disk."
        ok, message = cls._command(
            ["qemu-nbd", "--connect", device, "--format=qcow2", path]
        )
        if not ok:
            return False, message
        cls._command(["udevadm", "settle"])
        name = device.removeprefix("/dev/")
        ok, message = cls._do_initialize_gpt({"drive": name}, state)
        if not ok:
            return False, message
        ok, message = cls._do_create_partition(
            {
                "drive": name,
                "offset_bytes": 1024 * 1024,
                "size_bytes": (step["size_mib"] - 2) * 1024 * 1024,
                "table_type": "gpt",
                "fstype": step["fstype"],
                "label": step["label"],
            },
            state,
        )
        if not ok:
            return False, message
        state["device"] = f"{device}p1"
        return True, f"Attached {path} as {device}. {message}"

    @classmethod
    def _do_detach_virtual(cls, step: dict, state: dict) -> tuple[bool, str]:
        device = f"/dev/{step['drive']}"
        backing = None
        result = subprocess.run(
            ["ps", "-eo", "args"], capture_output=True, text=True, check=False
        )
        for line in result.stdout.splitlines():
            if "qemu-nbd" in line and f"--connect {device}" in line:
                backing = line.split()[-1]
        for mountpoint in step.get("mountpoints", []):
            cls._command(["umount", mountpoint])
        ok, message = cls._command(["qemu-nbd", "--disconnect", device])
        if not ok:
            return False, message
        cls._command(["udevadm", "settle"])
        if step.get("delete_file") and backing:
            try:
                Path(backing).unlink()
            except OSError as error:
                return False, f"Detached, but could not delete {backing}: {error}"
            return True, f"Detached {device} and deleted {backing}."
        return True, f"Detached {device}. The file stays: {backing}"

    @classmethod
    def _do_setup_mount(cls, step: dict, state: dict) -> tuple[bool, str]:
        mountpoint = step["mountpoint"]
        Path(mountpoint).mkdir(parents=True, exist_ok=True)
        if step.get("fstab"):
            uuid = state.get("uuid", "")
            if not uuid:
                return False, "Could not read the new partition UUID."
            line = (
                f"UUID={uuid} {mountpoint} {step['fstype']} "
                "defaults,nofail,x-systemd.device-timeout=10,noatime 0 2"
            )
            fstab = Path("/etc/fstab")
            if line not in fstab.read_text():
                Path("/etc/fstab.omadisk-backup").write_text(fstab.read_text())
                with fstab.open("a") as handle:
                    handle.write(line + "\n")
        device = state.get("device", "")
        occupied = subprocess.run(
            ["findmnt", "-rn", "-o", "SOURCE", mountpoint],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        if occupied and occupied != device:
            return False, f"{mountpoint} is already used by {occupied}."
        cls._command(["udevadm", "settle", "--timeout=10"])
        current = (
            subprocess.run(
                ["findmnt", "-rn", "-o", "TARGET", "--source", device],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.splitlines()
            if device
            else []
        )
        for elsewhere in current:
            if elsewhere != mountpoint:
                cls._command(["umount", elsewhere])
        if mountpoint in current:
            ok, output = True, ""
        else:
            ok, output = cls._command(["mount", device, mountpoint])
        if not ok:
            return False, output
        owner = step["owner"]
        cls._command(["chown", f"{owner}:{owner}", mountpoint])
        return True, f"Mounted at {mountpoint}, owned by {owner}."

    @staticmethod
    def rewrite_fstab(text: str, uuid: str, device: str, new: str, fstype: str) -> str:
        lines = text.splitlines()
        out = []
        found = False
        for line in lines:
            fields = line.split()
            if (
                len(fields) >= 2
                and not line.lstrip().startswith("#")
                and fields[0] in (f"UUID={uuid}", device)
            ):
                fields[0] = f"UUID={uuid}" if uuid else device
                fields[1] = new
                while len(fields) < 6:
                    fields.append("0")
                out.append(" ".join(fields))
                found = True
            else:
                out.append(line)
        if not found:
            source = f"UUID={uuid}" if uuid else device
            out.append(
                f"{source} {new} {fstype} "
                "defaults,nofail,x-systemd.device-timeout=10,noatime 0 2"
            )
        return "\n".join(out) + "\n"

    @classmethod
    def _do_change_mountpoint(cls, step: dict, state: dict) -> tuple[bool, str]:
        device, old, new = step["device"], step.get("old", ""), step["new"]
        if not new.startswith("/") or any(c.isspace() for c in new):
            return False, "Mount point must be a full path without spaces."
        if new in cls.SYSTEM_MOUNTPOINTS:
            return False, f"{new} is a system mount. Refusing."
        occupied = subprocess.run(
            ["findmnt", "-rn", "-o", "SOURCE", new],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        if occupied and occupied != device:
            return False, f"{new} already has {occupied} mounted on it."
        fstab = Path("/etc/fstab")
        original = fstab.read_text()
        Path("/etc/fstab.omadisk-backup").write_text(original)
        fstab.write_text(
            cls.rewrite_fstab(
                original, step.get("uuid", ""), device, new, step["fstype"]
            )
        )
        current = subprocess.run(
            ["findmnt", "-rn", "-o", "TARGET", "--source", device],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.splitlines()
        for mountpoint in current:
            ok, output = cls._command(["umount", mountpoint])
            if not ok:
                fstab.write_text(original)
                return False, (
                    f"Could not unmount {device} from {mountpoint}. "
                    f"Close anything using it, then try again. {output}"
                ).strip()
        Path(new).mkdir(parents=True, exist_ok=True)
        ok, output = cls._command(["mount", device, new])
        if not ok:
            fstab.write_text(original)
            if old:
                Path(old).mkdir(parents=True, exist_ok=True)
                cls._command(["mount", device, old])
            return False, f"Could not mount {device} at {new}. {output}".strip()
        owner = step.get("owner", "")
        if owner:
            cls._command(["chown", f"{owner}:{owner}", new])
        return True, (
            f"Mount point renamed: {old or device} → {new}. "
            "fstab updated (backup: /etc/fstab.omadisk-backup)."
        )

    @classmethod
    def _drive_mounts(cls, drive: str) -> list[dict]:
        result = subprocess.run(
            ["lsblk", "--json", "-o", "NAME,MOUNTPOINTS", f"/dev/{drive}"],
            capture_output=True,
            text=True,
            check=False,
        )
        mounts = []
        try:
            devices = json.loads(result.stdout)["blockdevices"]
        except json.JSONDecodeError, KeyError:
            return mounts

        def walk(node):
            for mountpoint in node.get("mountpoints") or []:
                if mountpoint:
                    mounts.append(
                        {"device": f"/dev/{node['name']}", "mountpoint": mountpoint}
                    )
            for child in node.get("children", []):
                walk(child)

        for device in devices:
            walk(device)
        return mounts

    @classmethod
    def _do_move_partition(cls, step: dict, state: dict) -> tuple[bool, str]:
        drive, number = step["drive"], step["number"]
        new_start = step["new_start"]
        ok, message = cls._do_unmount_drive(
            {"drive": drive, "mounts": cls._drive_mounts(drive)}, state
        )
        if not ok:
            return False, message
        result = subprocess.run(
            [
                "sfdisk",
                "--force",
                "--move-data",
                "--move-use-fsync",
                f"/dev/{drive}",
                "-N",
                str(number),
            ],
            input=f"{new_start},\n",
            capture_output=True,
            text=True,
            check=False,
        )
        cls._command(["udevadm", "settle", "--timeout=10"])
        _restored_ok, restored = cls._restore_mounts(state)
        if result.returncode != 0 or "has not been moved" in (
            result.stderr + result.stdout
        ):
            detail = (result.stderr or result.stdout).strip().splitlines()
            reason = detail[-1] if detail else "sfdisk refused."
            if "has not been moved" in reason:
                reason = (
                    "the partition start did not change — there may be "
                    "no free space in that direction, or the shift was "
                    "smaller than the alignment"
                )
            return False, f"Move failed: {reason}. {restored}".strip()
        return True, f"Partition moved on /dev/{drive}. {restored}".strip()

    @classmethod
    def _do_resize_partition(cls, step: dict, state: dict) -> tuple[bool, str]:
        drive, number = step["drive"], step["number"]
        size_sectors = step["size_bytes"] // 512
        result = subprocess.run(
            ["sfdisk", "--force", f"/dev/{drive}", "-N", str(number)],
            input=f",{size_sectors}\n",
            capture_output=True,
            text=True,
            check=False,
        )
        cls._command(["udevadm", "settle", "--timeout=10"])
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip().splitlines()
            return (
                False,
                f"Partition resize failed: {detail[-1] if detail else 'sfdisk refused.'}",
            )
        return True, f"Partition {number} on /dev/{drive} resized."

    @classmethod
    def _do_delete_partition(cls, step: dict, state: dict) -> tuple[bool, str]:
        drive, number = step["drive"], step["number"]
        device = (
            f"/dev/{drive}{number}" if drive[-1].isalpha() else f"/dev/{drive}p{number}"
        )
        for _ in range(10):
            check = subprocess.run(
                ["findmnt", "-n", "-S", device, "-o", "TARGET"],
                capture_output=True,
                text=True,
                check=False,
            )
            targets = check.stdout.split()
            if not targets:
                break
            for target in targets:
                cls._command(["umount", target])
        result = subprocess.run(
            ["sfdisk", "--force", "--delete", f"/dev/{drive}", str(number)],
            capture_output=True,
            text=True,
            check=False,
        )
        cls._command(["udevadm", "settle", "--timeout=10"])
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip().splitlines()
            return (
                False,
                f"Delete failed: {detail[-1] if detail else 'sfdisk refused.'}",
            )
        return True, f"Partition {number} deleted from /dev/{drive}."

    @classmethod
    def _do_format_partition(cls, step: dict, state: dict) -> tuple[bool, str]:
        device, fstype, label = step["device"], step["fstype"], step.get("label", "")
        tools = {
            "ext4": ["mkfs.ext4", "-F"] + (["-L", label] if label else []) + [device],
            "btrfs": ["mkfs.btrfs", "-f"] + (["-L", label] if label else []) + [device],
            "xfs": ["mkfs.xfs", "-f"] + (["-L", label] if label else []) + [device],
            "vfat": ["mkfs.vfat", "-F", "32"]
            + (["-n", label] if label else [])
            + [device],
            "ntfs": ["mkfs.ntfs", "-f"] + (["-L", label] if label else []) + [device],
            "exfat": ["mkfs.exfat"] + (["-L", label] if label else []) + [device],
        }
        if fstype not in tools:
            return False, f"Helper format does not support {fstype}."
        ok, output = cls._command(tools[fstype])
        cls._command(["udevadm", "settle", "--timeout=10"])
        return ok, output or f"{device} formatted {fstype}."

    @classmethod
    def _do_eject_drive(cls, step: dict, state: dict) -> tuple[bool, str]:
        drive = step["drive"]
        for mount in cls._drive_mounts(drive):
            cls._command(["umount", mount["mountpoint"]])
        ok, output = cls._command(
            ["udisksctl", "power-off", "-b", f"/dev/{drive}", "--no-user-interaction"]
        )
        return ok, output or f"/dev/{drive} powered off."

    @classmethod
    def _do_set_label(cls, step: dict, state: dict) -> tuple[bool, str]:
        device, fstype, label = step["device"], step["fstype"], step["label"]
        tools = {
            "ext4": ["e2label", device, label],
            "btrfs": ["btrfs", "filesystem", "label", device, label],
            "xfs": ["xfs_admin", "-L", label, device],
            "vfat": ["fatlabel", device, label],
            "ntfs": ["ntfslabel", device, label],
            "exfat": ["exfatlabel", device, label],
        }
        if fstype not in tools:
            return False, f"Helper label does not support {fstype}."
        ok, output = cls._command(tools[fstype])
        return ok, output or f"{device} labeled {label}."

    @classmethod
    def _do_mount_device(cls, step: dict, state: dict) -> tuple[bool, str]:
        if step["mountpoint"] in cls.SYSTEM_MOUNTPOINTS:
            return False, "Refusing to mount over a system mountpoint."
        Path(step["mountpoint"]).mkdir(parents=True, exist_ok=True)
        check = subprocess.run(
            ["findmnt", "-n", "-o", "SOURCE", step["mountpoint"]],
            capture_output=True,
            text=True,
            check=False,
        )
        if step["device"] in check.stdout:
            return True, f"Already mounted at {step['mountpoint']}."
        ok, output = cls._command(["mount", step["device"], step["mountpoint"]])
        return ok, output or f"Mounted {step['device']} at {step['mountpoint']}."

    @classmethod
    def _do_unmount_device(cls, step: dict, state: dict) -> tuple[bool, str]:
        if step["mountpoint"] in cls.SYSTEM_MOUNTPOINTS:
            return False, "Refusing to unmount a system mount."
        # Stacked mounts: unmount until the mountpoint is truly clear.
        for _ in range(10):
            check = subprocess.run(
                ["findmnt", "-n", step["mountpoint"]],
                capture_output=True,
                text=True,
                check=False,
            )
            if check.returncode != 0:
                return True, f"Unmounted {step['mountpoint']}."
            ok, output = cls._command(["umount", step["mountpoint"]])
            if not ok:
                return False, output
        return False, f"{step['mountpoint']} is still mounted after 10 unmounts."

    @classmethod
    def _do_resize_filesystem(cls, step: dict, state: dict) -> tuple[bool, str]:
        """ext4 resize with the check resize2fs demands, in-helper."""
        device, fstype = step["device"], step["fstype"]
        size_mib = step["size_bytes"] // (1024 * 1024)
        if fstype == "btrfs":
            mountpoint = step.get("mountpoint")
            if not mountpoint:
                return False, "btrfs resize needs the filesystem mounted."
            ok, output = cls._command(
                ["btrfs", "filesystem", "resize", f"{size_mib}M", mountpoint]
            )
            return ok, output or f"btrfs resized to {size_mib} MiB."
        if fstype != "ext4":
            return False, f"Helper resize supports ext4/btrfs, not {fstype}."
        # Belt and braces: unmount the device here, whatever the GUI did.
        for _ in range(10):
            check = subprocess.run(
                ["findmnt", "-n", "-S", device, "-o", "TARGET"],
                capture_output=True,
                text=True,
                check=False,
            )
            targets = check.stdout.split()
            if not targets:
                break
            for target in targets:
                cls._command(["umount", target])
        ok, output = cls._command(["e2fsck", "-fy", device])
        # e2fsck exit 1 = errors corrected; treat corrected as ok
        lowered = output.lower()
        if not ok and not any(w in lowered for w in ("clean", "corrected", "modified")):
            return (
                False,
                f"Filesystem check failed: {output.splitlines()[-1] if output else device}",
            )
        ok, output = cls._command(["resize2fs", device, f"{size_mib}M"])
        return ok, output or f"{device} filesystem resized to {size_mib} MiB."

    @classmethod
    def _do_cleanup_fstab(cls, step: dict, state: dict) -> tuple[bool, str]:
        """Auto-release stale /mnt fstab entries whose UUID is gone."""
        known = set(step.get("known_uuids", []))
        fstab = Path("/etc/fstab")
        lines = fstab.read_text().splitlines()
        kept, removed = [], []
        for line in lines:
            parts = line.split()
            if (
                len(parts) >= 2
                and parts[0].startswith("UUID=")
                and parts[1].startswith(("/mnt/", "/run/media/"))
                and parts[0][5:] not in known
            ):
                removed.append(parts[1])
                continue
            kept.append(line)
        if not removed:
            return True, "fstab clean — no stale entries."
        Path("/etc/fstab.omadisk-backup").write_text(fstab.read_text())
        fstab.write_text("\n".join(kept) + "\n")
        return True, f"Released stale fstab entries: {', '.join(removed)}."

    @classmethod
    def _do_release_fstab(cls, step: dict, state: dict) -> tuple[bool, str]:
        """Remove one fstab entry by UUID, with backup, then unmount."""
        uuid = step["uuid"]
        mountpoint = step["mountpoint"]
        fstab = Path("/etc/fstab")
        lines = fstab.read_text().splitlines()
        kept = [
            line
            for line in lines
            if not (
                line.split()
                and line.split()[0] == f"UUID={uuid}"
                and len(line.split()) > 1
                and line.split()[1] == mountpoint
            )
        ]
        if len(kept) == len(lines):
            return False, f"No fstab entry for {mountpoint} was found."
        Path("/etc/fstab.omadisk-backup").write_text(fstab.read_text())
        fstab.write_text("\n".join(kept) + "\n")
        cls._command(["umount", mountpoint])
        return True, (
            f"Released {mountpoint} from fstab and unmounted it. "
            "Backup: /etc/fstab.omadisk-backup."
        )


class HelperSession:
    """One pkexec authorization feeding many queued plans.

    Start once at queue start; each plan streams step reports and
    ends at its done marker. Close ends the privileged process —
    nothing passwordless is left open for other programs.
    """

    _active: HelperSession | None = None

    def __init__(self) -> None:
        package_parent = str(Path(__file__).resolve().parent.parent)
        code = (
            "import sys; sys.argv.append('--session')\n"
            "from omadisk.helper import PrivilegedHelper\n"
            "raise SystemExit(PrivilegedHelper.run())\n"
        )
        installed = Path("/usr/lib/omadisk/omadisk-helper")
        command = (
            ["pkexec", str(installed), "--session"]
            if installed.exists()
            else [
                "pkexec",
                "env",
                f"PYTHONPATH={package_parent}",
                sys.executable,
                "-c",
                code,
            ]
        )
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self._stderr: list[str] = []
        threading.Thread(target=self._drain, daemon=True).start()
        HelperSession._active = self

    def _drain(self) -> None:
        assert self.process.stderr is not None
        self._stderr.extend(self.process.stderr)

    @classmethod
    def active(cls) -> HelperSession | None:
        session = cls._active
        if session is not None and session.process.poll() is not None:
            cls._active = None
            return None
        return session

    def run_plan(self, plan: dict, on_step=None) -> subprocess.CompletedProcess:
        assert self.process.stdin is not None and self.process.stdout is not None
        self.process.stdin.write(json.dumps(plan) + "\n")
        self.process.stdin.flush()
        lines: list[str] = []
        ok = False
        for line in self.process.stdout:
            try:
                report = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "done" in report:
                ok = bool(report["done"])
                break
            lines.append(line)
            if on_step is not None:
                on_step(report)
        return subprocess.CompletedProcess(
            self.process.args,
            0 if ok else 1,
            stdout="".join(lines),
            stderr="".join(self._stderr),
        )

    def close(self) -> None:
        if HelperSession._active is self:
            HelperSession._active = None
        try:
            if self.process.stdin:
                self.process.stdin.close()
            self.process.wait(timeout=10)
        except OSError, subprocess.TimeoutExpired:
            self.process.kill()


def run_privileged(plan: dict, on_step=None) -> subprocess.CompletedProcess:
    """Invoke the helper under pkexec, once, with the package findable.

    Step reports stream line by line: on_step(report) fires as each
    step finishes, not after the whole plan. Inside a queue run, the
    active HelperSession carries the plan — no new authorization.
    """
    session = HelperSession.active()
    if session is not None:
        return session.run_plan(plan, on_step=on_step)
    package_parent = str(Path(__file__).resolve().parent.parent)
    code = (
        "import traceback;\n"
        "try:\n"
        "    from omadisk.helper import PrivilegedHelper\n"
        "    raise SystemExit(PrivilegedHelper.run())\n"
        "except SystemExit:\n"
        "    raise\n"
        "except BaseException:\n"
        "    traceback.print_exc()\n"
        "    raise SystemExit(1)\n"
    )
    installed = Path("/usr/lib/omadisk/omadisk-helper")
    command = (
        ["pkexec", str(installed)]
        if installed.exists()
        else [
            "pkexec",
            "env",
            f"PYTHONPATH={package_parent}",
            sys.executable,
            "-c",
            code,
        ]
    )
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    stderr_lines: list[str] = []

    def drain_stderr() -> None:
        assert process.stderr is not None
        stderr_lines.extend(process.stderr)

    reader = threading.Thread(target=drain_stderr, daemon=True)
    reader.start()
    assert process.stdin is not None and process.stdout is not None
    process.stdin.write(json.dumps(plan))
    process.stdin.close()
    stdout_lines: list[str] = []
    for line in process.stdout:
        stdout_lines.append(line)
        if on_step is not None:
            try:
                on_step(json.loads(line))
            except json.JSONDecodeError:
                continue
    returncode = process.wait()
    reader.join(timeout=5)
    return subprocess.CompletedProcess(
        process.args,
        returncode,
        stdout="".join(stdout_lines),
        stderr="".join(stderr_lines),
    )


class PlanStream:
    """Runs one plotted plan; each step waits for its own live report."""

    def __init__(self, plan_steps: list[dict]) -> None:
        self.plan_steps = plan_steps
        self.results: dict[str, tuple[bool, str]] = {}
        self._events = {step["name"]: threading.Event() for step in plan_steps}
        self._started = False
        self._lock = threading.Lock()

    def _on_step(self, report: dict) -> None:
        name = report.get("step")
        if name in self._events:
            self.results[name] = (report["ok"], report["message"])
            self._events[name].set()

    def _run(self) -> None:
        result = run_privileged({"steps": self.plan_steps}, on_step=self._on_step)
        missing = [n for n, e in self._events.items() if not e.is_set()]
        if missing:
            lines = (result.stderr or "Authorization cancelled.").strip().splitlines()
            message = lines[-1] if lines else "Authorization cancelled."
            for name in missing:
                self.results[name] = (False, message)
                self._events[name].set()

    def wait_step(self, name: str) -> tuple[bool, str]:
        with self._lock:
            if not self._started:
                self._started = True
                threading.Thread(target=self._run, daemon=True).start()
        self._events[name].wait()
        return self.results.get(name, (False, f"{name} did not report."))
