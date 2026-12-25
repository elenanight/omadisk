import importlib.util
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "bump_version.py"
spec = importlib.util.spec_from_file_location("bump_version", SCRIPT)
bump_version = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bump_version)

BumpError = bump_version.BumpError
VersionBumper = bump_version.VersionBumper
VersionNumber = bump_version.VersionNumber


class FakeRunner:
    """Stands in for git and uv; records every command."""

    def __init__(self, branch="dev", dirty=False, lock_fails=False):
        self.branch = branch
        self.dirty = dirty
        self.lock_fails = lock_fails
        self.commands = []

    def __call__(self, command, cwd):
        self.commands.append(command)
        if command[:2] == ["git", "branch"]:
            return subprocess.CompletedProcess(command, 0, self.branch, "")
        if command[:2] == ["git", "status"]:
            out = " M README.md" if self.dirty else ""
            return subprocess.CompletedProcess(command, 0, out, "")
        if command == ["uv", "lock"]:
            if self.lock_fails:
                return subprocess.CompletedProcess(command, 1, "", "no network")
            return subprocess.CompletedProcess(command, 0, "Resolved", "")
        raise AssertionError(f"unexpected command: {command}")


def make_bumper(tmp_path, runner=None, version="0.1.2"):
    (tmp_path / "pyproject.toml").write_text(
        f'[project]\nname = "omadisk"\nversion = "{version}"\n'
    )
    return VersionBumper(tmp_path, runner=runner or FakeRunner())


class TestVersionNumber:
    def test_parse_and_str(self):
        assert str(VersionNumber.parse("0.1.2")) == "0.1.2"
        assert str(VersionNumber.parse("v1.2.3")) == "1.2.3"

    def test_parse_refuses_garbage(self):
        with pytest.raises(BumpError):
            VersionNumber.parse("soon")

    def test_bump_kinds(self):
        current = VersionNumber.parse("0.1.2")
        assert str(current.bumped("patch")) == "0.1.3"
        assert str(current.bumped("minor")) == "0.2.0"
        assert str(current.bumped("major")) == "1.0.0"


class TestBump:
    def test_patch_bump_writes_and_relocks(self, tmp_path):
        runner = FakeRunner()
        bumper = make_bumper(tmp_path, runner)
        old, new = bumper.bump("patch")
        assert (str(old), str(new)) == ("0.1.2", "0.1.3")
        assert 'version = "0.1.3"' in (tmp_path / "pyproject.toml").read_text()
        assert ["uv", "lock"] in runner.commands

    def test_explicit_version(self, tmp_path):
        bumper = make_bumper(tmp_path)
        old, new = bumper.bump("0.2.0")
        assert (str(old), str(new)) == ("0.1.2", "0.2.0")

    def test_explicit_must_move_forward(self, tmp_path):
        bumper = make_bumper(tmp_path)
        with pytest.raises(BumpError):
            bumper.bump("0.1.2")
        with pytest.raises(BumpError):
            bumper.bump("0.1.1")

    def test_refuses_on_main(self, tmp_path):
        bumper = make_bumper(tmp_path, FakeRunner(branch="main"))
        with pytest.raises(BumpError, match="main means released"):
            bumper.bump("patch")
        assert 'version = "0.1.2"' in (tmp_path / "pyproject.toml").read_text()

    def test_refuses_detached_head(self, tmp_path):
        bumper = make_bumper(tmp_path, FakeRunner(branch=""))
        with pytest.raises(BumpError, match="detached"):
            bumper.bump("patch")

    def test_refuses_dirty_tree_unless_allowed(self, tmp_path):
        bumper = make_bumper(tmp_path, FakeRunner(dirty=True))
        with pytest.raises(BumpError, match="dirty"):
            bumper.bump("patch")
        _old, new = bumper.bump("patch", allow_dirty=True)
        assert str(new) == "0.1.3"

    def test_lock_failure_rolls_back(self, tmp_path):
        bumper = make_bumper(tmp_path, FakeRunner(lock_fails=True))
        with pytest.raises(BumpError, match="uv lock failed"):
            bumper.bump("patch")
        assert 'version = "0.1.2"' in (tmp_path / "pyproject.toml").read_text()
