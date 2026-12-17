from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QInputDialog, QLineEdit

from omadisk.benchmark import BenchmarkWorker
from omadisk.drives import Partition
from omadisk.labels import LabelManager
from omadisk.mounts import LabelGuard, ResizeGuard
from omadisk.resize import ResizeWorker
from omadisk.resize_dialog import ResizeDialog


class ActionRunner:
    """Runs partition and drive actions, announces through operations."""

    def __init__(self, operations, refresh, show_status, parent=None):
        self.operations = operations
        self.refresh = refresh
        self.show_status = show_status
        self.parent = parent
        self.benchmark_worker: BenchmarkWorker | None = None
        self.resize_worker: ResizeWorker | None = None

    def rename(self, part: Partition) -> None:
        new_label, accepted = QInputDialog.getText(
            self.parent,
            f"Rename /dev/{part.name}",
            "New label:",
            QLineEdit.EchoMode.Normal,
            part.label or "",
        )
        if not accepted:
            return
        refusal = LabelGuard().rename_refusal(part, new_label)
        if refusal is not None:
            self.show_status(refusal)
            return
        result = LabelManager().rename(part, new_label)
        self.operations.setVisible(True)
        self.operations.show_result(result.message)
        self.operations.bar.setValue(100 if result.ok else 0)
        self.operations.bar.setFormat("Done" if result.ok else "Failed")
        QTimer.singleShot(4000, self._idle_if_no_job)
        self.refresh(result.message)

    def resize(self, part: Partition) -> None:
        dialog = ResizeDialog(part, self.parent)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_size = dialog.new_size_gib
        refusal = ResizeGuard().resize_refusal(part, new_size)
        if refusal is not None:
            self.show_status(refusal)
            return
        self.resize_worker = ResizeWorker(part, new_size, self.parent)
        self.resize_worker.finished_ok.connect(self._resize_done)
        self.resize_worker.failed.connect(self._resize_done)
        self.operations.setVisible(True)
        self.operations.show_job(
            f"Resizing {part.label or part.name} to {new_size:.1f} GiB"
        )
        self.operations.bar.setRange(0, 0)
        self.operations.bar.setFormat("Working…")
        self.resize_worker.start()

    def _resize_done(self, message: str) -> None:
        self.operations.bar.setRange(0, 100)
        self.operations.bar.setValue(100)
        self.operations.bar.setFormat("Done")
        self.operations.show_result(message)
        QTimer.singleShot(4000, self._idle_if_no_job)
        if self.resize_worker is not None:
            self.resize_worker.wait()
            self.resize_worker.deleteLater()
            self.resize_worker = None
        self.refresh(message)

    def benchmark(self, part: Partition) -> None:
        if self.benchmark_worker is not None:
            self.show_status("A benchmark is already running.")
            return
        self.benchmark_worker = BenchmarkWorker(
            part.path or f"/dev/{part.name}", self.parent
        )
        self.benchmark_worker.progress.connect(self.operations.set_progress)
        self.benchmark_worker.finished_ok.connect(self._benchmark_done)
        self.benchmark_worker.failed.connect(self._benchmark_done)
        self.operations.show_job(f"Benchmarking /dev/{part.name} (read-only)")
        self.benchmark_worker.start()

    def toggle_benchmark_pause(self) -> None:
        if self.benchmark_worker is None:
            return
        if self.benchmark_worker.paused:
            self.benchmark_worker.resume()
            self.operations.set_paused(False)
        else:
            self.benchmark_worker.pause()
            self.operations.set_paused(True)

    def cancel_benchmark(self) -> None:
        if self.benchmark_worker is not None:
            self.benchmark_worker.cancel()

    def _benchmark_done(self, message: str) -> None:
        self.operations.show_result(message)
        self.show_status(message)
        if self.benchmark_worker is not None:
            self.benchmark_worker.wait()
            self.benchmark_worker.deleteLater()
            self.benchmark_worker = None
        QTimer.singleShot(4000, self._idle_if_no_job)

    def _idle_if_no_job(self) -> None:
        if self.benchmark_worker is None:
            self.operations.show_idle()
