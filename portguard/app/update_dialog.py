"""The "Check for updates" window.

States: checking -> one of
  available   new version: what's new + "Download from GitHub"
  current     already the latest version
  offline     no internet connection          (Try again)
  not_found   no public release on GitHub     (Open releases page)
  rate_limited / error                        (Try again)
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QStyle,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from . import updates
from .pages import icon as app_icon
from .workers import run_async


class UpdateDialog(QDialog):
    def __init__(self, parent: QWidget | None = None,
                 checker: Callable[[], updates.UpdateInfo] = updates.check_latest,
                 info: updates.UpdateInfo | None = None,
                 open_url: Callable[[str], object] | None = None) -> None:
        super().__init__(parent)
        self.checker = checker
        self.open_url = open_url or (lambda url: QDesktopServices.openUrl(QUrl(url)))
        self.state = ""
        self.info: updates.UpdateInfo | None = None
        self._closed = False
        self.setWindowTitle(self.tr("PortGuard updates"))
        self.setMinimumWidth(460)

        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.icon = QLabel()
        self.icon.setFixedSize(48, 48)
        top.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        self.title = QLabel()
        f = self.title.font()
        f.setPointSizeF(f.pointSizeF() * 1.3)
        f.setBold(True)
        self.title.setFont(f)
        self.title.setWordWrap(True)
        self.message = QLabel()
        self.message.setWordWrap(True)
        text.addWidget(self.title)
        text.addWidget(self.message)
        top.addLayout(text, 1)
        lay.addLayout(top)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # "busy" animation
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName(self.tr("Checking for updates"))
        lay.addWidget(self.progress)

        whats_new = self.tr("What is new")  # outside the f-string so lupdate finds it
        self.notes_label = QLabel(f"<b>{whats_new}</b>")
        self.notes = QTextBrowser()
        self.notes.setOpenLinks(False)  # links are not followed inside the app
        self.notes.setMinimumHeight(160)
        lay.addWidget(self.notes_label)
        lay.addWidget(self.notes, 1)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.download = QPushButton(self.tr("Download from GitHub"))
        self.download.clicked.connect(self._open_download)
        self.releases = QPushButton(self.tr("Open releases page"))
        self.releases.clicked.connect(lambda: self.open_url(updates.RELEASES_PAGE))
        self.retry = QPushButton(self.tr("Try again"))
        self.retry.clicked.connect(self.start)
        self.close_btn = QPushButton(self.tr("Close"))
        self.close_btn.clicked.connect(self.reject)
        for b in (self.download, self.releases, self.retry, self.close_btn):
            buttons.addWidget(b)
        lay.addLayout(buttons)

        if info is not None:
            self._got(info)
        else:
            self.start()

    # -- states ----------------------------------------------------------------------

    def _set(self, state: str, icon: QStyle.StandardPixmap | QIcon, title: str, message: str,
             *, busy: bool = False, notes: str = "", download: bool = False,
             releases: bool = False, retry: bool = False, close_text: str = "") -> None:
        self.state = state
        qicon = icon if isinstance(icon, QIcon) else self.style().standardIcon(icon)
        self.icon.setPixmap(qicon.pixmap(QSize(48, 48)))
        self.title.setText(title)
        self.message.setText(message)
        self.progress.setVisible(busy)
        self.notes_label.setVisible(bool(notes))
        self.notes.setVisible(bool(notes))
        if notes:
            self.notes.setMarkdown(notes)
        self.download.setVisible(download)
        self.releases.setVisible(releases)
        self.retry.setVisible(retry)
        self.close_btn.setText(close_text or self.tr("Close"))
        (self.download if download else self.retry if retry else self.close_btn).setFocus()
        self.adjustSize()

    def start(self) -> None:
        sp = QStyle.StandardPixmap
        self._set("checking", sp.SP_BrowserReload, self.tr("Checking for updates…"),
                  self.tr("Asking GitHub for the newest version of PortGuard."), busy=True)
        run_async(self.checker, self._got, self._failed)

    def _got(self, info: updates.UpdateInfo) -> None:
        if self._closed:
            return
        self.info = info
        sp = QStyle.StandardPixmap
        if info.newer:
            self._set(
                "available", app_icon("app"), self.tr("A new version is available"),
                self.tr("PortGuard {0} is available. You have version {1}.\n\nDownload it "
                        "from the official GitHub page, then run the installer: your "
                        "settings and lock are kept.").format(info.latest, info.current),
                notes=info.notes, download=True, close_text=self.tr("Later"))
        else:
            self._set("current", sp.SP_DialogApplyButton, self.tr("You're up to date"),
                      self.tr("You have the latest version of PortGuard ({0}).")
                      .format(info.current))

    def _failed(self, exc: Exception) -> None:
        if self._closed:
            return
        kind = exc.kind if isinstance(exc, updates.UpdateError) else updates.SERVER
        sp = QStyle.StandardPixmap
        if kind == updates.OFFLINE:
            self._set("offline", sp.SP_MessageBoxWarning, self.tr("No internet connection"),
                      self.tr("PortGuard could not reach GitHub. Check that this computer is "
                              "connected to the internet, then try again."), retry=True)
        elif kind == updates.NOT_FOUND:
            self._set("not_found", sp.SP_MessageBoxInformation,
                      self.tr("No release information found"),
                      self.tr("GitHub has no published PortGuard release to compare with "
                              "(version {0} is installed). This happens when the project's "
                              "GitHub page is private or no version has been published yet. "
                              "You can look at the releases page yourself.")
                      .format(__version__), releases=True)
        elif kind == updates.RATE_LIMITED:
            self._set("rate_limited", sp.SP_MessageBoxWarning, self.tr("GitHub is busy"),
                      self.tr("GitHub limits how often it can be asked. Please try again "
                              "in an hour."), retry=True)
        else:
            self._set("error", sp.SP_MessageBoxWarning,
                      self.tr("Could not check for updates"),
                      self.tr("GitHub sent an unexpected answer. Please try again later."),
                      retry=True, releases=True)

    def _open_download(self) -> None:
        self.open_url(self.info.url if self.info else updates.RELEASES_PAGE)
        self.accept()

    def done(self, result: int) -> None:  # also covers reject/accept/close
        self._closed = True
        super().done(result)
