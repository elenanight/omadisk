import json
import re
import subprocess
from dataclasses import dataclass, field


@dataclass
class SmartHealth:
    failing: bool
    temperature_c: float | None
    power_on_hours: int | None


@dataclass
class SmartAttribute:
    """One SMART attribute row, in plain words."""

    attr_id: int | None
    name: str
    value: int | None
    worst: int | None
    threshold: int | None
    raw: str
    status: str  # "ok", "warning", or "failing"

    @property
    def plain_name(self) -> str:
        return self.name.replace("-", " ").strip().capitalize()


# Attributes whose raw count above zero deserves a warning even
# when the normalized value still looks comfortable.
WATCH_RAW_IDS = {5, 187, 197, 198}


def attribute_status(
    attr_id: int | None,
    value: int | None,
    worst: int | None,
    threshold: int | None,
    raw_number: int | None,
) -> str:
    if threshold and value is not None and value <= threshold:
        return "failing"
    if attr_id in WATCH_RAW_IDS and raw_number:
        return "warning"
    if threshold and worst is not None and worst <= threshold:
        return "warning"
    return "ok"


@dataclass
class SmartReport:
    """Full SMART picture for one drive: verdict plus every row."""

    health: SmartHealth
    attributes: list[SmartAttribute] = field(default_factory=list)
    kind: str = ""  # "ata", "nvme", or "" when only summary known
    failed_in_past: int = 0
    bad_sectors: int = 0
    selftest_status: str = ""

    @property
    def verdict(self) -> str:
        if self.health.failing or any(
            attr.status == "failing" for attr in self.attributes
        ):
            return "failing"
        if (
            self.failed_in_past
            or self.bad_sectors
            or any(attr.status == "warning" for attr in self.attributes)
        ):
            return "warning"
        return "passing"

    @property
    def verdict_words(self) -> str:
        return {
            "passing": "Passing — no SMART trouble reported.",
            "warning": "Warning — SMART sees wear worth watching. "
            "Keep backups current.",
            "failing": "Failing — SMART says this drive is in trouble. "
            "Back up now and plan a replacement.",
        }[self.verdict]


