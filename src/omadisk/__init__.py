import sys

from PySide6.QtWidgets import QApplication

from omadisk.cli import TestCommand
from omadisk.theme import Theme
from omadisk.window import MainWindow


def main() -> None:
    if sys.argv[1:] in (["--test"], ["test"]):
        sys.exit(TestCommand.run())
    app = QApplication(sys.argv)
    app.setStyleSheet(Theme.load().stylesheet())
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
