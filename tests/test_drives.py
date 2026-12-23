from omadisk.drives import DriveReader


class TestPartitionNumber:
    def test_partn_present(self):
        assert DriveReader._number({"name": "sdb2", "pkname": "sdb", "partn": 2}) == 2

    def test_partn_missing_derived_from_name(self):
        # Seen live: lsblk omits PARTN for sdb1 on the test USB.
        assert DriveReader._number({"name": "sdb1", "pkname": "sdb"}) == 1
        assert DriveReader._number({"name": "nvme0n1p2", "pkname": "nvme0n1"}) == 2

    def test_crypt_child_has_no_number(self):
        assert DriveReader._number({"name": "root", "pkname": "nvme0n1p2"}) is None
