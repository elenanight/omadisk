from PySide6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget


class OperationsStrip(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)

        self.label = QLabel("No operations running")
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(True)
        self.bar.setFormat("Idle")

        layout.addWidget(self.label)
        layout.addWidget(self.bar)
        self.setMaximumHeight(84)
        self.setVisible(False)

    def show_idle(self) -> None:
        self.label.setText("No operations running")
        self.bar.setValue(0)
        self.bar.setFormat("Idle")
