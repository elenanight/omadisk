from PySide6.QtWidgets import QLabel


class DialogText:
    """Shared dialog label factory: descriptions always wrap."""

    @staticmethod
    def wrapped(text: str) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        return label