class SmartReader:
    def read(self, serial: str | None) -> SmartHealth | None:
        report = self._summary(serial)
        return report.health if report else None

    def read_detail(self, serial: str | None) -> SmartReport | None:
        """Summary plus the full attribute table, when the drive
        offers one through udisks2 (ATA or NVMe)."""
        if not serial:
            return None
        dump = self._dump()
        if dump is None:
            return None
        report = self._summary_from_dump(dump, serial)
        if report is None:
            return None
        path = self._drive_path(dump, serial)
        if path:
            attributes = self._ata_attributes(path)
            if attributes:
                report.attributes = attributes
                report.kind = "ata"
            else:
                attributes = self._nvme_attributes(path)
                if attributes:
                    report.attributes = attributes
                    report.kind = "nvme"
        return report

    # -- summary from udisksctl dump --------------------------------

    def _summary(self, serial: str | None) -> SmartReport | None:
        if not serial:
            return None
        dump = self._dump()
        if dump is None:
            return None
        return self._summary_from_dump(dump, serial)

    def _summary_from_dump(self, dump: str, serial: str) -> SmartReport | None:
        block = self._drive_block(dump, serial)
        if block is None:
            return None
        failing_field = self._field(block, "SmartFailing")
        warning = self._field(block, "SmartCriticalWarning")
        failing = failing_field == "true" or bool(warning)
        temp_k = self._field(block, "SmartTemperature")
        hours = self._field(block, "SmartPowerOnHours")
        if hours is None:
            seconds = self._field(block, "SmartPowerOnSeconds")
            hours = str(int(seconds) // 3600) if seconds else None
        health = SmartHealth(
            failing=failing,
            temperature_c=float(temp_k) - 273.15 if temp_k else None,
            power_on_hours=int(hours) if hours else None,
        )
        return SmartReport(
            health=health,
            failed_in_past=int(
                self._field(block, "SmartNumAttributesFailedInThePast") or 0
            ),
            bad_sectors=int(self._field(block, "SmartNumBadSectors") or 0),
            selftest_status=self._field(block, "SmartSelftestStatus") or "",
        )

    def _dump(self) -> str | None:
        try:
            return subprocess.run(
                ["udisksctl", "dump"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        except OSError, subprocess.CalledProcessError:
            return None

    def _drive_block(self, dump: str, serial: str) -> str | None:
        for block in dump.split("\n\n"):
            if "Serial:" in block and serial in block and "SmartTemperature" in block:
                return block
        return None

    def _drive_path(self, dump: str, serial: str) -> str | None:
        """Object path of the drive with this serial. The serial is
        matched in memory only; it is never stored or logged."""
        current = None
        for line in dump.splitlines():
            header = re.match(r"^(/org/freedesktop/UDisks2/drives/\S+):$", line)
            if header:
                current = header.group(1)
            elif current and line.strip().startswith("Serial:"):
                if serial in line:
                    return current
                current = None
        return None

    def _field(self, block: str, name: str) -> str | None:
        match = re.search(rf"{name}:[^\S\n]+(\S+)", block)
        return match.group(1) if match else None

    # -- attribute tables through busctl ----------------------------

    def _busctl_attributes(self, path: str, interface: str) -> object | None:
        try:
            output = subprocess.run(
                [
                    "busctl",
                    "--system",
                    "--json=short",
                    "call",
                    "org.freedesktop.UDisks2",
                    path,
                    interface,
                    "SmartGetAttributes",
                    "a{sv}",
                    "0",
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=15,
            ).stdout
            return json.loads(output)["data"][0]
        except (
            OSError,
            subprocess.CalledProcessError,
            subprocess.TimeoutExpired,
            json.JSONDecodeError,
            KeyError,
            IndexError,
        ):
            return None

    def _ata_attributes(self, path: str) -> list[SmartAttribute]:
        rows = self._busctl_attributes(path, "org.freedesktop.UDisks2.Drive.Ata")
        if not isinstance(rows, list):
            return []
        attributes = []
        for row in rows:
            # (id, name, flags, value, worst, threshold, pretty,
            #  pretty_unit, expansion)
            attr_id, name = row[0], row[1]
            value, worst, threshold = row[3], row[4], row[5]
            pretty, unit = row[6], row[7]
            attributes.append(
                SmartAttribute(
                    attr_id=attr_id,
                    name=name,
                    value=value,
                    worst=worst,
                    threshold=threshold,
                    raw=self._pretty_words(pretty, unit),
                    status=attribute_status(attr_id, value, worst, threshold, pretty),
                )
            )
        return attributes

    @staticmethod
    def _pretty_words(pretty: int, unit: int) -> str:
        # udisks2 pretty units: 1 count, 2 milliseconds,
        # 3 sectors, 4 millikelvin, 7 bytes.
        if unit == 2:
            hours = pretty / 3_600_000
            return f"{hours:,.0f} hours" if hours >= 1 else f"{pretty:,} ms"
        if unit == 3:
            return f"{pretty:,} sectors"
        if unit == 4:
            return f"{pretty / 1000 - 273.15:.0f}°C"
        if unit == 7:
            return f"{pretty / 1_000_000_000_000:,.2f} TB"
        return f"{pretty:,}"

    def _nvme_attributes(self, path: str) -> list[SmartAttribute]:
        data = self._busctl_attributes(path, "org.freedesktop.UDisks2.NVMe.Controller")
        if not isinstance(data, dict):
            return []

        def number(key: str) -> int | None:
            entry = data.get(key)
            return entry["data"] if isinstance(entry, dict) else None

        rows: list[SmartAttribute] = []

        def add(name, value, worst, threshold, raw, status="ok"):
            rows.append(
                SmartAttribute(None, name, value, worst, threshold, raw, status)
            )

        spare, spare_thresh = number("avail_spare"), number("spare_thresh")
        if spare is not None:
            status = (
                "failing"
                if spare_thresh is not None and spare <= spare_thresh
                else "ok"
            )
            add(
                "available-spare",
                spare,
                None,
                spare_thresh,
                f"{spare}% spare blocks left",
                status,
            )
        used = number("percent_used")
        if used is not None:
            add(
                "percent-used",
                used,
                None,
                100,
                f"{used}% of rated life used",
                "warning" if used >= 90 else "ok",
            )
        for key, name in (
            ("total_data_read", "total-data-read"),
            ("total_data_written", "total-data-written"),
        ):
            amount = number(key)
            if amount is not None:
                add(name, None, None, None, f"{amount / 1e12:,.2f} TB")
        for key, name, warn in (
            ("power_cycles", "power-cycles", False),
            ("unsafe_shutdowns", "unsafe-shutdowns", False),
            ("media_errors", "media-errors", True),
            ("num_err_log_entries", "error-log-entries", False),
        ):
            amount = number(key)
            if amount is not None:
                add(
                    name,
                    None,
                    None,
                    None,
                    f"{amount:,}",
                    "warning" if warn and amount else "ok",
                )
        sensors = data.get("temp_sensors", {}).get("data", [])
        warmest = max([s for s in sensors if s], default=None)
        if warmest:
            add(
                "temperature",
                None,
                None,
                None,
                f"{warmest - 273:.0f}°C warmest sensor",
            )
        return rows
