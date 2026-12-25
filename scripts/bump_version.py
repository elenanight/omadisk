#!/usr/bin/env python3
"""Bump the omadisk version in its single source, pyproject.toml.

Usage:
    uv run python scripts/bump_version.py patch
    uv run python scripts/bump_version.py minor
    uv run python scripts/bump_version.py major
    uv run python scripts/bump_version.py 0.2.0

The bump lands on dev during release prep. It refuses to run on
main (main means released) and refuses a dirty tree unless
--allow-dirty is given. After rewriting pyproject.toml it runs
`uv lock` so uv.lock carries the same version in the same commit.
"""

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


class BumpError(Exception):
    """A refusal, in a sentence a person can act on."""


@dataclass(frozen=True, order=True)
class VersionNumber:
    major: int
    minor: int
    patch: int

    @classmethod
    def parse(cls, text):
        match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
        if not match:
            raise BumpError(
                f"{text!r} is not a version. Use patch, minor, major, "
                "or an explicit version like 0.2.0."
            )
        return cls(*(int(part) for part in match.groups()))

    def bumped(self, kind):
        if kind == "major":
            return VersionNumber(self.major + 1, 0, 0)
        if kind == "minor":
            return VersionNumber(self.major, self.minor + 1, 0)
        if kind == "patch":
            return VersionNumber(self.major, self.minor, self.patch + 1)
        raise BumpError(f"Unknown bump kind: {kind!r}.")

    def __str__(self):
        return f"{self.major}.{self.minor}.{self.patch}"


class VersionBumper:
    """Rewrites pyproject.toml, then re-locks uv.lock to match."""

    VERSION_LINE = re.compile(r'^version = "([^"]+)"$', re.MULTILINE)

    def __init__(self, root, runner=None):
        self.root = Path(root)
        self.pyproject = self.root / "pyproject.toml"
        self.runner = runner or self._run

    @staticmethod
    def _run(command, cwd):
        return subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, check=False
        )

    def _git(self, *args):
        result = self.runner(["git", *args], self.root)
        if result.returncode != 0:
            raise BumpError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
        return result.stdout.strip()

    def current_branch(self):
        return self._git("branch", "--show-current")

    def is_dirty(self):
        return bool(self._git("status", "--porcelain"))

    def ensure_allowed(self, allow_dirty=False):
        branch = self.current_branch()
        if branch == "main":
            raise BumpError(
                "Refusing to bump on main: main means released. "
                "Bump on dev during release prep instead."
            )
        if not branch:
            raise BumpError("Refusing to bump on a detached HEAD. Check out dev first.")
        if not allow_dirty and self.is_dirty():
            raise BumpError(
                "Refusing to bump with a dirty tree, so the version "
                "commit stays clean. Commit or stash first, or pass "
                "--allow-dirty."
            )

    def read_version(self):
        text = self.pyproject.read_text()
        match = self.VERSION_LINE.search(text)
        if not match:
            raise BumpError(f'No version = "X.Y.Z" line found in {self.pyproject}.')
        return VersionNumber.parse(match.group(1))

    def target_version(self, request, current):
        if request in ("patch", "minor", "major"):
            return current.bumped(request)
        target = VersionNumber.parse(request)
        if target <= current:
            raise BumpError(
                f"{target} is not newer than the current {current}. "
                "Versions only move forward."
            )
        return target

    def write_version(self, version):
        text = self.pyproject.read_text()
        new_text, count = self.VERSION_LINE.subn(
            f'version = "{version}"', text, count=1
        )
        if count != 1:
            raise BumpError(f'No version = "X.Y.Z" line found in {self.pyproject}.')
        self.pyproject.write_text(new_text)

    def sync_lock(self):
        result = self.runner(["uv", "lock"], self.root)
        if result.returncode != 0:
            raise BumpError(
                f"uv lock failed: {result.stderr.strip() or result.stdout.strip()}"
            )

    def bump(self, request, allow_dirty=False):
        self.ensure_allowed(allow_dirty=allow_dirty)
        current = self.read_version()
        target = self.target_version(request, current)
        original = self.pyproject.read_text()
        self.write_version(target)
        try:
            self.sync_lock()
        except BumpError:
            self.pyproject.write_text(original)
            raise
        return current, target


class BumpCommand:
    """Command-line face of VersionBumper."""

    LAW = (
        "Release law: the bump lands on dev during release prep, "
        "the suite goes green, the release is drafted from dev, "
        "the maintainer publishes, and only then does main update."
    )

    def __init__(self, root=None, bumper=None):
        self.root = Path(root) if root else Path(__file__).resolve().parent.parent
        self.bumper = bumper or VersionBumper(self.root)

    def run(self, argv=None):
        parser = argparse.ArgumentParser(
            description="Bump the omadisk version and re-lock uv.lock."
        )
        parser.add_argument("request", help="patch, minor, major, or an explicit X.Y.Z")
        parser.add_argument(
            "--allow-dirty",
            action="store_true",
            help="bump even with uncommitted changes",
        )
        args = parser.parse_args(argv)
        try:
            old, new = self.bumper.bump(args.request, allow_dirty=args.allow_dirty)
        except BumpError as error:
            print(error, file=sys.stderr)
            return 1
        print(f"omadisk {old} -> {new}")
        print("pyproject.toml updated, uv.lock re-locked to match.")
        print(self.LAW)
        return 0


if __name__ == "__main__":
    sys.exit(BumpCommand().run())
