import threading
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QThread, Signal


@dataclass
class ChainStep:
    """One plotted step: what it says, and what it does."""

    name: str
    detail: str
    run: Callable[[], tuple[bool, str]]


class Chain:
    """An ordered plot of steps, shown whole before anything runs."""

    def __init__(self, title: str, steps: list[ChainStep]) -> None:
        self.title = title
        self.steps = steps

    def plot(self) -> list[str]:
        return [
            f"{index}. {step.name} — {step.detail}"
            for index, step in enumerate(self.steps, start=1)
        ]


class ChainRunner(QThread):
    """Runs a chain in order; stops cleanly on the first failure."""

    step_started = Signal(int, int, str)
    step_done = Signal(int, int, str)
    progress = Signal(int, str)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, chain: Chain, parent=None) -> None:
        super().__init__(parent)
        self.chain = chain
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

    def run(self) -> None:
        total = len(self.chain.steps)
        for index, step in enumerate(self.chain.steps, start=1):
            self._resume.wait()
            if self._cancelled:
                self.failed.emit(
                    f"Chain stopped before step {index} of {total}: {step.name}."
                )
                return
            self.step_started.emit(index, total, step.name)
            self.progress.emit(
                int((index - 1) / total * 100),
                f"Step {index} of {total}: {step.name}",
            )
            try:
                ok, message = step.run()
            except Exception as error:  # noqa: BLE001 — a step must never crash the chain
                ok, message = False, f"{step.name} failed: {error}"
            if not ok:
                self.failed.emit(
                    f"Step {index} of {total} failed — {message} "
                    "Later steps did not run."
                )
                return
            self.step_done.emit(index, total, message)
            self.progress.emit(
                int(index / total * 100), f"Step {index} of {total} done"
            )
        self.finished_ok.emit(f"{self.chain.title} complete — {total} steps.")
