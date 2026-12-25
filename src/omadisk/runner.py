import getpass
import json

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from omadisk.benchmark import BenchmarkWorker
from omadisk.chains import ChainRunner
from omadisk.dialog_buttons import DialogButtons
from omadisk.dialog_text import DialogText
from omadisk.drives import Drive, Partition
from omadisk.history import BenchmarkHistory
from omadisk.labels import LabelManager
from omadisk.mounts import (
    DeleteGuard,
    FormatGuard,
    LabelGuard,
    MountGuard,
    MountManager,
    MoveGuard,
    ResizeGuard,
)
from omadisk.move_format import (
    CreatePartitionDialog,
    CreatePartitionWorker,
    DeleteWorker,
    DiskLayout,
    FormatDialog,
    FormatWorker,
    MoveDialog,
    MoveWorker,
)
from omadisk.resize import ResizeWorker
from omadisk.resize_dialog import ResizeDialog
from omadisk.wizard import WizardDialog


class ActionRunner:
    """Runs partition and drive actions, announces through operations."""

    def __init__(self, operations, refresh, show_status, parent=None):
        self.operations = operations
        self.refresh = refresh
        self.show_status = show_status
        self.parent = parent
        self.benchmark_worker: BenchmarkWorker | None = None
        self.resize_worker: ResizeWorker | None = None
        self.job_worker = None
        self.chain_runner: ChainRunner | None = None
        self.remount_part: Partition | None = None
        self._queue: list[tuple[str, object]] = []
        self._busy = False

    # -- upgrade / restart guard ---------------------------------
    # Elena: upgrading pauses whatever ops were running, and a
    # running disk operation is never killed mid-flight. Only
    # benchmark/chain workers can pause safely; anything else
    # running defers the upgrade, and a busy or waiting queue
    # defers the restart (queued starters are closures, they
    # cannot ride across a relaunch).

    @property
    def busy(self) -> bool:
        return self._busy

    @property
    def waiting_count(self) -> int:
        return len(self._queue)

    def _pausable_worker(self):
        return self.chain_runner or self.benchmark_worker

    def pause_pausable(self) -> bool:
        worker = self._pausable_worker()
        if worker is None or worker.paused:
            return False
        worker.pause()
        self.operations.set_paused(True)
        return True

    def resume_pausable(self) -> bool:
        worker = self._pausable_worker()
        if worker is None or not worker.paused:
            return False
        worker.resume()
        self.operations.set_paused(False)
        return True

    def upgrade_blocker(self) -> str | None:
        """Plain refusal when upgrading now would endanger ops."""
        if self._busy and self._pausable_worker() is None:
            return (
                "A disk operation is running and cannot pause "
                "safely, so the upgrade waits. Nothing changed; "
                "upgrade again when the queue is idle."
            )
        return None

    def restart_blocker(self) -> str | None:
        """Plain refusal when restarting now would drop ops."""
        if self._busy:
            return (
                "Operations are still running or paused, so "
                "omadisk will not restart over them. The new "
                "version is installed; finish or cancel the "
                "queue, then restart when ready."
            )
        if self._queue:
            return (
                f"{len(self._queue)} queued job(s) are waiting "
                "and cannot ride across a restart, so omadisk "
                "stays open. The new version is installed; run "
                "or clear the queue, then restart when ready."
            )
        return None

    def _enqueue(self, title: str, starter) -> None:
        """Append a job to the queue; nothing runs until Start."""
        self._queue.append((title, starter))
        self.operations.set_queue([t for t, _ in self._queue], running=self._busy)
        self.show_status(
            f"Queued: {title} ({len(self._queue)} waiting) — hit Apply."
            if not self._busy
            else f"Queued: {title} ({len(self._queue)} waiting)"
        )

    def _refresh_queue_ui(self) -> None:
        self.operations.set_queue([t for t, _ in self._queue], running=self._busy)

    def _queue_remove(self, index: int) -> None:
        if self._busy or not (0 <= index < len(self._queue)):
            return
        title, _starter = self._queue.pop(index)
        self._refresh_queue_ui()
        self.show_status(f"Removed from queue: {title}")

    def _queue_move(self, index: int, direction: int) -> None:
        target = index + direction
        if self._busy or not (0 <= index < len(self._queue)):
            return
        if not (0 <= target < len(self._queue)):
            return
        self._queue[index], self._queue[target] = (
            self._queue[target],
            self._queue[index],
        )
        self._refresh_queue_ui()

    def cancel_queue(self) -> None:
        if not self._busy and self._queue:
            count = len(self._queue)
            self._queue.clear()
            self._refresh_queue_ui()
            self.show_status(f"Queue cleared — {count} waiting job(s) dropped.")

    def start_queue(self) -> None:
        if self._busy or not self._queue:
            return
        # One authorization for the whole queue run.
        from omadisk.helper import HelperSession

        self._session = HelperSession()

        # Auto-release stale fstab entries first, inside the session.
        def cleanup():
            from omadisk.drives import DriveReader
            from omadisk.privileged import PrivilegedOps

            uuids = [
                part.uuid
                for drive in DriveReader().read()
                for part in drive.partitions
                if part.uuid
            ] + [
                child.uuid
                for drive in DriveReader().read()
                for part in drive.partitions
                for child in part.children
                if child.uuid
            ]
            PrivilegedOps.cleanup_fstab(uuids)
            self._job_finished()

        self._queue.insert(0, ("Clean stale fstab entries", cleanup))
        self._busy = True
        title, starter = self._queue.pop(0)
        self.operations.set_queue([t for t, _ in self._queue], running=True)
        self.show_status(f"Starting queue: {title}")
        starter()

    def _job_finished(self) -> None:
        if self._queue:
            title, starter = self._queue.pop(0)
            self.operations.set_queue([t for t, _ in self._queue], running=True)
            self.show_status(f"Next in queue: {title}")
            starter()
            return
        self._busy = False
        self.operations.set_queue([])
        session = getattr(self, "_session", None)
        if session is not None:
            session.close()
            self._session = None
        QTimer.singleShot(4000, self._idle_if_no_job)

    def rename(self, part: Partition) -> None:
        dialog = QDialog(self.parent)
        dialog.setWindowTitle(f"Rename /dev/{part.name}")
        dialog.setMinimumWidth(360)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("New label:"))
        entry = QLineEdit(part.label or "")
        entry.selectAll()
        layout.addWidget(entry)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        DialogButtons.theme(buttons, "Rename")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_label = entry.text()
        refusal = LabelGuard().rename_refusal(part, new_label)
        if refusal is not None:
            self.show_status(refusal)
            return
        result = LabelManager().rename(part, new_label)
        self.operations.setVisible(True)
        self.operations.finish_bar(
            "Done" if result.ok else "Failed", 100 if result.ok else 0
        )
        self.operations.show_result(result.message)
        QTimer.singleShot(4000, self._idle_if_no_job)
        self.refresh(result.message)

    def resize(self, part: Partition) -> None:
        dialog = ResizeDialog(part, self.parent)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_size = dialog.new_size_gib
        refusal = ResizeGuard().resize_refusal(part, new_size)
        if refusal is not None and "Unmount" in refusal:
            mountpoints = part.mountpoints or (
                [part.mountpoint] if part.mountpoint else []
            )
            if mountpoints and MountGuard().unmount_refusal(part) is None:
                if not self._confirm(
                    "Unmount, resize, mount again",
                    f"{part.fstype} resizes offline. Unmount "
                    f"{part.label or part.name} from {mountpoints[0]}, "
                    f"resize it to {new_size:.1f} GiB, then mount it again?",
                    "Resize",
                ):
                    return
                # Unmount at job start, not queue time: a queued resize
                # must not sit unmounted, and must not remount early.
                self._unmount_before_resize = part
                self.remount_part = part
                refusal = None
        if refusal is not None:
            self.show_status(refusal)
            return
        # A manually-unmounted fstab drive mounts back after resize too.
        if self.remount_part is None and MountGuard().fstab_mountpoint(part):
            self.remount_part = part

        def start_resize():
            # Re-read the partition: mountpoints move between queue and start.
            from omadisk.drives import DriveReader

            fresh = part
            for drive in DriveReader().read():
                for candidate in drive.partitions:
                    if candidate.name == part.name:
                        fresh = candidate
            if getattr(self, "_unmount_before_resize", None) is part:
                part_ref = fresh
                self._unmount_before_resize = None
                result = MountManager().run(part_ref, "unmount")
                if not result.ok:
                    self.show_status(result.message)
                    self._job_finished()
                    return
            self.resize_worker = ResizeWorker(
                part,
                new_size,
                self.parent,
                offline=self.remount_part is not None or not part.mountpoint,
            )
            self.resize_worker.finished_ok.connect(self._resize_done)
            self.resize_worker.failed.connect(self._resize_done)
            self.operations.setVisible(True)
            self.operations.show_job(
                f"Resizing {part.label or part.name} to {new_size:.1f} GiB"
            )
            self.operations.bar.setRange(0, 0)
            self.operations.bar.setFormat("Working…")
            self.resize_worker.start()

        self._enqueue(
            f"Resizing {part.label or part.name} to {new_size:.1f} GiB", start_resize
        )

    def _resize_done(self, message: str) -> None:
        if self.remount_part is not None:
            result = MountManager().run(self.remount_part, "mount")
            message = f"{message} {result.message}"
            self.remount_part = None
        self.operations.finish_bar("Done")
        self.operations.show_result(message)
        if self.resize_worker is not None:
            self.resize_worker.wait()
            self.resize_worker.deleteLater()
            self.resize_worker = None
        self.refresh(message)
        self._job_finished()

    def benchmark(self, part: Partition) -> None:
        def start_benchmark():
            self.benchmark_worker = BenchmarkWorker(
                part.path or f"/dev/{part.name}", self.parent
            )
            self.benchmark_worker.progress.connect(self.operations.set_progress)
            self.benchmark_worker.result_ready.connect(
                lambda device, mbps, mib: BenchmarkHistory().record(
                    device, part.label or part.name, mbps, mib
                )
            )
            self.benchmark_worker.finished_ok.connect(self._benchmark_done)
            self.benchmark_worker.failed.connect(self._benchmark_done)
            self.operations.show_job(f"Benchmarking /dev/{part.name} (read-only)")
            self.benchmark_worker.start()

        self._enqueue(f"Benchmarking /dev/{part.name}", start_benchmark)

    def toggle_benchmark_pause(self) -> None:
        worker = self.chain_runner or self.benchmark_worker
        if worker is None:
            return
        if worker.paused:
            worker.resume()
            self.operations.set_paused(False)
        else:
            worker.pause()
            self.operations.set_paused(True)

    def cancel_benchmark(self) -> None:
        if self.chain_runner is not None and self.chain_runner.isRunning():
            self.chain_runner.cancel()
        elif self.benchmark_worker is not None:
            self.benchmark_worker.cancel()

    def _benchmark_done(self, message: str) -> None:
        self.operations.show_result(message)
        self.show_status(message)
        if self.benchmark_worker is not None:
            self.benchmark_worker.wait()
            self.benchmark_worker.deleteLater()
            self.benchmark_worker = None
        self._job_finished()

    def move(self, part: Partition) -> None:
        if part.parent_name is None or not DiskLayout(part.parent_name).contains(part):
            self.show_status(
                "This volume lives inside another partition. "
                "Move the container instead."
            )
            return
        dialog = MoveDialog(part, self.parent)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        refusal = MoveGuard().move_refusal(part, dialog.shift_mib)
        if refusal is not None:
            self.show_status(refusal)
            return
        if not self._confirm(
            "Confirm move",
            f"Move {part.label or part.name} (/dev/{part.name}, {part.size}) "
            f"{dialog.shift_mib:+} MiB on /dev/{part.parent_name}?\n\n"
            "Every block is copied. Do not interrupt it.",
            "Move",
        ):
            return
        self._run_job(
            MoveWorker(part, dialog.shift_mib, self.parent),
            f"Moving {part.label or part.name} {dialog.shift_mib:+} MiB",
        )

    def format(self, part: Partition) -> None:
        dialog = FormatDialog(part, self.parent)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        refusal = FormatGuard().format_refusal(part, dialog.chosen_fstype)
        if refusal is not None:
            self.show_status(refusal)
            return
        if not self._confirm(
            "Confirm format",
            f"Format {part.label or part.name} (/dev/{part.name}, {part.size}) "
            f"as {dialog.chosen_fstype}"
            + (f" labeled {dialog.chosen_label}" if dialog.chosen_label else "")
            + "?\n\nEverything on it is erased. This cannot be undone.",
            "Format",
        ):
            return
        self._run_job(
            FormatWorker(part, dialog.chosen_fstype, dialog.chosen_label, self.parent),
            f"Formatting /dev/{part.name} as {dialog.chosen_fstype}",
        )

    def delete(self, part: Partition) -> None:
        refusal = DeleteGuard().delete_refusal(part)
        if refusal is not None:
            self.show_status(refusal)
            return
        mountpoints = part.mountpoints or ([part.mountpoint] if part.mountpoint else [])
        summary = (
            f"Delete {part.label or part.name} (/dev/{part.name}, "
            f"{part.size}, {part.fstype or 'unknown filesystem'})?"
            "\n\nEverything on it is erased and the space becomes "
            "free. This cannot be undone."
        )
        if mountpoints:
            if MountGuard().unmount_refusal(part) is not None:
                self.show_status(MountGuard().unmount_refusal(part))
                return
            summary = (
                f"Unmount {part.label or part.name} from {mountpoints[0]} "
                f"and delete it (/dev/{part.name}, {part.size})?"
                "\n\nEverything on it is erased and the space becomes "
                "free. This cannot be undone."
            )
        if not self._confirm("Confirm delete", summary, "Delete"):
            return
        # Unmount happens inside the helper at job start — no prompt here.
        self._run_job(
            DeleteWorker(part, self.parent),
            f"Deleting /dev/{part.name}",
        )

    def create_partition(self, drive: Drive) -> None:
        layout = DiskLayout(drive.name)
        gaps = layout.free_segments()
        if not gaps:
            shrunk = [
                part
                for part in drive.partitions
                if part.fs_size and part.fs_size != part.size
            ]
            if shrunk:
                part = shrunk[0]
                self.show_status(
                    f"{part.label or part.name}'s filesystem ({part.fs_size}) is "
                    f"smaller than its partition ({part.size}). Resize it to "
                    "the same size once more and the partition catches up, "
                    "freeing the space."
                )
            else:
                self.show_status(
                    f"No free space on /dev/{drive.name} — shrink a partition first."
                )
            return
        offset, free_bytes = max(gaps, key=lambda gap: gap[1])
        dialog = CreatePartitionDialog(drive.name, free_bytes, self.parent)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if not self._confirm(
            "Confirm create partition",
            f"Create a {dialog.size_mib} MiB {dialog.chosen_fstype} partition "
            f"in the free space on /dev/{drive.name}"
            + (f" labeled {dialog.chosen_label}" if dialog.chosen_label else "")
            + "?",
            "Create",
        ):
            return
        self._run_job(
            CreatePartitionWorker(
                drive.name,
                offset,
                dialog.size_mib * 1024 * 1024,
                layout.table_type,
                dialog.chosen_fstype,
                dialog.chosen_label,
                self.parent,
            ),
            f"Creating partition on /dev/{drive.name}",
        )

    def _confirm(self, title: str, summary: str, ok_text: str) -> bool:
        dialog = QDialog(self.parent)
        dialog.setWindowTitle(title)
        dialog.setMinimumWidth(400)
        layout = QVBoxLayout(dialog)
        label = QLabel(summary)
        label.setWordWrap(True)
        layout.addWidget(label)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        DialogButtons.theme(buttons, ok_text)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        return dialog.exec() == QDialog.DialogCode.Accepted

    def _run_job(self, worker, title: str) -> None:
        def start_job():
            self.job_worker = worker
            worker.finished_ok.connect(self._job_done)
            worker.failed.connect(self._job_done)
            self.operations.setVisible(True)
            self.operations.show_job(title)
            self.operations.bar.setRange(0, 0)
            self.operations.bar.setFormat("Working…")
            worker.start()

        self._enqueue(title, start_job)

    def _job_done(self, message: str) -> None:
        self.operations.finish_bar("Done")
        self.operations.show_result(message)
        self.show_status(message)
        if self.job_worker is not None:
            self.job_worker.wait()
            self.job_worker.deleteLater()
            self.job_worker = None
        self.chain_runner: ChainRunner | None = None
        self.remount_part: Partition | None = None
        self._queue: list[tuple[str, object]] = []
        self._busy = False
        self.operations.set_queue([])
        session = getattr(self, "_session", None)
        if session is not None:
            session.close()
            self._session = None
        QTimer.singleShot(4000, self._idle_if_no_job)
        self.refresh(message)

    def _idle_if_no_job(self) -> None:
        if self.benchmark_worker is None and self.job_worker is None:
            self.operations.show_idle()

    def wizard(self) -> None:
        dialog = WizardDialog(self.parent)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.chain is None:
            return
        chain = dialog.chain

        def start_chain():
            self.operations.setVisible(True)
            self.operations.show_job(chain.title)
            self.chain_runner = ChainRunner(chain, parent=self.parent)
            self.chain_runner.progress.connect(self.operations.set_progress)
            self.chain_runner.finished_ok.connect(self._chain_done)
            self.chain_runner.failed.connect(self._chain_failed)
            self.chain_runner.start()

        self._enqueue(chain.title, start_chain)

    def _chain_done(self, message: str) -> None:
        self.operations.finish_bar("Done")
        self.operations.show_result(message)
        self.chain_runner = None
        self.refresh(message)
        self._job_finished()

    def _chain_failed(self, message: str) -> None:
        self.operations.bar.setFormat("Stopped")
        self.operations.show_result(message)
        self.chain_runner = None
        self.refresh(message)
        # A failed job stops the queue: later jobs may depend on it.
        if self._queue:
            dropped = len(self._queue)
            self._queue.clear()
            self.operations.set_queue([])
            self.show_status(f"Queue stopped — {dropped} waiting job(s) dropped.")
        self._busy = False
        QTimer.singleShot(8000, self._idle_if_no_job)

    def change_mountpoint(self, part) -> None:
        from omadisk.mounts import MountGuard

        guard = MountGuard()
        current = guard.fstab_mountpoint(part) or part.mountpoint or ""
        dialog = QDialog(self.parent)
        dialog.setWindowTitle("Change mount point")
        dialog.setMinimumWidth(420)
        layout = QVBoxLayout(dialog)
        layout.addWidget(
            DialogText.wrapped(
                f"{part.label or part.name} mounts at {current or '—'}.\n"
                "Name the new mount point. fstab updates to match, "
                "with a backup, and the drive remounts there."
            )
        )
        entry = QLineEdit(current)
        entry.selectAll()
        layout.addWidget(entry)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        DialogButtons.theme(buttons, "Rename mount point")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new = entry.text().strip().rstrip("/") or "/"
        refusal = guard.mountpoint_refusal(part, new)
        if refusal is None:
            from omadisk.drives import DriveReader

            refusal = guard.mount_name_refusal(
                new, DriveReader().read(), except_uuid=part.uuid
            )
        if refusal is not None:
            self.show_status(refusal)
            return
        plan = {
            "steps": [
                {
                    "name": "Change mount point",
                    "action": "change_mountpoint",
                    "device": f"/dev/{part.name}",
                    "uuid": part.uuid or "",
                    "fstype": part.fstype or "auto",
                    "old": current,
                    "new": new,
                    "owner": getpass.getuser(),
                }
            ]
        }

        def start_rename():
            from omadisk.privileged import PrivilegedOps

            result = PrivilegedOps.run_plan(plan["steps"])
            message = "Mount point change did not report."
            ok = False
            for line in result.stdout.splitlines():
                try:
                    report = json.loads(line)
                except json.JSONDecodeError:
                    continue
                ok, message = report["ok"], report["message"]
            self.operations.finish_bar("Done" if ok else "Stopped", 100 if ok else 0)
            self.show_status(message)
            self._job_finished()

        self._enqueue(f"Renaming mount point to {new}", start_rename)

    def release_fstab(self, part) -> None:
        from omadisk.mounts import MountGuard

        mountpoint = MountGuard().fstab_mountpoint(part)
        if mountpoint is None or not part.uuid:
            self.show_status("This partition is not managed by fstab.")
            return
        dialog = QDialog(self.parent)
        dialog.setWindowTitle("Release from fstab")
        layout = QVBoxLayout(dialog)
        layout.addWidget(
            DialogText.wrapped(
                f"Remove the fstab entry for {mountpoint} and unmount it?\n"
                "It will no longer mount at boot. "
                "A backup is saved to /etc/fstab.omadisk-backup."
            )
        )
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        DialogButtons.theme(buttons, "Release")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        plan = {
            "steps": [
                {
                    "name": "Release from fstab",
                    "action": "release_fstab",
                    "uuid": part.uuid,
                    "mountpoint": mountpoint,
                }
            ]
        }

        def start_release():
            from omadisk.privileged import PrivilegedOps

            result = PrivilegedOps.run_plan(plan["steps"])
            message = "Release did not report."
            for line in result.stdout.splitlines():
                try:
                    message = json.loads(line)["message"]
                except json.JSONDecodeError, KeyError:
                    continue
            self.show_status(message)
            self._job_finished()

        self._enqueue(f"Releasing {mountpoint} from fstab", start_release)
