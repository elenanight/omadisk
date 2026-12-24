from omadisk.fstab import Fstab


def make(tmp_path):
    path = tmp_path / "fstab"
    path.write_text(
        "UUID=root-1 / btrfs defaults 0 0\n"
        "UUID=games-1 /mnt/games ext4 defaults 0 2\n"
        "UUID=gone-1 /mnt/dev ext4 defaults 0 2\n"
    )
    return Fstab(path), path


def test_entries_and_add(tmp_path):
    fstab, path = make(tmp_path)
    assert fstab.entries()["games-1"] == "/mnt/games"
    assert fstab.add("new-1", "/mnt/projects", "ext4")
    assert not fstab.add("new-1", "/mnt/projects", "ext4")
    assert "UUID=new-1 /mnt/projects" in path.read_text()


def test_remove_and_cleanup(tmp_path):
    fstab, path = make(tmp_path)
    assert fstab.remove_uuid("games-1")
    assert not fstab.remove_uuid("games-1")
    removed = fstab.cleanup_stale(["root-1"])
    assert removed == ["/mnt/dev"]
    assert "/ " in path.read_text()


def test_rewrite_mountpoint(tmp_path):
    fstab, path = make(tmp_path)
    original = fstab.rewrite_mountpoint(
        "games-1", "/dev/sda1", "/mnt/Development", "ext4"
    )
    assert "/mnt/Development" in path.read_text()
    fstab.restore(original)
    assert "/mnt/games" in path.read_text()
