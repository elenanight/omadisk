import getpass
import pytest

from omadisk.drives import Partition
from omadisk.mounts import MountGuard


class PartitionFactory:
	"""Builds fake partitions for tests, one sensible default at a time."""

	@staticmethod
	def make(**overrides) -> Partition:
		values = dict(
			name="sdb1",
			size="57.7G",
			fstype="exfat",
			mountpoint=None,
		)
		values.update(overrides)
		return Partition(**values)

	@staticmethod
	def removable_mount(label: str) -> str:
		return f"/run/media/{getpass.getuser()}/{label}"


class TestMountGuard:
	@pytest.fixture
	def guard(self, tmp_path) -> MountGuard:
		fstab = tmp_path / "fstab"
		fstab.write_text(
			"UUID=games-uuid  /mnt/games  ext4  defaults  0  2\n" "# a comment line\n"
		)
		return MountGuard(fstab_path=str(fstab))

	def test_boot_cannot_unmount(self, guard):
		part = PartitionFactory.make(
			name="nvme0n1p1", fstype="vfat", mountpoint="/boot"
		)
		assert "running system" in guard.unmount_refusal(part)

	def test_fstab_mount_is_left_alone(self, guard):
		part = PartitionFactory.make(
			name="sda1",
			fstype="ext4",
			mountpoint="/mnt/games",
			uuid="games-uuid",
		)
		assert "fstab" in guard.unmount_refusal(part)

	def test_backup_luks_must_unlock_first(self, guard):
		part = PartitionFactory.make(name="sdc1", label="Backup", fstype="crypto_LUKS")
		assert "Unlock it first" in guard.mount_refusal(part)

	def test_already_mounted_cannot_mount(self, guard):
		part = PartitionFactory.make(
			label="Backups",
			mountpoint=PartitionFactory.removable_mount("Backups"),
		)
		assert "Already mounted" in guard.mount_refusal(part)

	def test_plain_partition_may_mount(self, guard):
		part = PartitionFactory.make(label="Backups")
		assert guard.mount_refusal(part) is None

	def test_plain_partition_may_unmount(self, guard):
		part = PartitionFactory.make(
			label="Backups",
			mountpoint=PartitionFactory.removable_mount("Backups"),
		)
		assert guard.unmount_refusal(part) is None

	def test_swap_has_nothing_to_mount(self, guard):
		part = PartitionFactory.make(fstype="swap")
		assert "no filesystem" in guard.mount_refusal(part)

	def test_root_volume_cannot_unmount(self, guard):
		part = PartitionFactory.make(
			name="root",
			fstype="btrfs",
			mountpoint="/run/omarchy-boot/top",
			mountpoints=["/run/omarchy-boot/top", "/home", "/"],
		)
		assert "running system" in guard.unmount_refusal(part)
