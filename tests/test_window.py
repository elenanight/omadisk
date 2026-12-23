import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from omadisk.drives import Drive, DriveReader, Partition
from omadisk.window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _drive(mounted: bool) -> Drive:
    part = Partition(
        name="sdb2",
        size="281M",
        fstype="ext4",
        mountpoint="/mnt/games3" if mounted else None,
        mountpoints=["/mnt/games3"] if mounted else [],
        label="Games",
        uuid="abc",
        parent_name="sdb",
        number=2,
        start_sectors=409600,
    )
    return Drive(
        name="sdb",
        model="USB",
        size="490M",
        transport="usb",
        removable=True,
        partitions=[part],
    )


class TestActionsVerb:
    def test_mounted_partition_reads_unmount(self, app, monkeypatch):
        state = {"mounted": False}
        monkeypatch.setattr(
            DriveReader, "read", lambda self: [_drive(state["mounted"])]
        )
        window = MainWindow()
        window.show()
        top = window.tree.topLevelItem(0)
        window.tree.setCurrentItem(top.child(0))
        assert window.context_verb == "mount"
        # Mount state changes under the selection; opening actions
        # must re-read and tell the truth.
        state["mounted"] = True
        window._show_actions()
        assert window.context_verb == "unmount"
        labels = [b.text() for b in window.actions_overlay.buttons._buttons]
        assert any("Unmount" in label for label in labels)
        window.close()

    def test_refresh_defers_under_overlay(self, app, monkeypatch):
        monkeypatch.setattr(DriveReader, "read", lambda self: [_drive(True)])
        window = MainWindow()
        window.show()
        window.tree.setCurrentItem(window.tree.topLevelItem(0).child(0))
        window._show_actions()
        assert window.actions_overlay.isVisible()
        window.refresh()
        assert window._refresh_pending
        window.actions_overlay._pick()
        assert not window._refresh_pending
        window.close()


class TestSelectionStability:
    def test_row_stable_across_actions_and_refresh(self, app, monkeypatch):
        monkeypatch.setattr(DriveReader, "read", lambda self: [_drive(True)])
        window = MainWindow()
        window.show()
        window.tree.setCurrentItem(window.tree.topLevelItem(0).child(0))
        for _ in range(5):
            window._show_actions()
            window.refresh()  # watcher refresh landing mid-overlay
            current = window.tree.currentItem()
            assert current.data(0, 0x0100).name == "sdb2"
            window.actions_overlay._pick()
            current = window.tree.currentItem()
            assert current.data(0, 0x0100).name == "sdb2"
        window.close()


class TestContextMenuRow:
    def test_right_click_and_menu_key_keep_row(self, app, monkeypatch):
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QContextMenuEvent, QKeyEvent

        monkeypatch.setattr(DriveReader, "read", lambda self: [_drive(True)])
        window = MainWindow()
        window.show()
        app.processEvents()
        item = window.tree.topLevelItem(0).child(0)
        window.tree.setCurrentItem(item)
        rect = window.tree.visualItemRect(item)
        # Right-click context event at the row center
        app.sendEvent(
            window.tree.viewport(),
            QContextMenuEvent(
                QContextMenuEvent.Reason.Mouse,
                rect.center(),
                window.tree.viewport().mapToGlobal(rect.center()),
            ),
        )
        app.processEvents()
        assert (
            window.tree.currentItem().data(0, Qt.ItemDataRole.UserRole).name == "sdb2"
        )
        window.actions_overlay._pick()
        # Menu key
        app.sendEvent(
            window.tree.viewport(),
            QKeyEvent(
                QEvent.Type.KeyPress, Qt.Key.Key_Menu, Qt.KeyboardModifier.NoModifier
            ),
        )
        app.processEvents()
        assert (
            window.tree.currentItem().data(0, Qt.ItemDataRole.UserRole).name == "sdb2"
        )
        window.close()
