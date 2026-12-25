from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

from omadisk.message_dialog import CountdownDialog, MessageDialog
from omadisk.polkit_setup import PolkitSetup
from omadisk.release_notes import ReleaseNotesDialog
from omadisk.settings import Settings
from omadisk.updates import Relauncher, Release, UpdateChecker, Upgrader


class _Job(QThread):
    """One background job reporting (ok, message) or a release."""

    finished_job = Signal(object)

    def __init__(self, work, parent=None) -> None:
        super().__init__(parent)
        self._work = work

    def run(self) -> None:
        try:
            self.finished_job.emit(self._work())
        except Exception as error:  # noqa: BLE001 - never take the window down
            self.finished_job.emit((False, f"Something went wrong: {error}"))


class UpdateBanner(QFrame):
    """The newer-version strip above the drive tree."""

    upgrade_clicked = Signal()
    notes_clicked = Signal()
    dismissed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setObjectName("updateBanner")
        self.label = QLabel("")
        self.label.setWordWrap(True)
        self.upgrade_button = QPushButton("Upgrade")
        self.upgrade_button.setObjectName("dialogOk")
        self.upgrade_button.clicked.connect(self.upgrade_clicked.emit)
        self.notes_button = QPushButton("Release notes")
        self.notes_button.setObjectName("dialogCancel")
        self.dismiss_button = QPushButton("Dismiss")
        self.dismiss_button.setObjectName("dialogCancel")
        self.dismiss_button.clicked.connect(self._dismiss)
        layout = QHBoxLayout(self)
        layout.addWidget(self.label, 1)
        layout.addWidget(self.upgrade_button)
        layout.addWidget(self.notes_button)
        layout.addWidget(self.dismiss_button)
        self.release: Release | None = None
        self.notes_button.clicked.connect(self.notes_clicked.emit)
        self.setVisible(False)

    def show_release(self, release: Release, current: str) -> None:
        self.release = release
        self.label.setText(
            f"omadisk {release.version} is available (you have {current})."
        )
        self.setVisible(True)

    def _dismiss(self) -> None:
        self.setVisible(False)
        self.dismissed.emit()


