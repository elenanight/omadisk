import textwrap

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QPushButton, QWidget

from omadisk.drives import Partition


class ActionButtons(QWidget):
    """The one renderer for partition actions, wherever they appear."""

    def __init__(
        self,
        on_action=None,
        on_rename=None,
        on_resize=None,
        on_benchmark=None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.on_action = on_action
        self.on_rename = on_rename
        self.on_resize = on_resize
        self.on_benchmark = on_benchmark
        self.layout = QGridLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(8)

    def show_partition(self, part: Partition, action: str, refusal: str | None) -> None:
        self.show_entries(
            [
                (
                    action.capitalize(),
                    lambda: self.on_action(part, action) if self.on_action else None,
                    refusal,
                ),
                (
                    "Rename label",
                    lambda: self.on_rename(part) if self.on_rename else None,
                    None,
                ),
                (
                    "Resize",
                    lambda: self.on_resize(part) if self.on_resize else None,
                    None,
                ),
                (
                    "Benchmark",
                    lambda: self.on_benchmark(part) if self.on_benchmark else None,
                    None,
                ),
            ]
        )

    def show_entries(self, entries: list, on_pick=None) -> None:
        for row in range(self.layout.rowCount()):
            self.layout.setRowMinimumHeight(row, 0)
            self.layout.setRowStretch(row, 0)
        while self.layout.count():
            item = self.layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # Detach now, not deleteLater: stale buttons still in the
                # layout squish the new grid when the panel sizes itself.
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        glyphs = {
            "Mount": "\U000f024b",
            "Unmount": "\U000f024b",
            "Unlock": "\U000f033e",
            "Lock": "\U000f033e",
            "Rename label": "\uf040",
            "Resize": "\uf065",
            "Move": "\uf047",
            "Format": "\uf0a0",
            "Delete": "\uf1f8",
            "Create partition": "\uf067",
            "Eject": "\uf052",
            "Benchmark": "\uf0e4",
            "Detach": "\uf052",
            "Detach and delete file": "\uf1f8",
            "Release from fstab": "\uf0ce",
            "Change mount point": "\uf040",
        }
        danger_started = False
        self._buttons: list[QPushButton] = []
        row = 0
        column = 0
        for label, handler, refusal in entries:
            if label in ("Format", "Delete") and not danger_started:
                danger_started = True
                if column:
                    row += 1
                    column = 0
                separator = QFrame()
                separator.setObjectName("actionSeparator")
                separator.setFrameShape(QFrame.Shape.HLine)
                self.layout.addWidget(separator, row, 0, 1, 2)
                row += 1
            glyph = glyphs.get(label, "")
            caption = f"{glyph}  {label}" if glyph else label
            if refusal is not None:
                short = refusal
                for needle, brief in (
                    ("holds the running system", "Holds the running system"),
                    ("unlocked volume inside", "Use the volume inside"),
                    ("Lock it before", "Lock it first"),
                    ("part of the running system", "Running system"),
                    ("is mounted at", "Still mounted"),
                    ("Unmount", "Unmount first"),
                ):
                    if needle in refusal:
                        short = brief
                        break
                wrapped = "\n".join(textwrap.wrap(short, width=30))
                caption = f"{caption}\n{wrapped}"
            button = QPushButton(caption)
            button.setObjectName(
                "actionDanger"
                if label in ("Format", "Delete", "Detach and delete file")
                else "actionButton"
            )
            button.setFixedHeight(84 if refusal else 46)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            if label == "Benchmark":
                button.setToolTip("Read-only speed test. Nothing is written.")
            if refusal is not None:
                button.setEnabled(False)
                button.setToolTip(refusal)
            else:
                button.clicked.connect(
                    lambda checked=False, h=handler: self._pick(h, on_pick)
                )
            self.layout.setRowMinimumHeight(row, 84 if refusal else 46)
            self.layout.addWidget(button, row, column)
            if self._buttons:
                QWidget.setTabOrder(self._buttons[-1], button)
            self._buttons.append(button)
            column += 1
            if column > 1:
                column = 0
                row += 1

    def focus_first(self) -> None:
        for button in self._buttons:
            if button.isEnabled():
                button.setFocus()
                return

    def _pick(self, handler, on_pick) -> None:
        if on_pick is not None:
            on_pick()
        handler()
