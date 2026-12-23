import json
import subprocess
from dataclasses import dataclass, field


@dataclass
class Partition:
    name: str
    size: str
    fstype: str | None
    mountpoint: str | None
    path: str | None = None
    free: str | None = None
    used_percent: str | None = None
    label: str | None = None
    uuid: str | None = None
    fs_size: str | None = None
    mountpoints: list[str] = field(default_factory=list)
    parent_name: str | None = None
    number: int | None = None
    start_sectors: int | None = None
    children: list[Partition] = field(default_factory=list)


@dataclass
class Drive:
    name: str
    model: str | None
    size: str
    transport: str | None = None
    serial: str | None = None
    removable: bool = False
    rotational: bool = False
    partitions: list[Partition] = field(default_factory=list)

    @property
    def kind(self) -> str:
        return "HDD" if self.rotational else "SSD"


class DriveReader:
    def read(self) -> list[Drive]:
        result = subprocess.run(
            [
                "lsblk",
                "--json",
                "-o",
                "NAME,PATH,PKNAME,PARTN,START,MODEL,SIZE,FSSIZE,TYPE,FSTYPE,MOUNTPOINTS,FSAVAIL,FSUSE%,LABEL,UUID,TRAN,SERIAL,RM,ROTA",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(result.stdout)
        drives = []
        for device in data["blockdevices"]:
            if device["type"] != "disk":
                continue
            if device["name"].startswith("zram"):
                continue
            if device["size"] in ("0B", "0"):
                continue
            drive = Drive(
                name=device["name"],
                model=device.get("model"),
                size=device["size"],
                transport=device.get("tran"),
                serial=device.get("serial"),
                removable=bool(device.get("rm")),
                rotational=bool(device.get("rota")),
            )
            for child in device.get("children", []):
                drive.partitions.append(self._partition(child))
            drives.append(drive)
        return drives

    @staticmethod
    def _number(node: dict) -> int | None:
        if node.get("partn"):
            return node["partn"]
        # lsblk sometimes omits PARTN (seen live on a USB partition);
        # derive it from the device name: sdb1 -> 1, nvme0n1p2 -> 2.
        name, parent = node["name"], node.get("pkname") or ""
        suffix = name.removeprefix(parent).removeprefix("p")
        return int(suffix) if suffix.isdigit() else None

    def _partition(self, node: dict) -> Partition:
        mountpoints = [m for m in node.get("mountpoints") or [] if m]
        return Partition(
            name=node["name"],
            size=node["size"],
            fstype=node.get("fstype"),
            mountpoint=mountpoints[0] if mountpoints else None,
            free=node.get("fsavail"),
            fs_size=node.get("fssize"),
            used_percent=node.get("fsuse%"),
            label=node.get("label"),
            uuid=node.get("uuid"),
            mountpoints=mountpoints,
            children=[self._partition(child) for child in node.get("children", [])],
            path=node.get("path"),
            parent_name=node.get("pkname"),
            number=self._number(node),
            start_sectors=node.get("start"),
        )
