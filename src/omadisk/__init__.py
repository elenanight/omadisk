import sys

from PySide6.QtWidgets import QApplication
from omadisk.window import MainWindow
from omadisk.theme import Theme


def main() -> None:
	app = QApplication(sys.argv)
	app.setStyleSheet(Theme.load().stylesheet())
	window = MainWindow()
	window.show()
	sys.exit(app.exec())
