"""Dialogs: password entry/creation, first-lock explainer, startup reconcile."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ..core.auth import MIN_LENGTH
from . import messages


class PasswordDialog(QDialog):
    """mode: 'enter' | 'create' | 'change' | 'reset'."""

    def __init__(self, mode: str, parent: QWidget | None = None, prompt: str = "",
                 error: str = "") -> None:
        super().__init__(parent)
        self.mode = mode
        self.setWindowTitle({
            "enter": self.tr("PortGuard password"),
            "create": self.tr("Create your PortGuard password"),
            "change": self.tr("Change PortGuard password"),
            "reset": self.tr("Reset PortGuard password"),
        }[mode])
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)

        intro = {
            "enter": prompt or self.tr("Enter your PortGuard password."),
            "create": self.tr("Choose a password. You will need it to unlock USB storage and "
                              "to change settings. Keep it somewhere safe."),
            "change": self.tr("Enter your current password, then the new one."),
            "reset": self.tr("Forgot your password? An administrator of this computer can "
                             "set a new one. You will be asked for administrator permission."),
        }[mode]
        lbl = QLabel(intro)
        lbl.setWordWrap(True)
        lay.addWidget(lbl)

        form = QFormLayout()
        self.current = self._field()
        self.new = self._field()
        self.confirm = self._field()
        if mode in ("enter", "change"):
            form.addRow(self.tr("Current password:") if mode == "change"
                        else self.tr("Password:"), self.current)
        if mode in ("create", "change", "reset"):
            form.addRow(self.tr("New password:"), self.new)
            form.addRow(self.tr("Repeat new password:"), self.confirm)
        lay.addLayout(form)

        self.show_pw = QCheckBox(self.tr("Show password"))
        self.show_pw.toggled.connect(self._toggle_echo)
        lay.addWidget(self.show_pw)

        self.error = QLabel(error)
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #d93025; font-weight: bold;")
        self.error.setVisible(bool(error))
        self.error.setAccessibleName(self.tr("Error message"))
        lay.addWidget(self.error)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        (self.current if mode in ("enter", "change") else self.new).setFocus()

    def _field(self) -> QLineEdit:
        f = QLineEdit()
        f.setEchoMode(QLineEdit.EchoMode.Password)
        f.setMaxLength(1024)
        return f

    def _toggle_echo(self, on: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password
        for f in (self.current, self.new, self.confirm):
            f.setEchoMode(mode)

    def _fail(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(True)

    def _accept(self) -> None:
        if self.mode in ("enter", "change") and not self.current.text():
            self._fail(self.tr("Please enter your password."))
            return
        if self.mode in ("create", "change", "reset"):
            if len(self.new.text()) < MIN_LENGTH:
                self._fail(self.tr("The password must have at least {0} characters."
                                   ).format(MIN_LENGTH))
                return
            if self.new.text() != self.confirm.text():
                self._fail(self.tr("The two new passwords are not the same."))
                return
        self.accept()

    def values(self) -> dict[str, str]:
        out = {}
        if self.mode in ("enter", "change"):
            out["password"] = self.current.text()
        if self.mode in ("create", "change", "reset"):
            out["new_password"] = self.new.text()
        return out


class ExplainerDialog(QDialog):
    """One screen shown before the first lock."""

    def __init__(self, mode: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("Before you lock"))
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)

        if mode == "read_only":
            blocked = self.tr("Copying files ONTO flash drives, external disks and memory cards.")
            works = self.tr("Opening and reading files from those drives, and every other USB "
                            "device: keyboards, mice, webcams, audio, printers, charging.")
        elif mode == "all":
            blocked = self.tr("Every USB device plugged in after locking, except keyboards, "
                              "mice and hubs. This includes flash drives, phones, webcams, "
                              "audio devices and printers.")
            works = self.tr("Keyboards, mice, hubs and the devices that are connected right "
                            "now (for example a built-in webcam).")
        else:
            blocked = self.tr("Flash drives, external hard disks, memory-card readers and "
                              "phones in storage mode.")
            works = self.tr("Keyboards, mice, webcams, headsets and audio, printers, and "
                            "charging phones.")

        def section(title: str, body: str) -> None:
            t = QLabel(f"<b>{title}</b>")
            b = QLabel(body)
            b.setWordWrap(True)
            lay.addWidget(t)
            lay.addWidget(b)

        section(self.tr("What will be blocked"), blocked)
        section(self.tr("What keeps working"), works)
        section(self.tr("How to undo"), self.tr(
            "Click Unlock and enter your PortGuard password. Uninstalling PortGuard also puts "
            "every setting back exactly as it was."))
        section(self.tr("Good to know"), self.tr(
            "PortGuard is a deterrent for shared, office, school and home computers. Someone "
            "who has administrator rights on this computer can undo the lock. Drives that are "
            "plugged in right now may keep working until they are removed."))

        buttons = QDialogButtonBox()
        ok = buttons.addButton(self.tr("Lock now"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        ok.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)


class ReconcileDialog(QDialog):
    """Shown at startup when the system no longer matches what PortGuard applied."""

    REAPPLY = 2
    ACCEPT = 3

    def __init__(self, saved: str, actual: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("USB settings were changed"))
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        text = QLabel(self.tr(
            "PortGuard last set: <b>{0}</b><br>The computer is now: <b>{1}</b><br><br>"
            "Someone or something (for example another program, an administrator or a "
            "Windows update) changed the USB settings outside PortGuard.").format(
                messages.state_headline(saved), messages.state_headline(actual)))
        text.setWordWrap(True)
        text.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(text)
        buttons = QDialogButtonBox()
        reapply = buttons.addButton(self.tr("Apply PortGuard's setting again"),
                                    QDialogButtonBox.ButtonRole.AcceptRole)
        accept = buttons.addButton(self.tr("Keep the current state"),
                                   QDialogButtonBox.ButtonRole.ActionRole)
        later = buttons.addButton(self.tr("Decide later"),
                                  QDialogButtonBox.ButtonRole.RejectRole)
        reapply.clicked.connect(lambda: self.done(self.REAPPLY))
        accept.clicked.connect(lambda: self.done(self.ACCEPT))
        later.clicked.connect(self.reject)
        reapply.setDefault(True)
        lay.addWidget(buttons)
