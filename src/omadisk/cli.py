import subprocess
import sys
import webbrowser
from dataclasses import asdict
from pathlib import Path
from typing import ClassVar

from omadisk.theme import Theme


class ReportTheme:
    """Dark CSS for the test report, drawn from the Omarchy theme."""

    @staticmethod
    def stylesheet(theme: Theme) -> str:
        variables = "\n".join(
            f"\t--{name}: {value};"
            for name, value in asdict(theme).items()
            if isinstance(value, str) and value.startswith("#")
        )
        body = Path(__file__).with_name("style.css").read_text()
        return f":root {{\n{variables}\n}}\n{body}"


class TestCommand:
    """Runs the test suite and opens the HTML report."""

    @staticmethod
    def run() -> int:
        report = Path.cwd() / "results.html"
        style = Path.cwd() / "results-theme.css"
        style.write_text(ReportTheme.stylesheet(Theme.load()))
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                f"--html={report}",
                "--self-contained-html",
                f"--css={style}",
            ],
            check=False,
        )
        if report.exists():
            webbrowser.open(report.as_uri())
        else:
            print(
                "No report written. Is pytest installed? Try: uv sync --dev",
                file=sys.stderr,
            )
        return result.returncode


class Cli:
    """omadisk from the terminal, fdisk-style: verbs, aliases, guards."""

    ALIASES: ClassVar[dict[str, str]] = {
        "ls": "list",
        "info": "show",
        "umount": "unmount",
        "label": "rename",
        "health": "smart",
        "bench": "benchmark",
        "mkfs": "format",
        "new": "create",
        "rm": "delete",
    }

    @classmethod
    def run(cls, argv: list[str]) -> int:
        import argparse

        if argv and argv[0] in cls.ALIASES:
            argv = [cls.ALIASES[argv[0]], *argv[1:]]
        parser = argparse.ArgumentParser(
            prog="omadisk",
            description="Disk manager for Omarchy. No verb opens the app.",
        )
        sub = parser.add_subparsers(dest="verb")
        sub.add_parser("list", aliases=["ls"], help="list drives and partitions")
        show = sub.add_parser("show", aliases=["info"], help="show one device")
        show.add_argument("device")
        for verb in ("mount", "unmount", "eject", "smart", "benchmark", "delete"):
            if verb == "benchmark":
                cmd = sub.add_parser(
                    verb,
                    help=(
                        "benchmark a partition, or show recorded runs: "
                        "omadisk benchmark history [device] "
                        "(alias: omadisk benchmark --history [device])"
                    ),
                    description=(
                        "Read-only speed test for one partition. "
                        "History, both ways: "
                        "omadisk benchmark history [device] or "
                        "omadisk benchmark --history [device]."
                    ),
                )
                cmd.add_argument(
                    "device",
                    nargs="?",
                    default=None,
                    help="partition to benchmark, or 'history'",
                )
                cmd.add_argument(
                    "history_device",
                    nargs="?",
                    default=None,
                    help="device for 'benchmark history [device]'",
                )
                cmd.add_argument(
                    "--history",
                    action="store_true",
                    help=(
                        "show recorded runs instead of benchmarking "
                        "(alias of 'benchmark history')"
                    ),
                )
                continue
            cmd = sub.add_parser(verb)
            cmd.add_argument("device")
            if verb == "smart":
                cmd.add_argument(
                    "--detail",
                    action="store_true",
                    help="show every SMART attribute",
                )
            if verb == "delete":
                cmd.add_argument("--yes", action="store_true")
        rename = sub.add_parser("rename")
        rename.add_argument("device")
        rename.add_argument("label")
        resize = sub.add_parser("resize")
        resize.add_argument("device")
        resize.add_argument("size_gib", type=float)
        resize.add_argument("--yes", action="store_true")
        fmt = sub.add_parser("format")
        fmt.add_argument("device")
        fmt.add_argument("fstype")
        fmt.add_argument("--label", default="")
        fmt.add_argument("--yes", action="store_true")
        create = sub.add_parser(
            "create",
            help="create partition: omadisk create partition usb 50gb Games",
        )
        create.add_argument("words", nargs="*")
        create.add_argument("--label", default="")
        create.add_argument("--yes", action="store_true")
        move = sub.add_parser("move")
        move.add_argument("device")
        move.add_argument("shift_mib", type=int, help="positive right, negative left")
        move.add_argument("--yes", action="store_true")
        mountpoint = sub.add_parser(
            "mountpoint", help="change where a partition mounts (updates fstab)"
        )
        mountpoint.add_argument("device")
        mountpoint.add_argument("path", help="new mount point, e.g. /mnt/games")
        mountpoint.add_argument("--yes", action="store_true")
        release = sub.add_parser(
            "release", help="release a partition from fstab and unmount it"
        )
        release.add_argument("device")
        release.add_argument("--yes", action="store_true")
        sub.add_parser(
            "cleanup", help="sweep stale fstab entries whose drives are gone"
        )
        update = sub.add_parser(
            "update", help="check GitHub releases and upgrade omadisk"
        )
        update.add_argument(
            "--check",
            action="store_true",
            help="only report whether a newer release exists",
        )
        update.add_argument("--yes", action="store_true", help="upgrade without asking")
        args = parser.parse_args(argv)
        if args.verb is None:
            parser.print_help()
            return 0
        verb = cls.ALIASES.get(args.verb, args.verb)
        return getattr(cls, f"_{verb}")(args)

    @staticmethod
    def _update(args) -> int:
        from omadisk.updates import UpdateChecker, Upgrader

        checker = UpdateChecker()
        release = checker.newer_release()
        current = UpdateChecker.current_version()
        if release is None:
            print(
                f"omadisk {current} is current, or GitHub could "
                "not be reached. Nothing changed."
            )
            return 0
        print(f"omadisk {release.version} is available (you have {current}).")
        print(release.url)
        if args.check:
            return 0
        plan = Upgrader().plan(release)
        if plan.refusal is not None:
            print(plan.refusal)
            return 1
        print(plan.explanation)
        if not args.yes:
            answer = input(f"Upgrade to {release.version}? [y/N] ")
            if answer.strip().lower() not in ("y", "yes"):
                print("Left as is.")
                return 0
        ok, message = Upgrader().execute(plan)
        print(message)
        return 0 if ok else 1

    @staticmethod
    def _drives():
        from omadisk.drives import DriveReader

        return DriveReader().read()

    @classmethod
    def _find(cls, device: str):
        name = device.removeprefix("/dev/")
        for drive in cls._drives():
            if drive.name == name:
                return drive, None
            for part in drive.partitions:
                if part.name == name or part.label == device:
                    return drive, part
                for child in part.children:
                    if child.name == name or child.label == device:
                        return drive, child
        return None, None

    @staticmethod
    def _confirm(summary: str, yes: bool) -> bool:
        if yes:
            return True
        answer = input(f"{summary}\nType yes to continue: ").strip().lower()
        return answer == "yes"

    @staticmethod
    def _run_worker(worker) -> int:
        outcome = {"code": 0}
        worker.finished_ok.connect(lambda message: print(message))
        worker.failed.connect(
            lambda message: (print(message, file=sys.stderr), outcome.update(code=1))
        )
        worker.run()
        return outcome["code"]

    @classmethod
    def _list(cls, args) -> int:
        from omadisk.names import DriveNames

        for drive in cls._drives():
            print(f"{DriveNames.friendly(drive)}  {drive.size}")
            for part in drive.partitions:
                label = part.label or f"/dev/{part.name}"
                mounted = part.mountpoint or "-"
                print(
                    f"  {label}  /dev/{part.name}  {part.size}  "
                    f"{part.fstype or '-'}  {mounted}"
                )
                for child in part.children:
                    print(
                        f"    {child.label or child.name}  /dev/{child.name}  "
                        f"{child.size}  {child.fstype or '-'}  "
                        f"{child.mountpoint or '-'}"
                    )
        return 0

    @classmethod
    def _show(cls, args) -> int:
        drive, part = cls._find(args.device)
        if drive is None:
            print(f"No such device: {args.device}", file=sys.stderr)
            return 1
        target = part or drive
        for field in ("name", "size", "model", "fstype", "label", "uuid", "mountpoint"):
            value = getattr(target, field, None)
            if value:
                print(f"{field}: {value}")
        return 0

    @classmethod
    def _mount(cls, args) -> int:
        return cls._mount_action(args, "mount")

    @classmethod
    def _unmount(cls, args) -> int:
        return cls._mount_action(args, "unmount")

    @classmethod
    def _mount_action(cls, args, action: str) -> int:
        from omadisk.mounts import MountGuard, MountManager

        _, part = cls._find(args.device)
        if part is None:
            print(f"No such partition: {args.device}", file=sys.stderr)
            return 1
        guard = MountGuard()
        refusal = (
            guard.mount_refusal(part)
            if action == "mount"
            else guard.unmount_refusal(part)
        )
        if refusal:
            print(refusal, file=sys.stderr)
            return 1
        result = MountManager().run(part, action)
        print(result.message)
        return 0 if result.ok else 1

    @classmethod
    def _eject(cls, args) -> int:
        from omadisk.eject import EjectManager
        from omadisk.mounts import DriveGuard, MountManager

        drive, _ = cls._find(args.device)
        if drive is None:
            print(f"No such drive: {args.device}", file=sys.stderr)
            return 1
        refusal = DriveGuard().eject_refusal(drive)
        if refusal and "Unmount" in refusal:
            for part in drive.partitions:
                if part.mountpoint:
                    result = MountManager().run(part, "unmount")
                    print(result.message)
                    if not result.ok:
                        return 1
            refusal = None
        if refusal:
            print(refusal, file=sys.stderr)
            return 1
        result = EjectManager().eject(drive)
        print(result.message)
        return 0 if result.ok else 1

    @classmethod
    def _rename(cls, args) -> int:
        from omadisk.labels import LabelManager
        from omadisk.mounts import LabelGuard

        _, part = cls._find(args.device)
        if part is None:
            print(f"No such partition: {args.device}", file=sys.stderr)
            return 1
        refusal = LabelGuard().rename_refusal(part, args.label)
        if refusal:
            print(refusal, file=sys.stderr)
            return 1
        result = LabelManager().rename(part, args.label)
        print(result.message)
        return 0 if result.ok else 1

    @classmethod
    def _smart(cls, args) -> int:
        from omadisk.smart import SmartReader

        drive, _ = cls._find(args.device)
        if drive is None:
            print(f"No such drive: {args.device}", file=sys.stderr)
            return 1
        if getattr(args, "detail", False):
            report = SmartReader().read_detail(drive.serial)
            if report is None:
                print("SMART not reported by this drive.")
                return 0
            print(report.verdict_words)
            health = report.health
            if health.temperature_c is not None:
                print(f"Temperature: {health.temperature_c:.0f}°C")
            if health.power_on_hours is not None:
                print(f"Power-on hours: {health.power_on_hours:,}")
            if report.attributes:
                print(
                    f"\n{'Attribute':<32} {'Value':>5} {'Worst':>5} "
                    f"{'Thresh':>6}  {'Raw':<22} Status"
                )
                for attr in report.attributes:
                    value = "—" if attr.value is None else str(attr.value)
                    worst = "—" if attr.worst is None else str(attr.worst)
                    thresh = "—" if attr.threshold is None else str(attr.threshold)
                    print(
                        f"{attr.plain_name:<32} {value:>5} {worst:>5} "
                        f"{thresh:>6}  {attr.raw:<22} "
                        f"{attr.status.capitalize()}"
                    )
            else:
                print("No attribute table reported by this drive.")
            return 0
        health = SmartReader().read(drive.serial)
        if health is None:
            print("SMART not reported by this drive.")
            return 0
        print("Failing" if health.failing else "Passing")
        if health.temperature_c is not None:
            print(f"Temperature: {health.temperature_c:.0f}°C")
        if health.power_on_hours is not None:
            print(f"Power-on hours: {health.power_on_hours:,}")
        return 0

    @classmethod
    def _benchmark(cls, args) -> int:
        from omadisk.history import BenchmarkHistory

        history = BenchmarkHistory()
        # Both doors, same room: `benchmark history [device]` and
        # `benchmark --history [device]`.
        history_mode = getattr(args, "history", False) or args.device == "history"
        if history_mode:
            if args.device == "history":
                device_arg = getattr(args, "history_device", None)
            else:
                device_arg = args.device
                if getattr(args, "history_device", None):
                    print(
                        "One device at a time: omadisk benchmark "
                        "history [device], or omadisk benchmark "
                        "--history [device]",
                        file=sys.stderr,
                    )
                    return 1
            device = None
            if device_arg:
                _, part = cls._find(device_arg)
                if part is None:
                    print(f"No such partition: {device_arg}", file=sys.stderr)
                    return 1
                device = part.path or f"/dev/{part.name}"
            runs = history.runs(device)
            if device:
                print(BenchmarkHistory.trend_words(runs))
            if not runs:
                if not device:
                    print("No benchmark runs recorded yet.")
                return 0
            for run in runs:
                print(
                    f"{run.when_words}  {run.device:<16} "
                    f"{run.name:<20} {run.mbps:>6.0f} MB/s  "
                    f"{run.mib:,} MiB {run.kind}"
                )
            return 0
        if getattr(args, "history_device", None):
            print(
                "One device at a time: omadisk benchmark <device>, "
                "omadisk benchmark history [device], or "
                "omadisk benchmark --history [device]",
                file=sys.stderr,
            )
            return 1
        if not args.device:
            print(
                "Which partition? omadisk benchmark <device>, "
                "omadisk benchmark history [device], or "
                "omadisk benchmark --history [device]",
                file=sys.stderr,
            )
            return 1
        from omadisk.benchmark import BenchmarkWorker

        _, part = cls._find(args.device)
        if part is None:
            print(f"No such partition: {args.device}", file=sys.stderr)
            return 1
        worker = BenchmarkWorker(part.path or f"/dev/{part.name}")
        worker.progress.connect(lambda pct, label: print(f"\r{pct}%  {label}", end=""))
        worker.result_ready.connect(
            lambda device, mbps, mib: history.record(
                device, part.label or part.name, mbps, mib
            )
        )
        code = cls._run_worker(worker)
        print()
        return code

    @classmethod
    def _resize(cls, args) -> int:
        from omadisk.mounts import MountGuard, MountManager, ResizeGuard
        from omadisk.resize import ResizeWorker

        _, part = cls._find(args.device)
        if part is None:
            print(f"No such partition: {args.device}", file=sys.stderr)
            return 1
        refusal = ResizeGuard().resize_refusal(part, args.size_gib)
        remount = False
        if (
            refusal
            and "Unmount" in refusal
            and part.mountpoint
            and MountGuard().unmount_refusal(part) is None
        ):
            remount = True
            refusal = None
        if refusal:
            print(refusal, file=sys.stderr)
            return 1
        if not cls._confirm(
            f"Resize /dev/{part.name} to {args.size_gib} GiB?", args.yes
        ):
            return 1
        if remount:
            result = MountManager().run(part, "unmount")
            print(result.message)
            if not result.ok:
                return 1
        code = cls._run_worker(
            ResizeWorker(part, args.size_gib, offline=remount or not part.mountpoint)
        )
        if remount:
            _, fresh = cls._find(part.name)
            if fresh is not None:
                print(MountManager().run(fresh, "mount").message)
        return code

    @classmethod
    def _format(cls, args) -> int:
        from omadisk.mounts import FormatGuard, MountGuard, MountManager
        from omadisk.move_format import FormatWorker

        _, part = cls._find(args.device)
        if part is None:
            print(f"No such partition: {args.device}", file=sys.stderr)
            return 1
        refusal = FormatGuard().format_refusal(part, args.fstype)
        if refusal and part.mountpoint and MountGuard().unmount_refusal(part) is None:
            refusal = None
        if refusal:
            print(refusal, file=sys.stderr)
            return 1
        if not cls._confirm(
            f"Format /dev/{part.name} ({part.size}) as {args.fstype}? "
            "Everything on it is erased.",
            args.yes,
        ):
            return 1
        if part.mountpoint:
            result = MountManager().run(part, "unmount")
            print(result.message)
            if not result.ok:
                return 1
        return cls._run_worker(FormatWorker(part, args.fstype, args.label))

    @classmethod
    def _create(cls, args) -> int:
        import re

        from omadisk.mounts import FormatGuard
        from omadisk.move_format import CreatePartitionWorker, DiskLayout

        words = [w for w in args.words if w.lower() != "partition"]
        size_mib = None
        fstype = "ext4"
        label = args.label
        target = None
        for word in words:
            match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(gb|g|mb|m|tb|t)", word.lower())
            if match:
                value = float(match.group(1))
                unit = match.group(2)
                factor = {
                    "m": 1,
                    "mb": 1,
                    "g": 1024,
                    "gb": 1024,
                    "t": 1024**2,
                    "tb": 1024**2,
                }[unit]
                size_mib = int(value * factor)
            elif word.lower() in FormatGuard.FILESYSTEMS:
                fstype = word.lower()
            elif target is None:
                target = word
            elif not label:
                label = word
        if target is None or size_mib is None:
            print(
                "Usage: omadisk create partition usb 50gb [fstype] [label]",
                file=sys.stderr,
            )
            return 1
        if target.lower() == "usb":
            removable = [d for d in cls._drives() if d.removable]
            if len(removable) != 1:
                print(
                    f"Found {len(removable)} removable drives; name one.",
                    file=sys.stderr,
                )
                return 1
            drive = removable[0]
        else:
            drive, _ = cls._find(target)
        if drive is None:
            print(f"No such drive: {target}", file=sys.stderr)
            return 1
        args.size_mib = size_mib
        args.fstype = fstype
        args.label = label
        layout = DiskLayout(drive.name)
        gaps = layout.free_segments()
        if not gaps:
            print(f"No free space on /dev/{drive.name}.", file=sys.stderr)
            return 1
        offset, free_bytes = max(gaps, key=lambda gap: gap[1])
        if args.size_mib * 1024 * 1024 > free_bytes:
            print(f"Only {free_bytes // (1024 * 1024)} MiB free.", file=sys.stderr)
            return 1
        if not cls._confirm(
            f"Create {args.size_mib} MiB {args.fstype} partition on /dev/{drive.name}?",
            args.yes,
        ):
            return 1
        return cls._run_worker(
            CreatePartitionWorker(
                drive.name,
                offset,
                args.size_mib * 1024 * 1024,
                layout.table_type,
                args.fstype,
                args.label,
            )
        )

    @classmethod
    def _delete(cls, args) -> int:
        from omadisk.mounts import DeleteGuard, MountGuard, MountManager
        from omadisk.move_format import DeleteWorker

        _, part = cls._find(args.device)
        if part is None:
            print(f"No such partition: {args.device}", file=sys.stderr)
            return 1
        refusal = DeleteGuard().delete_refusal(part)
        if refusal:
            print(refusal, file=sys.stderr)
            return 1
        if not cls._confirm(
            f"Delete /dev/{part.name} ({part.size})? Everything on it is erased.",
            args.yes,
        ):
            return 1
        if part.mountpoint:
            if MountGuard().unmount_refusal(part) is not None:
                print(MountGuard().unmount_refusal(part), file=sys.stderr)
                return 1
            result = MountManager().run(part, "unmount")
            print(result.message)
            if not result.ok:
                return 1
        return cls._run_worker(DeleteWorker(part))

    @classmethod
    def _move(cls, args) -> int:
        from omadisk.mounts import MountGuard, MountManager, MoveGuard
        from omadisk.move_format import DiskLayout, MoveWorker

        _, part = cls._find(args.device)
        if part is None:
            print(f"No such partition: {args.device}", file=sys.stderr)
            return 1
        if not DiskLayout(part.parent_name or "").contains(part):
            print(
                "This volume lives inside another partition. "
                "Move the container instead.",
                file=sys.stderr,
            )
            return 1
        refusal = MoveGuard().move_refusal(part, args.shift_mib)
        if refusal and part.mountpoint and MountGuard().unmount_refusal(part) is None:
            refusal = None
        if refusal:
            print(refusal, file=sys.stderr)
            return 1
        if not cls._confirm(f"Move /dev/{part.name} {args.shift_mib:+} MiB?", args.yes):
            return 1
        if part.mountpoint:
            result = MountManager().run(part, "unmount")
            print(result.message)
            if not result.ok:
                return 1
        return cls._run_worker(MoveWorker(part, args.shift_mib))

    @classmethod
    def _plan_result(cls, steps: list[dict]) -> int:
        import json

        from omadisk.privileged import PrivilegedOps

        result = PrivilegedOps.run_plan(steps)
        ok = False
        for line in result.stdout.splitlines():
            try:
                report = json.loads(line)
            except json.JSONDecodeError:
                continue
            print(report["message"])
            ok = report["ok"]
        return 0 if ok else 1

    @classmethod
    def _mountpoint(cls, args) -> int:
        import getpass

        from omadisk.mounts import MountGuard

        _, part = cls._find(args.device)
        if part is None:
            print(f"No such partition: {args.device}", file=sys.stderr)
            return 1
        guard = MountGuard()
        refusal = guard.mount_name_refusal(args.path, except_uuid=part.uuid)
        if refusal:
            print(refusal, file=sys.stderr)
            return 1
        current = guard.fstab_mountpoint(part) or part.mountpoint or ""
        if not cls._confirm(
            f"Move {part.label or part.name} from {current or '—'} to {args.path}?",
            args.yes,
        ):
            return 1
        return cls._plan_result(
            [
                {
                    "name": "Change mount point",
                    "action": "change_mountpoint",
                    "device": f"/dev/{part.name}",
                    "uuid": part.uuid or "",
                    "fstype": part.fstype or "auto",
                    "old": current,
                    "new": args.path,
                    "owner": getpass.getuser(),
                }
            ]
        )

    @classmethod
    def _release(cls, args) -> int:
        from omadisk.mounts import MountGuard

        _, part = cls._find(args.device)
        if part is None:
            print(f"No such partition: {args.device}", file=sys.stderr)
            return 1
        mountpoint = MountGuard().fstab_mountpoint(part)
        if mountpoint is None or not part.uuid:
            print("This partition is not managed by fstab.", file=sys.stderr)
            return 1
        if not cls._confirm(
            f"Release {mountpoint} from fstab and unmount it?", args.yes
        ):
            return 1
        return cls._plan_result(
            [
                {
                    "name": "Release from fstab",
                    "action": "release_fstab",
                    "uuid": part.uuid,
                    "mountpoint": mountpoint,
                }
            ]
        )

    @classmethod
    def _cleanup(cls, args) -> int:
        known = [
            part.uuid
            for drive in cls._drives()
            for part in drive.partitions
            if part.uuid
        ]
        return cls._plan_result(
            [
                {
                    "name": "Clean stale fstab entries",
                    "action": "cleanup_fstab",
                    "known_uuids": known,
                }
            ]
        )
