import webbrowser

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

from omadisk.message_dialog import MessageDialog
from omadisk.polkit_setup import PolkitSetup
from omadisk.settings import Settings
from omadisk.updates import Release, UpdateChecker, Upgrader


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
        self.notes_button.clicked.connect(self._open_notes)
        self.setVisible(False)

    def show_release(self, release: Release, current: str) -> None:
        self.release = release
        self.label.setText(
            f"omadisk {release.version} is available (you have {current})."
        )
        self.setVisible(True)

    def _open_notes(self) -> None:
        if self.release is not None:
            webbrowser.open(self.release.url)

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
        polkit: PolkitSetup | None = None,
    ) -> None:
        self.window = window
        self.banner = banner
        self.show_message = show_message
        self.settings = settings or Settings.load()
        self.checker = checker or UpdateChecker()
        self.upgrader = upgrader or Upgrader()
        self.polkit = polkit or PolkitSetup()
        self._jobs: list[_Job] = []
        self.banner.upgrade_clicked.connect(self._confirm_upgrade)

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
            return self.checker.newer_release()

        def done(release) -> None:
            if not isinstance(release, Release):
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
        progress = MessageDialog.progress(
            self.window,
            f"Upgrading to omadisk {release.version}",
            "Working. The installed version stays put until the new one is ready.",
        )

        def done(result) -> None:
            progress.close()
            ok, message = result
            if ok:
                self.banner.setVisible(False)
            MessageDialog.inform(self.window, "Upgrade", message)
            self.show_message(message)

        self._start(lambda: self.upgrader.execute(plan), done)

    # -- privileged helper ---------------------------------------

    def offer_polkit_install(self) -> None:
        if self.polkit.is_installed() or self.settings.polkit_declined:
            return
        if not MessageDialog.confirm(
            self.window,
            "Install the privileged helper?",
            "Queued disk operations can take one password for the "
            "whole run instead of one per job. That needs the "
            "omadisk polkit policy and helper installed once, with "
            "administrator approval.",
            confirm_text="Install",
        ):
            self.settings.polkit_declined = True
            self.settings.save()
            self.show_message(
                "Helper not installed. The top-bar menu can install it later."
            )
            return
        self.install_polkit()

    def install_polkit(self) -> None:
        if self.polkit.is_installed():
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
