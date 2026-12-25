import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class BenchmarkRun:
    """One finished benchmark, remembered without identifiers.

    Keyed by device path plus label/model words only — never a
    serial or UUID (privacy law: those live in memory only).
    """

    device: str
    name: str
    when: str  # ISO local time
    mbps: float
    mib: int
    kind: str = "read"

    @property
    def when_words(self) -> str:
        try:
            moment = datetime.fromisoformat(self.when)
        except ValueError:
            return self.when
        return moment.strftime("%Y-%m-%d %H:%M")


class BenchmarkHistory:
    """Benchmark runs in one small JSON file, capped and quiet."""

    MAX_RUNS = 200
    MAX_PER_DEVICE = 50

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or self.default_path()

    @staticmethod
    def default_path() -> Path:
        return Path.home() / ".local" / "share" / "omadisk" / "benchmark-history.json"

    def runs(self, device: str | None = None) -> list[BenchmarkRun]:
        """Newest first, optionally only one device."""
        try:
            data = json.loads(self.path.read_text())
        except OSError, json.JSONDecodeError:
            return []
        if not isinstance(data, list):
            return []
        runs = []
        for entry in data:
            if not isinstance(entry, dict):
                continue
            try:
                runs.append(
                    BenchmarkRun(
                        device=str(entry["device"]),
                        name=str(entry.get("name", "")),
                        when=str(entry["when"]),
                        mbps=float(entry["mbps"]),
                        mib=int(entry["mib"]),
                        kind=str(entry.get("kind", "read")),
                    )
                )
            except KeyError, TypeError, ValueError:
                continue
        runs.sort(key=lambda run: run.when, reverse=True)
        if device:
            runs = [run for run in runs if run.device == device]
        return runs

    def record(
        self,
        device: str,
        name: str,
        mbps: float,
        mib: int,
        kind: str = "read",
        when: datetime | None = None,
    ) -> BenchmarkRun:
        run = BenchmarkRun(
            device=device,
            name=name,
            when=(when or datetime.now()).isoformat(timespec="seconds"),
            mbps=round(mbps, 1),
            mib=mib,
            kind=kind,
        )
        runs = [run, *self.runs()]
        # Cap per device first, then overall; newest survive.
        kept: list[BenchmarkRun] = []
        per_device: dict[str, int] = {}
        for candidate in runs:
            count = per_device.get(candidate.device, 0)
            if count >= self.MAX_PER_DEVICE:
                continue
            per_device[candidate.device] = count + 1
            kept.append(candidate)
            if len(kept) >= self.MAX_RUNS:
                break
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps([asdict(item) for item in kept], indent=1) + "\n"
        )
        return run

    @staticmethod
    def trend_words(runs: list[BenchmarkRun]) -> str:
        """One-line trend for a device's runs, oldest to newest."""
        if not runs:
            return "No benchmark runs recorded yet."
        ordered = list(reversed(runs))
        latest = ordered[-1]
        if len(ordered) == 1:
            return f"First recorded run: {latest.mbps:.0f} MB/s."
        first = ordered[0]
        best = max(run.mbps for run in ordered)
        blocks = "▁▂▃▄▅▆▇█"
        low = min(run.mbps for run in ordered)
        span = (best - low) or 1
        spark = "".join(
            blocks[min(7, int((run.mbps - low) / span * 7))] for run in ordered[-20:]
        )
        return (
            f"{len(ordered)} runs · first {first.mbps:.0f} MB/s · "
            f"best {best:.0f} MB/s · latest {latest.mbps:.0f} MB/s  {spark}"
        )
