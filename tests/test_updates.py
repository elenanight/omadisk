import subprocess
from pathlib import Path

from omadisk.polkit_setup import PolkitSetup
from omadisk.settings import Settings
from omadisk.updates import Release, UpdateChecker, Upgrader, Version


class TestVersion:
    def test_v_prefix_and_padding(self):
        assert Version("v0.1.2") == Version("0.1.2")
        assert Version("0.2") == Version("0.2.0")

    def test_ordering(self):
        assert Version("0.1.1") < Version("0.1.2")
        assert Version("0.1.9") < Version("0.2.0")
        assert Version("1.0.0") < Version("1.0.1")
        assert not Version("0.1.2") < Version("0.1.2")

    def test_release_beats_prerelease(self):
        assert Version("0.1.2-rc1") < Version("0.1.2")


class TestReleaseParsing:
    def test_parse_github_payload(self):
        release = UpdateChecker.parse_release(
            {
                "tag_name": "v0.1.2",
                "html_url": "https://example.test/releases/v0.1.2",
                "name": "omadisk 0.1.2",
                "body": "## What's new\n\n- Update check",
            }
        )
        assert release is not None
        assert release.version == Version("0.1.2")
        assert release.tag == "v0.1.2"
        assert release.url.endswith("/v0.1.2")
        assert "Update check" in release.body

    def test_missing_tag_is_none(self):
        assert UpdateChecker.parse_release({}) is None
        assert UpdateChecker.parse_release({"tag_name": "  "}) is None

    def test_offline_is_silence(self):
        def fetch():
            raise OSError("no network")

        assert UpdateChecker(fetch=fetch).latest_release() is None
        assert UpdateChecker(fetch=fetch).newer_release() is None

    def test_newer_only_when_newer(self, monkeypatch):
        monkeypatch.setattr(
            UpdateChecker, "current_version", staticmethod(lambda: Version("0.1.1"))
        )
        payload = {"tag_name": "v0.1.2", "html_url": "https://example.test"}
        checker = UpdateChecker(fetch=lambda: payload)
        assert checker.newer_release().version == Version("0.1.2")
        payload["tag_name"] = "v0.1.1"
        assert checker.newer_release() is None


class TestSettings:
    def test_round_trip(self, tmp_path):
        path = tmp_path / "settings.toml"
        Settings(
            use_fahrenheit=True,
            last_notified_version="0.1.2",
            polkit_declined=True,
        ).save(path)
        loaded = Settings.load(path)
        assert loaded.use_fahrenheit
        assert loaded.last_notified_version == "0.1.2"
        assert loaded.polkit_declined

    def test_old_file_heals(self, tmp_path):
        path = tmp_path / "settings.toml"
        path.write_text("use_fahrenheit = true\n")
        loaded = Settings.load(path)
        assert loaded.use_fahrenheit
        assert loaded.last_notified_version == ""
        assert not loaded.polkit_declined

    def test_nag_suppression_state(self, tmp_path):
        # The banner records the announced version; startup only
        # announces when it differs from the saved one.
        path = tmp_path / "settings.toml"
        settings = Settings(last_notified_version="0.1.2")
        settings.save(path)
        assert Settings.load(path).last_notified_version == "0.1.2"


def _release() -> Release:
    return Release(
        version=Version("0.1.2"),
        tag="v0.1.2",
        url="https://example.test/releases/v0.1.2",
    )


class TestUpgradePlans:
    def test_uv_tool_plan(self, tmp_path):
        package = tmp_path / "uv" / "tools" / "omadisk" / "lib" / "omadisk"
        package.mkdir(parents=True)
        upgrader = Upgrader(
            package_dir=package,
            executable=str(tmp_path / "uv" / "tools" / "omadisk" / "bin" / "python"),
        )
        plan = upgrader.plan(_release())
        assert plan.kind == "uv-tool"
        assert plan.refusal is None
        assert plan.commands == [
            [
                "uv",
                "tool",
                "install",
                "--force",
                "git+https://github.com/elenanight/omadisk@v0.1.2",
            ]
        ]

    def test_git_checkout_clean_plan(self, tmp_path):
        repo = tmp_path / "omadisk"
        package = repo / "src" / "omadisk"
        package.mkdir(parents=True)
        (repo / ".git").mkdir()
        (repo / "pyproject.toml").write_text("[project]\n")

        def run(command):
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

        plan = Upgrader(package_dir=package, run=run).plan(_release())
        assert plan.kind == "git-checkout"
        assert plan.commands[0][:2] == ["git", "-C"]
        assert plan.commands[-1][0:2] == ["uv", "sync"]

    def test_git_checkout_dirty_refuses(self, tmp_path):
        repo = tmp_path / "omadisk"
        package = repo / "src" / "omadisk"
        package.mkdir(parents=True)
        (repo / ".git").mkdir()
        (repo / "pyproject.toml").write_text("[project]\n")

        def run(command):
            return subprocess.CompletedProcess(
                command, 0, stdout=" M src/omadisk/window.py\n", stderr=""
            )

        plan = Upgrader(package_dir=package, run=run).plan(_release())
        assert plan.refusal is not None
        assert "uncommitted" in plan.refusal
        assert plan.commands == []

    def test_unknown_install_refuses_plainly(self, tmp_path):
        package = tmp_path / "site-packages" / "omadisk"
        package.mkdir(parents=True)
        plan = Upgrader(package_dir=package, executable="/usr/bin/python3").plan(
            _release()
        )
        assert plan.kind == "unknown"
        assert plan.refusal is not None

    def test_execute_stops_at_failure(self, tmp_path):
        calls = []

        def run(command):
            calls.append(command)
            return subprocess.CompletedProcess(command, 1, stdout="", stderr="boom")

        upgrader = Upgrader(package_dir=tmp_path, run=run)
        from omadisk.updates import UpgradePlan

        plan = UpgradePlan(
            kind="uv-tool",
            commands=[["uv", "tool", "install"], ["never", "runs"]],
            explanation="",
        )
        ok, message = upgrader.execute(plan)
        assert not ok
        assert "unchanged" in message
        assert len(calls) == 1


