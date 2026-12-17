import sys

from PySide6.QtWidgets import QApplication

from omadisk.cli import Cli, TestCommand
from omadisk.theme import Theme
from omadisk.window import MainWindow


def main() -> None:
    if sys.argv[1:] == ["_helper"]:
        from omadisk.helper import PrivilegedHelper

        sys.exit(PrivilegedHelper.run())
    if sys.argv[1:] in (["--test"], ["test"]):
        sys.exit(TestCommand.run())
    if len(sys.argv) > 1:
        sys.exit(Cli.run(sys.argv[1:]))
    app = QApplication(sys.argv)
    app.setStyleSheet(Theme.load().stylesheet())
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
