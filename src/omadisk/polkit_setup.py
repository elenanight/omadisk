import os
import subprocess
import tempfile
from pathlib import Path
from typing import ClassVar


class PolkitSetup:
    """First-run install of the polkit policy and privileged helper.

    The policy gives queued disk operations one kept authorization
    (auth_admin_keep) instead of a password per job. Installing it
    needs administrator approval once, through pkexec. Declining is
    remembered; the top-bar menu can install it later.
    """

    POLICY_PATH: ClassVar[Path] = Path("/usr/share/polkit-1/actions/org.omadisk.policy")
    HELPER_PATH: ClassVar[Path] = Path("/usr/lib/omadisk/omadisk-helper")
    PACKAGE_PATH: ClassVar[Path] = Path("/usr/lib/omadisk/omadisk")

    # File types the installer copies from the package folder into
    # the installed package; INSTALLER_TEXT below uses the same set.
    PACKAGE_SUFFIXES: ClassVar[tuple[str, ...]] = (".py", ".qss", ".css")

    # Kept identical to packaging/org.omadisk.policy and
    # packaging/omadisk-helper; a test holds them together so the
    # installed tool (which has no packaging/ folder) installs the
    # same files install.sh --polkit does.
    POLICY_TEXT: ClassVar[str] = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC
 "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">
<policyconfig>
  <vendor>omadisk</vendor>
  <action id="org.omadisk.run-queue">
    <description>Run queued disk operations</description>
    <message>Authentication is required to run the queued disk operations</message>
    <defaults>
      <allow_any>auth_admin</allow_any>
      <allow_inactive>auth_admin</allow_inactive>
      <allow_active>auth_admin_keep</allow_active>
    </defaults>
    <annotate key="org.freedesktop.policykit.exec.path">/usr/lib/omadisk/omadisk-helper</annotate>
    <annotate key="org.freedesktop.policykit.exec.allow_gui">false</annotate>
  </action>
</policyconfig>
"""

    HELPER_TEXT: ClassVar[str] = '''#!/usr/bin/env python3
"""Privileged helper entry point, run under pkexec.

Installed to /usr/lib/omadisk/omadisk-helper so the polkit action
org.omadisk.run-queue (auth_admin_keep) applies: one password at
queue start, then queued jobs ride the kept authorization.
"""
import sys
sys.path.insert(0, "/usr/lib/omadisk")
from omadisk.helper import PrivilegedHelper
raise SystemExit(PrivilegedHelper.run())
'''

    # Runs as root under pkexec: copies policy, helper, and the
    # package beside the helper so it can import omadisk.helper
    # with the system python. Arguments are fixed destinations
    # plus the source package folder.
    INSTALLER_TEXT: ClassVar[str] = """import shutil
import sys
from pathlib import Path

policy_src, helper_src, package_src = (Path(arg) for arg in sys.argv[1:4])
policy_dst = Path("/usr/share/polkit-1/actions/org.omadisk.policy")
helper_dst = Path("/usr/lib/omadisk/omadisk-helper")
package_dst = Path("/usr/lib/omadisk/omadisk")

policy_dst.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(policy_src, policy_dst)
policy_dst.chmod(0o644)

helper_dst.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(helper_src, helper_dst)
helper_dst.chmod(0o755)

if package_dst.exists():
    shutil.rmtree(package_dst)
package_dst.mkdir(parents=True)
for item in sorted(package_src.iterdir()):
    if item.is_file() and item.suffix in (".py", ".qss", ".css"):
        shutil.copyfile(item, package_dst / item.name)
print("installed")
"""

    def __init__(
        self,
        policy_path: Path | None = None,
        helper_path: Path | None = None,
        package_path: Path | None = None,
        package_dir: Path | None = None,
        run=None,
    ) -> None:
        self.policy_path = policy_path or self.POLICY_PATH
        self.helper_path = helper_path or self.HELPER_PATH
        self.package_path = package_path or self.PACKAGE_PATH
        self.package_dir = package_dir or Path(__file__).resolve().parent
        self._run = run or self._run_command

    @staticmethod
    def _run_command(command: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(command, capture_output=True, text=True, check=False)

    def is_installed(self) -> bool:
        """Policy, helper, and the package beside it, all present."""
        return (
            self.policy_path.is_file()
            and self.helper_path.is_file()
            and os.access(self.helper_path, os.X_OK)
            and (self.package_path / "helper.py").is_file()
        )

    def is_current(self) -> bool:
        """Installed, and byte-identical to what this version installs.

        An upgrade replaces the app but not the root-owned copies
        under /usr, so existence alone (is_installed) can leave a
        stale helper in place forever. Compare the policy and helper
        against the embedded texts and the installed package against
        this package, file for file.
        """
        if not self.is_installed():
            return False
        try:
            if self.policy_path.read_text() != self.POLICY_TEXT:
                return False
            if self.helper_path.read_text() != self.HELPER_TEXT:
                return False
            source = {
                item.name: item
                for item in self.package_dir.iterdir()
                if item.is_file() and item.suffix in self.PACKAGE_SUFFIXES
            }
            installed = {
                item.name: item
                for item in self.package_path.iterdir()
                if item.is_file() and item.suffix in self.PACKAGE_SUFFIXES
            }
            if source.keys() != installed.keys():
                return False
            return all(
                installed[name].read_bytes() == item.read_bytes()
                for name, item in source.items()
            )
        except OSError:
            return False

    def install_command(self, staging: Path) -> list[str]:
        return [
            "pkexec",
            "python3",
            str(staging / "install-polkit.py"),
            str(staging / "org.omadisk.policy"),
            str(staging / "omadisk-helper"),
            str(self.package_dir),
        ]

    def install(self) -> tuple[bool, str]:
        """Stage the files and ask pkexec for one authorization."""
        with tempfile.TemporaryDirectory(prefix="omadisk-polkit-") as tmp:
            staging = Path(tmp)
            (staging / "org.omadisk.policy").write_text(self.POLICY_TEXT)
            (staging / "omadisk-helper").write_text(self.HELPER_TEXT)
            (staging / "install-polkit.py").write_text(self.INSTALLER_TEXT)
            result = self._run(self.install_command(staging))
        if result.returncode == 0 and self.is_current():
            return True, (
                "Privileged helper installed. Queued operations now "
                "take one password for the whole run."
            )
        if result.returncode in (126, 127):
            return False, "Administrator approval was not given; nothing installed."
        detail = (result.stderr or result.stdout or "").strip()
        tail = detail.splitlines()[-1] if detail else "no details"
        return False, f"Helper install did not finish: {tail}"
