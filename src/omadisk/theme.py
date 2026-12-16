import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Theme:
    mode: str = "dark"
    accent: str = "#7aa2f7"
    selection: str = "#283457"
    muted: str = "#565f89"
    background: str = "#1a1b26"
    dark_background: str = "#16161e"
    lighter_background: str = "#24283b"
    foreground: str = "#c0caf5"
    dark_foreground: str = "#a9b1d6"
    light_foreground: str = "#c0caf5"

    @classmethod
    def load(cls) -> "Theme":
        path = Path.home() / ".local/state/omarchy/current/theme/colors.toml"
        try:
            data = tomllib.loads(path.read_text())
        except OSError, tomllib.TOMLDecodeError:
            return cls()
        known = {field for field in cls.__dataclass_fields__}
        return cls(**{key: value for key, value in data.items() if key in known})

    def stylesheet(self) -> str:
        return f"""
		QMainWindow, QWidget {{
			background-color: {self.background};
			color: {self.foreground};
		}}
		QTreeWidget {{
			background-color: {self.dark_background};
			color: {self.foreground};
			border: 1px solid {self.muted};
			alternate-background-color: {self.lighter_background};
			font-size: 14px;
			outline: none;
		}}
		QTreeWidget::item {{
			padding: 5px 6px;
		}}
		QTreeWidget::item:hover {{
			background-color: {self.lighter_background};
		}}
		QTreeWidget::item:selected {{
			background-color: {self.selection};
			color: {self.foreground};
		}}
		QHeaderView::section {{
			background-color: {self.lighter_background};
			color: {self.light_foreground};
			border: none;
			border-right: 1px solid {self.muted};
			padding: 4px 8px;
		}}
		QProgressBar {{
			background-color: {self.dark_background};
			border: 1px solid {self.muted};
			border-radius: 4px;
			text-align: center;
			color: {self.foreground};
			height: 18px;
		}}
		QProgressBar::chunk {{
			background-color: {self.accent};
			border-radius: 3px;
		}}
		QToolBar {{
			background-color: {self.background};
			border: none;
			border-bottom: 1px solid {self.muted};
			padding: 4px 8px;
			spacing: 8px;
		}}
		QToolButton {{
			background-color: {self.lighter_background};
			color: {self.foreground};
			border: 1px solid {self.muted};
			border-radius: 4px;
			padding: 4px 12px;
		}}
		QToolButton:hover {{
			border-color: {self.accent};
			color: {self.accent};
		}}
		QStatusBar {{
			background-color: {self.dark_background};
			color: {self.dark_foreground};
			border-top: 1px solid {self.muted};
		}}
		QSplitter::handle {{
			background-color: {self.muted};
			width: 2px;
		}}
		QSplitter::handle:hover {{
			background-color: {self.accent};
		}}
		QPushButton {{
			background-color: {self.lighter_background};
			color: {self.foreground};
			border: 1px solid {self.muted};
			border-radius: 4px;
			padding: 2px 10px;
			text-align: left;
		}}
		QPushButton:hover {{
			border-color: {self.accent};
			color: {self.accent};
		}}
		QScrollBar:vertical {{
			background-color: {self.dark_background};
			width: 10px;
			margin: 0;
			border: none;
		}}
		QScrollBar::handle:vertical {{
			background-color: {self.muted};
			border-radius: 5px;
			min-height: 30px;
		}}
		QScrollBar::handle:vertical:hover {{
			background-color: {self.accent};
		}}
		QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
			height: 0;
		}}
		QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
			background: none;
		}}
		QScrollBar:horizontal {{
			background-color: {self.dark_background};
			height: 10px;
			margin: 0;
			border: none;
		}}
		QScrollBar::handle:horizontal {{
			background-color: {self.muted};
			border-radius: 5px;
			min-width: 30px;
		}}
		QScrollBar::handle:horizontal:hover {{
			background-color: {self.accent};
		}}
		QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
			width: 0;
		}}
		QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
			background: none;
		}}
		"""
