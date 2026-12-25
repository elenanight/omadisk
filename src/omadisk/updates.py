import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import ClassVar


class Version:
    """A dotted version, compared piece by piece. v0.1.2 == 0.1.2."""

    def __init__(self, text: str) -> None:
        cleaned = text.strip().lstrip("vV")
        core, _, suffix = cleaned.partition("-")
        pieces = []
        for piece in core.split("."):
            digits = "".join(ch for ch in piece if ch.isdigit())
            pieces.append(int(digits) if digits else 0)
        while len(pieces) < 3:
            pieces.append(0)
        self.pieces = tuple(pieces)
        self.suffix = suffix
        self.text = cleaned

    def __lt__(self, other: Version) -> bool:
        if self.pieces != other.pieces:
            return self.pieces < other.pieces
        # A plain release is newer than its own pre-releases.
        return bool(self.suffix) and not other.suffix

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, Version)
            and self.pieces == other.pieces
            and self.suffix == other.suffix
        )

    def __str__(self) -> str:
        return self.text


@dataclass
class Release:
    """One published release, as the banner needs it."""

    version: Version
    tag: str
    url: str
    name: str = ""
    body: str = ""


class UpdateChecker:
    """One quiet look at GitHub releases. Silence when offline.

    This is the only network call omadisk makes: a plain GET of the
    latest-release record. No identifiers, no telemetry, nothing
    about the machine or its drives leaves with it.
    """

    API_URL: ClassVar[str] = (
        "https://api.github.com/repos/elenanight/omadisk/releases/latest"
    )
    REPO_URL: ClassVar[str] = "https://github.com/elenanight/omadisk"

    def __init__(self, fetch=None) -> None:
        self._fetch = fetch or self._fetch_latest

    @staticmethod
    def current_version() -> Version:
        try:
            return Version(version("omadisk"))
        except PackageNotFoundError:
            return Version("0.0.0")

    def _fetch_latest(self) -> dict:
        request = urllib.request.Request(
            self.API_URL,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"omadisk/{self.current_version()}",
            },
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    def latest_release(self) -> Release | None:
        """The newest release, or None if the check could not run."""
        try:
            data = self._fetch()
        except OSError, ValueError, urllib.error.URLError:
            return None
        return self.parse_release(data)

    @staticmethod
    def parse_release(data: dict) -> Release | None:
        tag = str(data.get("tag_name") or "").strip()
        if not tag:
            return None
        url = str(data.get("html_url") or UpdateChecker.REPO_URL + "/releases")
        return Release(
            version=Version(tag),
            tag=tag,
            url=url,
            name=str(data.get("name") or ""),
            body=str(data.get("body") or ""),
        )

    def newer_release(self) -> Release | None:
        release = self.latest_release()
        if release is not None and self.current_version() < release.version:
            return release
        return None


@dataclass
class UpgradePlan:
    """How this copy of omadisk can upgrade itself, in plain words."""

    kind: str  # "uv-tool", "git-checkout", or "unknown"
    commands: list[list[str]]
    explanation: str
    refusal: str | None = None


class Upgrader:
    """Detects the install method and builds the upgrade commands.

    Nothing runs until the person clicks Upgrade and confirms.
    A failed upgrade leaves the installed version untouched.
    """

    def __init__(
        self,
        package_dir: Path | None = None,
        executable: str | None = None,
        run=None,
    ) -> None:
        self.package_dir = package_dir or Path(__file__).resolve().parent
        self.executable = executable or sys.executable
        self._run = run or self._run_command

    @staticmethod
    def _run_command(command: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(command, capture_output=True, text=True, check=False)

    def repo_root(self) -> Path | None:
        """The git checkout root, when running from a source tree."""
        for parent in self.package_dir.parents:
            if (parent / ".git").exists() and (parent / "pyproject.toml").exists():
                return parent
        return None

    def is_uv_tool(self) -> bool:
        parts = Path(self.executable).parts + self.package_dir.parts
        return "uv" in parts and "tools" in parts

    def plan(self, release: Release) -> UpgradePlan:
        repo = self.repo_root()
        if repo is not None and not self.is_uv_tool():
            return self._git_plan(repo, release)
        if self.is_uv_tool():
            source = f"git+{UpdateChecker.REPO_URL}@{release.tag}"
            return UpgradePlan(
                kind="uv-tool",
                commands=[["uv", "tool", "install", "--force", source]],
                explanation=(
                    f"omadisk {release.version} installs over this copy "
                    "with uv. Restart omadisk afterwards to run it."
                ),
            )
        return UpgradePlan(
            kind="unknown",
            commands=[],
            explanation="",
            refusal=(
                "This copy of omadisk was not installed with uv or from "
                "a git checkout, so it cannot upgrade itself. Download "
                f"{release.version} from the release page instead."
            ),
        )

    def _git_plan(self, repo: Path, release: Release) -> UpgradePlan:
        status = self._run(["git", "-C", str(repo), "status", "--porcelain"])
        if status.returncode != 0:
            return UpgradePlan(
                kind="git-checkout",
                commands=[],
                explanation="",
                refusal="Could not read the git checkout, so nothing was changed.",
            )
        if status.stdout.strip():
            return UpgradePlan(
                kind="git-checkout",
                commands=[],
                explanation="",
                refusal=(
                    "The checkout has uncommitted changes. Commit or set "
                    "them aside first; upgrading will not touch your work."
                ),
            )
        return UpgradePlan(
            kind="git-checkout",
            commands=[
                ["git", "-C", str(repo), "fetch", "--tags", "origin"],
                ["git", "-C", str(repo), "pull", "--ff-only"],
                ["uv", "sync", "--project", str(repo)],
            ],
            explanation=(
                f"The checkout fast-forwards to the latest code "
                f"(including {release.version}) and uv syncs it. "
                "Restart omadisk afterwards to run it."
            ),
        )

    def execute(self, plan: UpgradePlan) -> tuple[bool, str]:
        """Run the plan's commands in order; stop at the first failure."""
        if plan.refusal is not None:
            return False, plan.refusal
        for command in plan.commands:
            result = self._run(command)
            if result.returncode != 0:
                detail = (result.stderr or result.stdout or "").strip()
                tail = detail.splitlines()[-1] if detail else "no details"
                return False, (
                    "Upgrade did not finish, and the installed version "
                    f"is unchanged. {' '.join(command[:3])} said: {tail}"
                )
        return True, "Upgrade finished. Restart omadisk to run the new version."


class Relauncher:
    """Starts a fresh omadisk so an upgrade can hand over.

    The command is this copy's own entry point, so uv-tool and
    checkout installs both relaunch the code they just upgraded
    to. The new process is detached; the caller closes the old
    instance only after the launch succeeds.
    """

    def __init__(self, argv=None, which=None, spawn=None) -> None:
        self.argv = list(argv if argv is not None else sys.argv)
        self._which = which or shutil.which
        self._spawn = spawn or self._spawn_detached

    @staticmethod
    def _spawn_detached(command: list[str]) -> None:
        subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )

    def command(self) -> list[str]:
        entry = self.argv[0] if self.argv else ""
        if entry and Path(entry).name.startswith("omadisk"):
            program = entry
        else:
            program = self._which("omadisk") or entry or "omadisk"
        return [program, *self.argv[1:]]

    def relaunch(self) -> tuple[bool, str]:
        try:
            self._spawn(self.command())
        except OSError as error:
            return False, (
                "The new version is installed, but omadisk could "
                f"not restart itself: {error}. This copy stays "
                "open; restart it by hand when ready."
            )
        return True, "Restarting omadisk."
