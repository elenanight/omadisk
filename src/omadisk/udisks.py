import os
import re


class UDisks:
    """Names udisks2 objects the way udisks2 names them."""

    @staticmethod
    def object_path(device_path: str) -> str:
        real = os.path.realpath(device_path)
        name = os.path.basename(real)
        encoded = re.sub(
            r"[^A-Za-z0-9]",
            lambda match: f"_{ord(match.group()):02x}",
            name,
        )
        return f"/org/freedesktop/UDisks2/block_devices/{encoded}"
