from pathlib import Path


class Fstab:
    """Every /etc/fstab touch through one tested door.

    Reads are safe anywhere. Writes back up first, always.
    """

    OPTIONS = "defaults,nofail,x-systemd.device-timeout=10,noatime 0 2"

    def __init__(self, path: str | Path = "/etc/fstab") -> None:
        self.path = Path(path)
        self.backup_path = Path(str(path) + ".omadisk-backup")

    def text(self) -> str:
        try:
            return self.path.read_text()
        except OSError:
            return ""

    def entries(self) -> dict[str, str]:
        """UUID (or device) -> mountpoint."""
        found = {}
        for line in self.text().splitlines():
            parts = line.split()
            if len(parts) < 2 or line.lstrip().startswith("#"):
                continue
            key = parts[0].removeprefix("UUID=")
            found[key] = parts[1]
        return found

    def _write(self, text: str) -> None:
        self.backup_path.write_text(self.text())
        self.path.write_text(text)

    def add(self, uuid: str, mountpoint: str, fstype: str) -> bool:
        line = f"UUID={uuid} {mountpoint} {fstype} {self.OPTIONS}"
        if line in self.text():
            return False
        self._write(self.text().rstrip("\n") + "\n" + line + "\n")
        return True

    def remove_uuid(self, uuid: str) -> bool:
        lines = self.text().splitlines()
        kept = [l for l in lines if l.split()[:1] != [f"UUID={uuid}"]]
        if len(kept) == len(lines):
            return False
        self._write("\n".join(kept) + "\n")
        return True

    def cleanup_stale(self, known_uuids: list[str]) -> list[str]:
        """Release /mnt + /run/media entries whose UUID is gone."""
        known = set(known_uuids)
        kept, removed = [], []
        for line in self.text().splitlines():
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
        if removed:
            self._write("\n".join(kept) + "\n")
        return removed

    def rewrite_mountpoint(self, uuid: str, device: str, new: str, fstype: str) -> str:
        """Point uuid/device entry at new; add one if none exists."""
        original = self.text()
        lines, replaced = [], False
        for line in original.splitlines():
            parts = line.split()
            if parts[:1] in ([f"UUID={uuid}"], [device]):
                if not replaced:
                    lines.append(f"UUID={uuid} {new} {fstype} {self.OPTIONS}")
                    replaced = True
                continue
            lines.append(line)
        if not replaced:
            lines.append(f"UUID={uuid} {new} {fstype} {self.OPTIONS}")
        self._write("\n".join(lines) + "\n")
        return original

    def restore(self, original: str) -> None:
        self.path.write_text(original)
