import sys


def main() -> None:
    # Imports stay inside main: the privileged helper imports
    # omadisk.helper under the system python as root, where Qt
    # may not exist. The package itself must import cleanly.
    if sys.argv[1:] == ["_helper"]:
        from omadisk.helper import PrivilegedHelper

        sys.exit(PrivilegedHelper.run())
    if sys.argv[1:] in (["--test"], ["test"]):
        from omadisk.cli import TestCommand

        sys.exit(TestCommand.run())
    if len(sys.argv) > 1:
        from omadisk.cli import Cli

        sys.exit(Cli.run(sys.argv[1:]))
    from PySide6.QtWidgets import QApplication

    from omadisk.theme import Theme
    from omadisk.window import MainWindow

    app = QApplication(sys.argv)
    app.setStyleSheet(Theme.load().stylesheet())
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
