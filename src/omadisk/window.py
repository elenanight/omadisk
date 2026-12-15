from PySide6.QtWidgets import QMainWindow, QTreeWidget, QTreeWidgetItem

from omadisk.drives import DriveReader


class MainWindow(QMainWindow):
	def __init__(self) -> None:
		super().__init__()
		self.setWindowTitle("omadisk")
		self.resize(960, 600)

		self.tree = QTreeWidget()
		self.tree.setHeaderLabels(["Device", "Size", "Free", "Filesystem", "Mounted at"])
		self.setCentralWidget(self.tree)
		self.refresh()

	def refresh(self) -> None:
		self.tree.clear()
		for drive in DriveReader().read():
			label = drive.model or drive.name
			top = QTreeWidgetItem([f"{label}  (/dev/{drive.name})", drive.size, "", "", ""])
			for part in drive.partitions:
				free = part.free or "—"
				if part.used_percent:
					free = f"{free} ({part.used_percent} used)"
				top.addChild(
					QTreeWidgetItem(
						[
							f"/dev/{part.name}",
							part.size,
							free,
							part.fstype or "—",
							part.mountpoint or "—",
						]
					)
				)
			self.tree.addTopLevelItem(top)
			top.setExpanded(True)
		self.tree.resizeColumnToContents(0)