class TestPolkitSetup:
    def _setup(self, tmp_path, run=None) -> PolkitSetup:
        return PolkitSetup(
            policy_path=tmp_path / "org.omadisk.policy",
            helper_path=tmp_path / "omadisk-helper",
            package_path=tmp_path / "omadisk",
            package_dir=tmp_path,
            run=run,
        )

    def test_not_installed_when_missing(self, tmp_path):
        assert not self._setup(tmp_path).is_installed()

    def test_not_installed_without_package_beside_helper(self, tmp_path):
        setup = self._setup(tmp_path)
        setup.policy_path.write_text("policy")
        setup.helper_path.write_text("#!/bin/sh\n")
        setup.helper_path.chmod(0o755)
        # Helper script alone cannot import omadisk.helper.
        assert not setup.is_installed()
        setup.package_path.mkdir()
        (setup.package_path / "helper.py").write_text("")
        assert setup.is_installed()

    def test_install_command_uses_pkexec(self, tmp_path):
        setup = self._setup(tmp_path)
        command = setup.install_command(tmp_path)
        assert command[0] == "pkexec"
        assert command[1] == "python3"

    def test_declined_authorization_message(self, tmp_path):
        def run(command):
            return subprocess.CompletedProcess(command, 126, stdout="", stderr="")

        ok, message = self._setup(tmp_path, run=run).install()
        assert not ok
        assert "not given" in message

    def _setup_pair(self, tmp_path, run=None) -> PolkitSetup:
        """Setup with the app package and the install target apart,
        so a fresh "install" can be staged file for file."""
        package_dir = tmp_path / "app" / "omadisk"
        package_dir.mkdir(parents=True)
        (package_dir / "helper.py").write_text("helper code\n")
        (package_dir / "drives.py").write_text("drives code\n")
        (package_dir / "style.qss").write_text("qss\n")
        return PolkitSetup(
            policy_path=tmp_path / "installed" / "org.omadisk.policy",
            helper_path=tmp_path / "installed" / "omadisk-helper",
            package_path=tmp_path / "installed" / "omadisk",
            package_dir=package_dir,
            run=run,
        )

    def _install_fresh(self, setup: PolkitSetup) -> None:
        setup.policy_path.parent.mkdir(parents=True, exist_ok=True)
        setup.policy_path.write_text(PolkitSetup.POLICY_TEXT)
        setup.helper_path.write_text(PolkitSetup.HELPER_TEXT)
        setup.helper_path.chmod(0o755)
        setup.package_path.mkdir(parents=True, exist_ok=True)
        for item in setup.package_dir.iterdir():
            (setup.package_path / item.name).write_bytes(item.read_bytes())

    def test_current_when_installed_matches(self, tmp_path):
        setup = self._setup_pair(tmp_path)
        self._install_fresh(setup)
        assert setup.is_installed()
        assert setup.is_current()

    def test_outdated_when_package_file_differs(self, tmp_path):
        setup = self._setup_pair(tmp_path)
        self._install_fresh(setup)
        (setup.package_path / "helper.py").write_text("old helper code\n")
        assert setup.is_installed()
        assert not setup.is_current()

    def test_outdated_when_policy_differs(self, tmp_path):
        setup = self._setup_pair(tmp_path)
        self._install_fresh(setup)
        setup.policy_path.write_text("old policy\n")
        assert setup.is_installed()
        assert not setup.is_current()

    def test_not_current_when_missing(self, tmp_path):
        assert not self._setup_pair(tmp_path).is_current()

    def test_embedded_files_match_packaging(self):
        repo = Path(__file__).resolve().parent.parent
        policy = repo / "packaging" / "org.omadisk.policy"
        helper = repo / "packaging" / "omadisk-helper"
        if policy.exists():
            assert PolkitSetup.POLICY_TEXT == policy.read_text()
        if helper.exists():
            assert PolkitSetup.HELPER_TEXT == helper.read_text()
