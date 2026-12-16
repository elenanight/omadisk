import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from string import Template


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
    def load(cls) -> Theme:
        path = Path.home() / ".local/state/omarchy/current/theme/colors.toml"
        try:
            data = tomllib.loads(path.read_text())
        except OSError, tomllib.TOMLDecodeError:
            return cls()
        known = {field for field in cls.__dataclass_fields__}
        return cls(**{key: value for key, value in data.items() if key in known})

    def stylesheet(self) -> str:
        template = Template(Path(__file__).with_name("style.qss").read_text())
        return template.substitute(asdict(self))
