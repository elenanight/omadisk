import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Settings:
    """omadisk preferences, saved under the user's config folder."""

    use_fahrenheit: bool = False
    # The newest release the update banner already announced, so
    # the same version never nags twice.
    last_notified_version: str = ""
    # First-run helper install was declined; ask no more, the
    # top-bar menu still offers it.
    polkit_declined: bool = False

    @staticmethod
    def default_path() -> Path:
        return Path.home() / ".config" / "omadisk" / "settings.toml"

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        path = path or cls.default_path()
        try:
            with open(path, "rb") as handle:
                data = tomllib.load(handle)
        except OSError, tomllib.TOMLDecodeError:
            return cls()
        return cls(
            use_fahrenheit=bool(data.get("use_fahrenheit", False)),
            last_notified_version=str(data.get("last_notified_version", "")),
            polkit_declined=bool(data.get("polkit_declined", False)),
        )

    def save(self, path: Path | None = None) -> None:
        path = path or self.default_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        fahrenheit = "true" if self.use_fahrenheit else "false"
        declined = "true" if self.polkit_declined else "false"
        notified = self.last_notified_version.replace('"', "")
        path.write_text(
            f"use_fahrenheit = {fahrenheit}\n"
            f'last_notified_version = "{notified}"\n'
            f"polkit_declined = {declined}\n"
        )
