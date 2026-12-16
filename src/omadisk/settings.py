import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Settings:
    """omadisk preferences, saved under the user's config folder."""

    use_fahrenheit: bool = False

    @staticmethod
    def default_path() -> Path:
        return Path.home() / ".config" / "omadisk" / "settings.toml"

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or cls.default_path()
        try:
            with open(path, "rb") as handle:
                data = tomllib.load(handle)
        except (OSError, tomllib.TOMLDecodeError):
            return cls()
        return cls(use_fahrenheit=bool(data.get("use_fahrenheit", False)))

    def save(self, path: Path | None = None) -> None:
        path = path or self.default_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        value = "true" if self.use_fahrenheit else "false"
        path.write_text(f"use_fahrenheit = {value}\n")
