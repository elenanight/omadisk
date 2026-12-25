from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QLabel, QVBoxLayout, QWidget


class KeybindsOverlay(QWidget):
    """A panel over the app listing every keyboard shortcut."""

    BINDS: tuple[tuple[str, str], ...] = (
        ("F5", "Refresh drives"),
        ("Enter", "Actions for selected drive or partition"),
        ("Alt+A", "Actions overlay"),
        ("Alt+B", "Benchmark overlay — pick a path, run, history"),
        ("Alt+W", "Wizard — plot a whole setup"),
        ("Alt+D", "Toggle details pane"),
        ("Alt+O", "Toggle operations strip"),
        ("Alt+M", "Updates and helper menu"),
        ("Alt+K", "This keybinds panel"),
        ("↑ / ↓", "Move through drives and partitions"),
        ("Esc", "Close this panel"),
    )

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("keybindsOverlay")
        self.setVisible(False)

        panel = QWidget(self)
        panel.setObjectName("keybindsPanel")
        layout = QVBoxLayout(panel)
        title = QLabel("Keyboard shortcuts")
        title_font = title.font()
        title_font.setPointSize(15)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        form = QFormLayout()
        for key, action in self.BINDS:
            key_label = QLabel(key)
            key_label.setObjectName("keybindKey")
            form.addRow(key_label, QLabel(action))
        layout.addLayout(form)
        self.panel = panel

    def show_over(self, area) -> None:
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

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.setVisible(False)
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        self.setVisible(False)
