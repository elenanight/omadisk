import webbrowser

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from omadisk.updates import Release, UpdateChecker


class ReleaseNotesDialog(QDialog):
    """Release notes read in the app, not on a browser trip.

    The update check already fetches the release record from
    GitHub, body included, so the notes render here as rich
    text. Open on GitHub stays as the secondary door. When
    the body is missing (offline, or a release without notes),
    plain words say so and the GitHub door is still there.
    """

    def __init__(
        self,
        parent: QWidget | None,
        release: Release | None,
    ) -> None:
        super().__init__(parent)
        self.release = release
        version = str(release.version) if release is not None else ""
        title = f"Release notes — omadisk {version}".rstrip()
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumSize(560, 420)
        self.resize(640, 520)

        heading = QLabel(title)
        heading.setObjectName("dialogTitle")
        heading.setWordWrap(True)

        self.body = QTextBrowser()
        self.body.setObjectName("releaseNotesBody")
        self.body.setAccessibleName(title)
        self.body.setOpenExternalLinks(True)
        body_text = (release.body if release is not None else "").strip()
        if body_text:
            self.body.setMarkdown(body_text)
        else:
            self.body.setPlainText(
                "The release notes could not be loaded here — "
                "GitHub may be unreachable, or this release has "
                "no notes attached. Open on GitHub below to read "
                "them there."
            )

        self.github_button = QPushButton("Open on GitHub")
        self.github_button.setObjectName("dialogCancel")
        self.github_button.clicked.connect(self._open_github)

        self.close_button = QPushButton("Close")
        self.close_button.setObjectName("dialogOk")
        self.close_button.setDefault(True)
        self.close_button.clicked.connect(self.accept)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        buttons.addWidget(self.github_button)
        buttons.addWidget(self.close_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(heading)
        layout.addWidget(self.body, 1)
        layout.addLayout(buttons)
        self.close_button.setFocus()

    def _open_github(self) -> None:
        url = (
            self.release.url
            if self.release is not None
            else UpdateChecker.REPO_URL + "/releases"
        )
        webbrowser.open(url)

    @classmethod
    def show_notes(cls, parent: QWidget | None, release: Release | None) -> None:
        cls(parent, release).exec()
