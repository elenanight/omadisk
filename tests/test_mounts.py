import getpass

import pytest

from omadisk.drives import Drive, Partition
from omadisk.mounts import (
    DeleteGuard,
    DriveGuard,
    FormatGuard,
    LabelGuard,
    MountGuard,
    MoveGuard,
    ResizeGuard,
)


class TestResizeGuard:
    def test_btrfs_shrink_while_mounted_allowed(self):
        part = PartitionFactory.make(
            fstype="btrfs",
            size="474.9G",
            free="125.8G",
            mountpoint="/",
            mountpoints=["/"],
        )
        assert ResizeGuard().resize_refusal(part, 420.0) is None

    def test_below_buffer_floor_refused(self):
        part = PartitionFactory.make(
            fstype="btrfs",
            size="474.9G",
            free="125.8G",
            mountpoint="/",
            mountpoints=["/"],
        )
        refusal = ResizeGuard().resize_refusal(part, 350.0)
        assert "safety buffer" in refusal

    def test_ext4_shrink_mounted_refused(self):
        part = PartitionFactory.make(
            fstype="ext4",
            size="100G",
            free="50G",
            mountpoint="/mnt/games",
            mountpoints=["/mnt/games"],
        )
        refusal = ResizeGuard().resize_refusal(part, 80.0)
        assert "unmounted" in refusal

    def test_xfs_never_shrinks(self):
        part = PartitionFactory.make(fstype="xfs", size="100G", free="50G")
        refusal = ResizeGuard().resize_refusal(part, 80.0)
        assert "never shrink" in refusal

    def test_luks_container_refused(self):
        part = PartitionFactory.make(fstype="crypto_LUKS", size="474.9G")
        refusal = ResizeGuard().resize_refusal(part, 420.0)
        assert "unlocked volume" in refusal


class TestLabelGuard:
    def test_ext4_rename_while_mounted_is_fine(self):
        part = PartitionFactory.make(
            fstype="ext4",
            mountpoint="/mnt/games",
            mountpoints=["/mnt/games"],
        )
        assert LabelGuard().rename_refusal(part, "Arcade") is None

    def test_vfat_must_unmount_first(self):
        part = PartitionFactory.make(
            fstype="vfat",
            mountpoint=PartitionFactory.removable_mount("VTOYEFI"),
            mountpoints=[PartitionFactory.removable_mount("VTOYEFI")],
        )
        refusal = LabelGuard().rename_refusal(part, "BOOT")
        assert "Unmount" in refusal

    def test_label_too_long(self):
        part = PartitionFactory.make(fstype="vfat")
        refusal = LabelGuard().rename_refusal(part, "THISLABELISWAYTOOLONG")
        assert "11 characters" in refusal

    def test_empty_label_refused(self):
        part = PartitionFactory.make(fstype="ext4")
        assert "empty" in LabelGuard().rename_refusal(part, "  ")


class DriveFactory:
    @staticmethod
    def make(**overrides) -> Drive:
        values = {
            "name": "sdb",
            "model": "USB Stick",
            "size": "57.7G",
            "removable": True,
            "partitions": [],
        }
        values.update(overrides)
        return Drive(**values)


class TestDriveGuard:
    def test_internal_drive_stays(self):
        drive = DriveFactory.make(removable=False)
        assert "internal drive" in DriveGuard().eject_refusal(drive)

    def test_mounted_partition_blocks_eject(self):
        part = PartitionFactory.make(
            mountpoint=PartitionFactory.removable_mount("Backups"),
            mountpoints=[PartitionFactory.removable_mount("Backups")],
        )
        drive = DriveFactory.make(partitions=[part])
        assert "still mounted" in DriveGuard().eject_refusal(drive)

    def test_clean_removable_drive_may_eject(self):
        part = PartitionFactory.make()
        drive = DriveFactory.make(partitions=[part])
        assert DriveGuard().eject_refusal(drive) is None


