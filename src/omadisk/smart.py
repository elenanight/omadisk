import re
import subprocess
from dataclasses import dataclass


@dataclass
class SmartHealth:
    failing: bool
    temperature_c: float | None
    power_on_hours: int | None


class SmartReader:
    def read(self, serial: str | None) -> SmartHealth | None:
        if not serial:
            return None
        try:
            output = subprocess.run(
                ["udisksctl", "dump"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        except OSError, subprocess.CalledProcessError:
            return None
        block = self._drive_block(output, serial)
        if block is None:
            return None
        failing_field = self._field(block, "SmartFailing")
        warning = self._field(block, "SmartCriticalWarning")
        failing = failing_field == "true" or bool(warning)
        temp_k = self._field(block, "SmartTemperature")
        hours = self._field(block, "SmartPowerOnHours")
        return SmartHealth(
            failing=failing,
            temperature_c=float(temp_k) - 273.15 if temp_k else None,
            power_on_hours=int(hours) if hours else None,
        )

    def _drive_block(self, dump: str, serial: str) -> str | None:
        for block in dump.split("\n\n"):
            if "Serial:" in block and serial in block and "SmartTemperature" in block:
                return block
        return None

    def _field(self, block: str, name: str) -> str | None:
        match = re.search(rf"{name}:[^\S\n]+(\S+)", block)
        return match.group(1) if match else None
