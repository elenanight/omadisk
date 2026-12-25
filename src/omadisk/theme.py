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

    # -- contrast-safe derivations --------------------------------
    # A changed Omarchy theme can hand us a dull accent that sits
    # almost on the background; painting it raw made the checked
    # Details button muddy. These derive readable colors from the
    # tokens instead of trusting them blindly.

    @staticmethod
    def _rgb(color: str) -> tuple[int, int, int]:
        digits = color.lstrip("#")
        if len(digits) == 3:
            digits = "".join(ch * 2 for ch in digits)
        try:
            value = int(digits[:6], 16)
        except ValueError:
            return (128, 128, 128)
        return (value >> 16 & 255, value >> 8 & 255, value & 255)

    @classmethod
    def _luminance(cls, color: str) -> float:
        def channel(raw: int) -> float:
            part = raw / 255
            return part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4

        red, green, blue = (channel(part) for part in cls._rgb(color))
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    @classmethod
    def contrast(cls, first: str, second: str) -> float:
        high, low = sorted(
            (cls._luminance(first), cls._luminance(second)), reverse=True
        )
        return (high + 0.05) / (low + 0.05)

    @classmethod
    def _mix(cls, color: str, toward: str, amount: float) -> str:
        start, end = cls._rgb(color), cls._rgb(toward)
        mixed = tuple(
            round(a + (b - a) * amount) for a, b in zip(start, end, strict=True)
        )
        red, green, blue = mixed
        return f"#{red:02x}{green:02x}{blue:02x}"

    def _readable_accent(self, minimum: float) -> str:
        """Accent nudged away from the background until readable."""
        if self.contrast(self.accent, self.background) >= minimum:
            return self.accent
        toward = "#ffffff" if self._luminance(self.background) < 0.5 else "#000000"
        for step in range(1, 21):
            candidate = self._mix(self.accent, toward, step / 20)
            if self.contrast(candidate, self.background) >= minimum:
                return candidate
        return toward

    @property
    def checked_background(self) -> str:
        """Checked top-bar fill: accent, but never dull on the bar."""
        return self._readable_accent(3.0)

    @property
    def on_checked(self) -> str:
        """Text on the checked fill, whichever token reads best."""
        candidates = ["#111111", "#ffffff", self.dark_background, self.foreground]
        return max(
            candidates, key=lambda color: self.contrast(color, self.checked_background)
        )

    @property
    def mnemonic_accent(self) -> str:
        """Alt-letter color, readable against the bar background."""
        return self._readable_accent(4.5)

    def stylesheet(self) -> str:
        template = Template(Path(__file__).with_name("style.qss").read_text())
        values = asdict(self)
        values["checked_background"] = self.checked_background
        values["on_checked"] = self.on_checked
        # Qt stylesheets cannot load data URIs, so the checkbox tick
        # ships as a package image and its path rides the template.
        values["checkbox_tick"] = Path(__file__).with_name("check.png").as_posix()
        return template.substitute(values)
