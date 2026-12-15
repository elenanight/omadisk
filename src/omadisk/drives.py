import json
import subprocess
from dataclasses import dataclass, field


@dataclass
class Partition:
	name: str
	size: str
	fstype: str | None
	mountpoint: str | None
	free: str | None = None
	used_percent: str | None = None
	label: str | None = None
	uuid: str | None = None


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
				"NAME,MODEL,SIZE,TYPE,FSTYPE,MOUNTPOINT,FSAVAIL,FSUSE%,LABEL,UUID,TRAN,SERIAL,RM,ROTA",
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
				drive.partitions.append(
					Partition(
						name=child["name"],
						size=child["size"],
						fstype=child.get("fstype"),
						mountpoint=child.get("mountpoint"),
						free=child.get("fsavail"),
						used_percent=child.get("fsuse%"),
						label=child.get("label"),
						uuid=child.get("uuid"),
					)
				)
			drives.append(drive)
		return drives
