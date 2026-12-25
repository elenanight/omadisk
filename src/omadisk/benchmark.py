import mmap
import os
import threading
import time

from PySide6.QtCore import QThread, Signal
from PySide6.QtDBus import QDBusConnection, QDBusInterface

from omadisk.udisks import UDisks


class BenchmarkWorker(QThread):
    """Read-only sequential benchmark through udisks2's benchmark door."""

    progress = Signal(int, str)
    finished_ok = Signal(str)
    # (device_path, mbps, mib_read) for benchmark history.
    result_ready = Signal(str, float, int)
    failed = Signal(str)

    SAMPLE_BYTES = 2 * 1024 * 1024 * 1024
    CHUNK_BYTES = 4 * 1024 * 1024

    def __init__(self, device_path: str, parent=None) -> None:
        super().__init__(parent)
        self.device_path = device_path
        self._resume = threading.Event()
        self._resume.set()
        self._cancelled = False

    def pause(self) -> None:
        self._resume.clear()

    def resume(self) -> None:
        self._resume.set()

    def cancel(self) -> None:
        self._cancelled = True
        self._resume.set()

    @property
    def paused(self) -> bool:
        return not self._resume.is_set()

    def _open_device(self) -> int:
        try:
            return os.open(self.device_path, os.O_RDONLY)
        except PermissionError:
            pass
        interface = QDBusInterface(
            "org.freedesktop.UDisks2",
            UDisks.object_path(self.device_path),
            "org.freedesktop.UDisks2.Block",
            QDBusConnection.systemBus(),
        )
        reply = interface.call("OpenForBenchmark", {})
        if reply.errorName():
            raise OSError(reply.errorMessage() or reply.errorName())
        descriptor = reply.arguments()[0]
        return os.dup(descriptor.fileDescriptor())

    def run(self) -> None:
        try:
            fd = self._open_device()
        except OSError as error:
            self.failed.emit(f"Benchmark could not start: {error}")
            return

        done = 0
        started = time.monotonic()
        buffer = mmap.mmap(-1, self.CHUNK_BYTES)
        try:
            while done < self.SAMPLE_BYTES:
                self._resume.wait()
                if self._cancelled:
                    self.failed.emit("Benchmark cancelled.")
                    return
                read = os.readv(fd, [buffer])
                if read == 0:
                    break
                done += read
                elapsed = time.monotonic() - started
                rate = done / elapsed if elapsed else 0
                remaining = (self.SAMPLE_BYTES - done) / rate if rate else 0
                percent = done * 100 // self.SAMPLE_BYTES
                self.progress.emit(
                    percent,
                    f"{percent}% · {rate / 1_000_000:.0f} MB/s · "
                    f"{elapsed:.0f}s elapsed · {remaining:.0f}s left",
                )
        except OSError as error:
            self.failed.emit(f"Benchmark failed: {error}")
            return
        finally:
            buffer.close()
            os.close(fd)

        elapsed = time.monotonic() - started
        average = done / elapsed / 1_000_000 if elapsed else 0
        self.result_ready.emit(self.device_path, average, done // (1024 * 1024))
        self.finished_ok.emit(
            f"Benchmark {self.device_path}: {average:.0f} MB/s average "
            f"over {done // (1024 * 1024)} MiB read."
        )
