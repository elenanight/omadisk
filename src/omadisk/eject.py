import subprocess
from dataclasses import dataclass

from omadisk.drives import Drive


@dataclass
class EjectResult:
    ok: bool
    message: str


class EjectManager:
    """Powers off a whole removable drive through udisksctl.

    No --no-user-interaction: polkit may ask for a password,
    and the shell's agent shows that dialog.
    """

    def eject(self, drive: Drive) -> EjectResult:
        from omadisk.privileged import PrivilegedOps

        if PrivilegedOps.session_active():
            result = PrivilegedOps.eject_drive(drive.name)
            if result.returncode == 0:
                return EjectResult(
                    True, f"{drive.model or drive.name} is safe to remove."
                )
            return EjectResult(False, "Eject failed in helper session.")
        result = subprocess.run(
            ["udisksctl", "power-off", "-b", f"/dev/{drive.name}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip()
            return EjectResult(False, f"udisksctl said: {detail}")
        return EjectResult(True, f"{drive.model or drive.name} is safe to remove.")
