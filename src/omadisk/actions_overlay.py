from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from omadisk.action_buttons import ActionButtons


class ActionsOverlay(QWidget):
    """A panel over the app listing actions for the selection."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("actionsOverlay")
        self.setVisible(False)

        panel = QWidget(self)
        panel.setObjectName("actionsPanel")
        panel.setFixedWidth(460)
        self.layout = QVBoxLayout(panel)
        self.layout.setContentsMargins(16, 14, 16, 14)
        self.layout.setSpacing(8)
        self.title = QLabel("Actions")
        self.title.setObjectName("actionsTitle")
        title_font = self.title.font()
        title_font.setPointSize(15)
        title_font.setBold(True)
        self.title.setFont(title_font)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setWordWrap(True)
        self.layout.addWidget(self.title)
        self.buttons = ActionButtons()
        self.layout.addWidget(self.buttons)
        self.panel = panel
        self.chip = QLabel(panel)
        self.chip.setObjectName("managedChip")
        self.chip.setVisible(False)

    def show_actions(
        self, area, title: str, entries: list, chip: str | None = None
    ) -> None:
        self.title.setText(title)
        self.buttons.show_entries(entries, on_pick=lambda: self.setVisible(False))
        self.setGeometry(area)
        self.panel.adjustSize()
        panel_size = self.panel.size()
        self.panel.move(
            (area.width() - panel_size.width()) // 2,
            (area.height() - panel_size.height()) // 2,
        )
        if chip:
            self.chip.setText(chip)
            self.chip.adjustSize()
            self.chip.move(self.panel.width() - self.chip.width() - 14, 12)
            self.chip.setVisible(True)
            self.chip.raise_()
        else:
            self.chip.setVisible(False)
        self.setVisible(True)
        self.raise_()
        self.buttons.focus_first()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.setVisible(False)
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if not self.panel.geometry().contains(event.position().toPoint()):
            self.setVisible(False)