class PartitionFactory:
    """Builds fake partitions for tests, one sensible default at a time."""

    @staticmethod
    def make(**overrides) -> Partition:
        values = {
            "name": "sdb1",
            "size": "57.7G",
            "fstype": "exfat",
            "mountpoint": None,
        }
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
            "UUID=games-uuid  /mnt/games  ext4  defaults  0  2\n# a comment line\n"
        )
        return MountGuard(fstab_path=str(fstab))

    def test_boot_cannot_unmount(self, guard):
        part = PartitionFactory.make(
            name="nvme0n1p1", fstype="vfat", mountpoint="/boot"
        )
        assert "running system" in guard.unmount_refusal(part)

    def test_fstab_mount_can_unmount_and_remount(self, guard):
        part = PartitionFactory.make(
            name="sda1",
            fstype="ext4",
            mountpoint="/mnt/games",
            uuid="games-uuid",
        )
        assert guard.unmount_refusal(part) is None
        assert guard.fstab_mountpoint(part) == "/mnt/games"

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

    def test_locked_backup_cannot_lock_again(self, guard):
        part = PartitionFactory.make(name="sdc1", label="Backup", fstype="crypto_LUKS")
        assert "Already locked" in guard.lock_refusal(part)

    def test_system_volume_cannot_lock(self, guard):
        root = PartitionFactory.make(
            name="root",
            fstype="btrfs",
            mountpoint="/",
            mountpoints=["/"],
        )
        part = PartitionFactory.make(
            name="nvme0n1p2", fstype="crypto_LUKS", children=[root]
        )
        assert "running system" in guard.lock_refusal(part)

    def test_mounted_backup_cannot_lock(self, guard):
        volume = PartitionFactory.make(
            name="backups",
            fstype="ext4",
            mountpoint=PartitionFactory.removable_mount("Backups"),
            mountpoints=[PartitionFactory.removable_mount("Backups")],
        )
        part = PartitionFactory.make(
            name="sdc1",
            label="Backup",
            fstype="crypto_LUKS",
            children=[volume],
        )
        assert "Unmount it before locking" in guard.lock_refusal(part)


class TestMoveGuard:
    def test_mounted_partition_can_move(self):
        # Helper unmounts the drive and mounts back; no manual step.
        part = PartitionFactory.make(
            mountpoint="/mnt/games",
            mountpoints=["/mnt/games"],
            parent_name="sdb",
            number=1,
            start_sectors=2048,
        )
        assert MoveGuard().move_refusal(part, 100) is None

    def test_system_partition_cannot_move(self):
        part = PartitionFactory.make(
            mountpoint="/",
            mountpoints=["/"],
            parent_name="nvme0n1",
            number=2,
            start_sectors=2048,
        )
        assert "running system" in MoveGuard().move_refusal(part, 100)

    def test_unmounted_partition_can_move(self):
        part = PartitionFactory.make(
            mountpoint=None,
            mountpoints=[],
            parent_name="sdb",
            number=1,
            start_sectors=2048,
        )
        assert MoveGuard().move_refusal(part, 100) is None

    def test_zero_shift_refused(self):
        part = PartitionFactory.make(
            mountpoint=None,
            mountpoints=[],
            parent_name="sdb",
            number=1,
            start_sectors=2048,
        )
        assert MoveGuard().move_refusal(part, 0) is not None


class TestFormatGuard:
    def test_mounted_partition_cannot_format(self):
        part = PartitionFactory.make(
            mountpoint="/mnt/games", mountpoints=["/mnt/games"]
        )
        refusal = FormatGuard().format_refusal(part, "ext4")
        assert "Unmount" in refusal

    def test_unmounted_partition_can_format(self):
        part = PartitionFactory.make(mountpoint=None, mountpoints=[])
        assert FormatGuard().format_refusal(part, "ext4") is None


class TestDeleteGuard:
    def test_system_volume_cannot_delete(self):
        part = PartitionFactory.make(
            mountpoint="/", mountpoints=["/"], parent_name="nvme0n1", number=2
        )
        assert "running system" in DeleteGuard().delete_refusal(part)

    def test_nested_volume_cannot_delete(self):
        part = PartitionFactory.make(mountpoint=None, mountpoints=[])
        assert "container" in DeleteGuard().delete_refusal(part)

    def test_usb_partition_can_delete(self):
        part = PartitionFactory.make(
            mountpoint="/run/media/elena/Test",
            mountpoints=["/run/media/elena/Test"],
            parent_name="sdb",
            number=2,
        )
        assert DeleteGuard().delete_refusal(part) is None


class TestMountNameCheck:
    def _guard(self, tmp_path):
        fstab = tmp_path / "fstab"
        fstab.write_text("UUID=abc /mnt/games ext4 defaults 0 2\n")
        return MountGuard(str(fstab))

    def test_fstab_name_taken(self, tmp_path):
        assert "already used in fstab" in self._guard(tmp_path).mount_name_refusal("/mnt/games")

    def test_own_name_allowed(self, tmp_path):
        assert self._guard(tmp_path).mount_name_refusal("/mnt/games", except_uuid="abc") is None

    def test_live_mount_taken(self, tmp_path):
        from omadisk.drives import Drive, Partition
        part = Partition(name="sdb1", size="1G", fstype="ext4", mountpoint="/mnt/dev", label="Dev", uuid="xyz", mountpoints=["/mnt/dev"])
        drive = Drive(name="sdb", model=None, size="2G", transport="usb", serial=None, partitions=[part])
        refusal = self._guard(tmp_path).mount_name_refusal("/mnt/dev", [drive])
        assert "Dev is mounted there" in refusal

    def test_free_name_passes(self, tmp_path):
        assert self._guard(tmp_path).mount_name_refusal("/mnt/games3") is None
