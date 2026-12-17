from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QDialogButtonBox


class DialogButtons:
    """Themes a dialog button box: no stock icons, Omarchy colors."""

    @staticmethod
    def theme(buttons: QDialogButtonBox, ok_text: str) -> None:
        ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        ok_button.setText(ok_text)
        ok_button.setIcon(QIcon())
        cancel_button.setIcon(QIcon())
        ok_button.setObjectName("dialogOk")
        cancel_button.setObjectName("dialogCancel")
