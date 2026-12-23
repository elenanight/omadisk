import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from omadisk.drives import Partition
from omadisk.move_format import DiskLayout, DiskSegment, PartitionMap


def test_drag_shift_clamps_to_bounds():
    QApplication.instance() or QApplication([])
    part = Partition(
        name="sdb2",
        size="281M",
        fstype="ext4",
        mountpoint=None,
        parent_name="sdb",
        number=2,
        start_sectors=421888,
    )
    layout = DiskLayout.__new__(DiskLayout)
    layout.size_bytes = 490 * 1024 * 1024
    layout.segments = [
        DiskSegment("sdb1", "Projects2", 2048, 103 * 1024 * 1024),
        DiskSegment("sdb2", "Games", 421888, 281 * 1024 * 1024),
    ]
    widget = PartitionMap(layout, part)
    widget.resize(490, 72)
    # 49px right on a 490px/490MiB bar = +49 MiB, clamped by right edge
    assert widget.shift_for_drag(49, 490) == 3
    assert widget.shift_for_drag(-49, 490) == -49
    assert widget.shift_for_drag(-10000, 490) == -102