class UpdateController:
    """Startup update check, upgrade flow, first-run helper offer.

    Quiet by design: the check says nothing offline or when
    current, the banner announces each version once, and the
    helper offer is made once and remembered if declined.
    """

    def __init__(
        self,
        window: QWidget,
        banner: UpdateBanner,
        show_message,
        settings: Settings | None = None,
        checker: UpdateChecker | None = None,
        upgrader: Upgrader | None = None,
        relauncher: Relauncher | None = None,
        runner=None,
        polkit: PolkitSetup | None = None,
    ) -> None:
        self.window = window
        self.banner = banner
        self.show_message = show_message
        self.settings = settings or Settings.load()
        self.checker = checker or UpdateChecker()
        self.upgrader = upgrader or Upgrader()
        self.relauncher = relauncher or Relauncher()
        # ActionRunner, wired by the window: the queue guard
        # that pauses ops and defers unsafe upgrade/restart.
        self.runner = runner
        self.polkit = polkit or PolkitSetup()
        self._jobs: list[_Job] = []
        self.latest_release: Release | None = None
        self.banner.upgrade_clicked.connect(self._confirm_upgrade)
        self.banner.notes_clicked.connect(self.show_banner_notes)

    def _start(self, work, on_done) -> None:
        job = _Job(work, parent=self.window)
        job.finished_job.connect(on_done)
        job.finished.connect(lambda: self._jobs.remove(job))
        self._jobs.append(job)
        job.start()

    # -- startup -------------------------------------------------

    def startup(self) -> None:
        self.check_for_updates(announce_only=True)
        self.offer_polkit_install()

    def check_for_updates(self, announce_only: bool = False) -> None:
        def work():
            return self.checker.latest_release()

        def done(release) -> None:
            if isinstance(release, Release):
                self.latest_release = release
            if (
                not isinstance(release, Release)
                or not UpdateChecker.current_version() < release.version
            ):
                if not announce_only:
                    self.show_message(
                        "No newer release found, or GitHub could not "
                        "be reached. Nothing changed."
                    )
                return
            if announce_only and self.settings.last_notified_version == str(
                release.version
            ):
                return
            self.settings.last_notified_version = str(release.version)
            self.settings.save()
            self.banner.show_release(release, str(UpdateChecker.current_version()))

        self._start(work, done)

    # -- upgrade -------------------------------------------------

    def _confirm_upgrade(self) -> None:
        release = self.banner.release
        if release is None:
            return
        if self.runner is not None:
            blocker = self.runner.upgrade_blocker()
            if blocker is not None:
                MessageDialog.inform(self.window, "Upgrade", blocker)
                self.show_message(blocker)
                return
        plan = self.upgrader.plan(release)
        if plan.refusal is not None:
            MessageDialog.inform(self.window, "Upgrade", plan.refusal)
            return
        if not MessageDialog.confirm(
            self.window,
            f"Upgrade to omadisk {release.version}?",
            plan.explanation,
            confirm_text="Upgrade",
        ):
            return
        paused_ops = self.runner.pause_pausable() if self.runner is not None else False
        note = " Operations are paused meanwhile." if paused_ops else ""
        progress = MessageDialog.progress(
            self.window,
            f"Upgrading to omadisk {release.version}",
            "Working. The installed version stays put until the "
            f"new one is ready.{note}",
        )

        def done(result) -> None:
            progress.close()
            ok, message = result
            if not ok:
                if self.runner is not None:
                    self.runner.resume_pausable()
                MessageDialog.inform(self.window, "Upgrade", message)
                self.show_message(message)
                return
            self.banner.setVisible(False)
            self._offer_restart(release, message)

        self._start(lambda: self.upgrader.execute(plan), done)

    def _offer_restart(self, release: Release, message: str) -> None:
        """Yes restarts into the new version; no manual restart."""
        if self.runner is not None:
            blocker = self.runner.restart_blocker()
            if blocker is not None:
                resumed = self.runner.resume_pausable()
                note = " Paused operations resumed." if resumed else ""
                MessageDialog.inform(
                    self.window, "Upgrade", f"{message} {blocker}{note}"
                )
                self.show_message(blocker)
                return
        if not MessageDialog.confirm(
            self.window,
            f"Restart into omadisk {release.version}?",
            f"{message} Restart now and the new version takes "
            "over; Later keeps this copy open.",
            confirm_text="Restart now",
            cancel_text="Later",
        ):
            if self.runner is not None:
                self.runner.resume_pausable()
            self.show_message("Upgrade finished. Restart omadisk when ready.")
            return
        if not CountdownDialog.countdown(
            self.window, f"Restarting into omadisk {release.version}"
        ):
            if self.runner is not None:
                self.runner.resume_pausable()
            self.show_message("Restart cancelled. This copy stays open.")
            return
        # Recheck after the countdown: never restart over ops
        # that started meanwhile.
        if self.runner is not None:
            blocker = self.runner.restart_blocker()
            if blocker is not None:
                self.runner.resume_pausable()
                MessageDialog.inform(self.window, "Upgrade", blocker)
                self.show_message(blocker)
                return
        ok, restart_message = self.relauncher.relaunch()
        self.show_message(restart_message)
        if ok:
            self.window.close()
        else:
            if self.runner is not None:
                self.runner.resume_pausable()
            MessageDialog.inform(self.window, "Upgrade", restart_message)

    # -- release notes -------------------------------------------

    def show_banner_notes(self) -> None:
        """Banner door: notes for the announced release, in-app."""
        ReleaseNotesDialog.show_notes(
            self.window, self.banner.release or self.latest_release
        )

    def show_release_notes(self) -> None:
        """Menu door: latest notes, fetched quietly on demand.

        A fresh fetch, so the menu never shows stale notes;
        offline it falls back to the cached release, and with
        nothing cached, to plain words and the GitHub door.
        """

        def done(release) -> None:
            if isinstance(release, Release):
                self.latest_release = release
                ReleaseNotesDialog.show_notes(self.window, release)
            else:
                cached = self.banner.release or self.latest_release
                ReleaseNotesDialog.show_notes(self.window, cached)

        self._start(self.checker.latest_release, done)

    # -- privileged helper ---------------------------------------

    def offer_polkit_install(self) -> None:
        if self.polkit.is_current() or self.settings.polkit_declined:
            return
        updating = self.polkit.is_installed()
        if not MessageDialog.confirm(
            self.window,
            "Update the privileged helper?"
            if updating
            else "Install the privileged helper?",
            "Queued disk operations can take one password for the "
            "whole run instead of one per job. That needs the "
            "omadisk polkit policy and helper installed once, with "
            "administrator approval.",
            confirm_text="Update" if updating else "Install",
        ):
            self.settings.polkit_declined = True
            self.settings.save()
            self.show_message(
                "Helper not updated. The top-bar menu can update it later."
                if updating
                else "Helper not installed. The top-bar menu can install it later."
            )
            return
        self.install_polkit()

    def install_polkit(self) -> None:
        if self.polkit.is_current():
            self.show_message("Privileged helper is already installed.")
            return
        progress = MessageDialog.progress(
            self.window,
            "Installing the privileged helper",
            "One administrator approval, then queued operations "
            "take one password for the whole run.",
        )

        def done(result) -> None:
            progress.close()
            _ok, message = result
            MessageDialog.inform(self.window, "Privileged helper", message)
            self.show_message(message)

        self._start(self.polkit.install, done)
