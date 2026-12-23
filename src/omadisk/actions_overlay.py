from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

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
        self.title.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.title.setWordWrap(True)
        self.chips = QWidget()
        self.chips_layout = QHBoxLayout(self.chips)
        self.chips_layout.setContentsMargins(0, 0, 0, 0)
        self.chips_layout.setSpacing(6)
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 4)
        header.setSpacing(8)
        header.addWidget(self.title, 1)
        header.addWidget(self.chips, 0, Qt.AlignmentFlag.AlignTop)
        self.layout.addLayout(header)
        self.buttons = ActionButtons()
        self.layout.addWidget(self.buttons)
        self.panel = panel

    def show_actions(
        self, area, title: str, entries: list, chips: list | None = None
    ) -> None:
        self.title.setText(title)
        self.buttons.show_entries(entries, on_pick=self._pick)
        self.setGeometry(area)
        while self.chips_layout.count():
            item = self.chips_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        for chip_text in chips or []:
            chip = QLabel(chip_text)
            chip.setObjectName("managedChip")
            self.chips_layout.addWidget(chip)
        self.chips.setVisible(bool(chips))
        self.setVisible(True)
        self.buttons.layout.invalidate()
        self.layout.invalidate()
        self.layout.activate()
        hint = self.layout.sizeHint()
        self.panel.setFixedHeight(hint.height())
        self.panel.resize(460, hint.height())
        self.layout.activate()
        panel_size = self.panel.size()
        self.panel.move(
            (area.width() - panel_size.width()) // 2,
            (area.height() - panel_size.height()) // 2,
        )
        self.raise_()
        self.buttons.focus_first()

    on_close = None

    def _pick(self) -> None:
        self.setVisible(False)
        if self.on_close is not None:
            self.on_close()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._pick()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if not self.panel.geometry().contains(event.position().toPoint()):
            self.setVisible(False)
