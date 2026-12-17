from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class ActionsOverlay(QWidget):
    """A panel over the app listing actions for the selection."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("actionsOverlay")
        self.setVisible(False)

        panel = QWidget(self)
        panel.setObjectName("actionsPanel")
        panel.setMinimumWidth(340)
        self.layout = QVBoxLayout(panel)
        self.layout.setContentsMargins(20, 18, 20, 18)
        self.layout.setSpacing(8)
        self.title = QLabel("Actions")
        self.title.setObjectName("actionsTitle")
        title_font = self.title.font()
        title_font.setPointSize(15)
        title_font.setBold(True)
        self.title.setFont(title_font)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.layout.addWidget(self.title)
        self.panel = panel

    def show_actions(self, area, title: str, entries: list) -> None:
        self.title.setText(title)
        while self.layout.count() > 1:
            item = self.layout.takeAt(1)
            if item.widget() is not None:
                item.widget().deleteLater()
        for label, handler, refusal in entries:
            button = QPushButton(label)
            button.setObjectName("actionButton")
            button.setMinimumHeight(38)
            if refusal is not None:
                button.setEnabled(False)
                button.setToolTip(refusal)
            else:
                button.clicked.connect(lambda checked=False, h=handler: self._pick(h))
            self.layout.addWidget(button)
            if refusal is not None:
                reason = QLabel(refusal)
                reason.setObjectName("actionReason")
                reason.setWordWrap(True)
                self.layout.addWidget(reason)
        self.setGeometry(area)
        self.panel.adjustSize()
        panel_size = self.panel.size()
        self.panel.move(
            (area.width() - panel_size.width()) // 2,
            (area.height() - panel_size.height()) // 2,
        )
        self.setVisible(True)
        self.raise_()
        self.setFocus()

    def _pick(self, handler) -> None:
        self.setVisible(False)
        handler()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.setVisible(False)
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if not self.panel.geometry().contains(event.position().toPoint()):
            self.setVisible(False)
