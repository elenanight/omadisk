from omadisk.udisks import UDisks


class TestObjectPath:
    def test_plain_partition(self):
        assert UDisks.object_path("/dev/nvme0n1p2") == (
            "/org/freedesktop/UDisks2/block_devices/nvme0n1p2"
        )

    def test_mapper_dash_is_encoded(self):
        assert UDisks.object_path("/dev/dm-0") == (
            "/org/freedesktop/UDisks2/block_devices/dm_2d0"
        )
