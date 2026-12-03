"""Main window: wires the pages to the controller and runs every user action."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction, QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QTabWidget,
)

from .. import APP_NAME, __version__
from ..core.backend import LockState, Status, UsbDevice
from ..core.policy import needs_password
from . import autostart, messages, updates
from .controller import Controller
from .dialogs import ExplainerDialog, PasswordDialog, ReconcileDialog
from .pages import ActivityPage, DevicesPage, SettingsPage, StatusPage, icon
from .update_dialog import UpdateDialog
from .workers import run_async

AUTO_CHECK_INTERVAL = 20 * 3600  # seconds between automatic update checks (~daily)
AUTO_CHECK_TIMER_MS = 3600 * 1000  # how often to see whether a check is due
AUTO_CHECK_FIRST_MS = 20 * 1000  # first look shortly after start, not during it

LOCK_ACTION = {"storage": ("lock", "storage"), "read_only": ("readonly-on", None),
               "all": ("lock", "all")}
REAPPLY_ACTION = {
    LockState.STORAGE_LOCKED: ("lock", "storage"),
    LockState.ALL_LOCKED: ("lock", "all"),
    LockState.READ_ONLY: ("readonly-on", None),
}


class MainWindow(QMainWindow):
    def __init__(self, ctrl: Controller) -> None:
        super().__init__()
        self.ctrl = ctrl
        self._quitting = False
        self._reconciled = False
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icon("app"))
        self.resize(820, 620)

        self.tabs = QTabWidget()
        self.status_page = StatusPage()
        self.devices_page = DevicesPage(ctrl)
        self.activity_page = ActivityPage(ctrl)
        self.settings_page = SettingsPage(ctrl, autostart.is_enabled())
        self.tabs.addTab(self.status_page, icon("app"), self.tr("Status"))
        self.tabs.addTab(self.devices_page, icon("usb"), self.tr("Devices"))
        self.tabs.addTab(self.activity_page, self.tr("Activity"))
        self.tabs.addTab(self.settings_page, self.tr("Settings"))
        self.setCentralWidget(self.tabs)
        self.statusBar().showMessage(f"{APP_NAME} {__version__}")

        sp = self.status_page
        sp.toggleRequested.connect(self.toggle_lock)
        sp.repairRequested.connect(self.lock)
        sp.refreshRequested.connect(lambda: ctrl.refresh_status())
        self.devices_page.trustRequested.connect(self.trust_device)
        self.devices_page.untrustRequested.connect(
            lambda a: self.run_action("disallow", a.spec))
        st = self.settings_page
        st.changePasswordRequested.connect(self.change_password)
        st.resetPasswordRequested.connect(self.reset_password)
        st.restoreRequested.connect(self.restore_original)
        st.installUsbguardRequested.connect(self.install_usbguard)
        st.checkUpdatesRequested.connect(self.check_updates)
        st.autoUpdatesChanged.connect(lambda on: on and self.auto_update_check())
        st.languageChanged.connect(lambda: QMessageBox.information(
            self, APP_NAME, self.tr("The new language is used after PortGuard restarts.")))
        st.autostartChanged.connect(self._set_autostart)

        ctrl.statusChanged.connect(self._on_status)
        ctrl.busyChanged.connect(lambda _b: self._on_status(ctrl.status))
        ctrl.blockedDevice.connect(self._on_blocked_device)

        self._pending_update: updates.UpdateInfo | None = None
        self._make_tray()
        self._update_timer = QTimer(self)
        self._update_timer.timeout.connect(self.auto_update_check)
        self._update_timer.start(AUTO_CHECK_TIMER_MS)
        QTimer.singleShot(AUTO_CHECK_FIRST_MS, self.auto_update_check)
        ctrl.refresh_status(self._after_first_status)
        ctrl.refresh_devices()

    # -- tray -----------------------------------------------------------------------

    def _make_tray(self) -> None:
        self.tray: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(icon("unlocked"), self)
        menu = QMenu()
        self.tray_status = QAction(self.tr("Status: unknown"), menu)
        self.tray_status.setEnabled(False)
        menu.addAction(self.tray_status)
        menu.addSeparator()
        self.tray_toggle = QAction(self.tr("Lock USB storage"), menu)
        self.tray_toggle.triggered.connect(self.toggle_lock)
        menu.addAction(self.tray_toggle)
        open_action = QAction(self.tr("Open PortGuard"), menu)
        open_action.triggered.connect(self.show_normal)
        menu.addAction(open_action)
        menu.addSeparator()
        quit_action = QAction(self.tr("Quit"), menu)
        quit_action.triggered.connect(self.quit)
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.messageClicked.connect(self._tray_message_clicked)
        self.tray.activated.connect(
            lambda reason: self.show_normal()
            if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()
        self._tray_menu = menu

    def show_normal(self) -> None:
        self.show()
        self.setWindowState(self.windowState() & ~self.windowState().WindowMinimized)
        self.raise_()
        self.activateWindow()

    def quit(self) -> None:
        self._quitting = True
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt API)
        if self.tray and not self._quitting:
            event.ignore()
            self.hide()
            if not self.ctrl.prefs.tray_hint_shown:
                self.tray.showMessage(APP_NAME, self.tr(
                    "PortGuard is still running in the system tray. The USB lock stays active "
                    "even if you quit PortGuard."))
                self.ctrl.prefs.tray_hint_shown = True
            return
        event.accept()

    # -- status ---------------------------------------------------------------------

    def _on_status(self, st: Status) -> None:
        self.status_page.update_status(st, self.ctrl.prefs.mode, self.ctrl.busy)
        self.settings_page.refresh_caps()
        self.devices_page.show_trusted()
        if self.tray:
            s = st.state.value
            self.tray.setIcon(icon({"unlocked": "unlocked", "read_only": "readonly"}
                                   .get(s, "locked")))
            headline = messages.state_headline(s)
            self.tray.setToolTip(f"{APP_NAME}: {headline}")
            self.tray_status.setText(headline)
            locked = st.state is not LockState.UNLOCKED
            self.tray_toggle.setText(self.tr("Unlock USB storage") if locked
                                     else self.tr("Lock USB storage"))
            self.tray_toggle.setEnabled(not self.ctrl.busy)

    def _after_first_status(self, st: Status) -> None:
        """Startup: first-run password, then reconcile saved vs. real state."""
        if self._reconciled:
            return
        self._reconciled = True
        saved = self.ctrl.saved()
        if not saved.password_set and not saved.corrupt:
            return  # first run: the password is created on the first Lock
        if saved.corrupt or st.state is saved.mode:
            return
        dlg = ReconcileDialog(saved.mode.value, st.state.value, self)
        result = dlg.exec()
        if result == ReconcileDialog.REAPPLY:
            if saved.mode is LockState.UNLOCKED:
                verb = "readonly-off" if st.state is LockState.READ_ONLY else "unlock"
                self.run_action(verb)
            else:
                verb, arg = REAPPLY_ACTION[saved.mode]
                self.run_action(verb, arg)
        elif result == ReconcileDialog.ACCEPT:
            self.run_action("status", flags=("--accept",))

    def _on_blocked_device(self, dev: UsbDevice) -> None:
        if self.tray and self.ctrl.prefs.notify:
            self.tray.showMessage(
                self.tr("USB device blocked"),
                self.tr("PortGuard blocked \"{0}\".").format(dev.name),
                QSystemTrayIcon.MessageIcon.Warning)

    # -- actions --------------------------------------------------------------------

    def run_action(self, verb: str, arg: str | None = None, flags: tuple[str, ...] = (),
                   request: dict[str, str] | None = None,
                   then: Callable[[dict[str, Any]], object] | None = None,
                   error: str = "", prompt: str = "") -> None:
        """Ask for the password if this action needs one, then call the helper."""
        if self.ctrl.busy:
            return
        req = dict(request or {})
        saved = self.ctrl.saved()
        if ("password" not in req and saved.password_set
                and needs_password(verb, arg, flags, self.ctrl.status.state, saved.mode)) \
                or error:
            dlg = PasswordDialog("enter", self, prompt=prompt, error=error)
            if not dlg.exec():
                return
            req.update(dlg.values())

        def done(resp: dict[str, Any]) -> None:
            if resp.get("ok"):
                warnings = resp.get("status", {}).get("warnings", [])
                if not resp.get("verified", True) and verb != "status":
                    QMessageBox.warning(self, APP_NAME, self.tr(
                        "The change was made, but PortGuard could not confirm that it is fully "
                        "active.") + "\n\n" + "\n".join(messages.warning_text(w)
                                                        for w in warnings))
                if then:
                    then(resp)
                return
            if resp.get("error") == "auth_failed" and verb not in ("set-password",):
                self.run_action(verb, arg, flags, {k: v for k, v in req.items()
                                                   if k != "password"},
                                then, error=messages.action_error(verb, resp), prompt=prompt)
                return
            QMessageBox.warning(self, APP_NAME, messages.action_error(verb, resp))

        self.ctrl.perform(verb, arg, flags, req, done)

    def toggle_lock(self) -> None:
        if self.ctrl.status.state is LockState.UNLOCKED:
            self.lock()
        else:
            self.unlock()

    def lock(self) -> None:
        if not self.ctrl.saved().password_set:
            self.create_password(then=self.lock)
            return
        mode = self.ctrl.prefs.mode
        if not self.ctrl.prefs.explainer_seen and not ExplainerDialog(mode, self).exec():
            return
        verb, arg = LOCK_ACTION[mode]

        def done(_resp: dict[str, Any]) -> None:
            self.ctrl.prefs.explainer_seen = True

        self.run_action(verb, arg, then=done,
                        prompt=self.tr("Enter your PortGuard password to change the lock mode."))

    def unlock(self) -> None:
        verb = "readonly-off" if self.ctrl.status.state is LockState.READ_ONLY else "unlock"
        self.run_action(verb, prompt=self.tr("Enter your PortGuard password to unlock."))

    def create_password(self, then: Callable[[], None] | None = None) -> None:
        dlg = PasswordDialog("create", self)
        if not dlg.exec():
            return
        self.run_action("set-password", request=dlg.values(),
                        then=lambda _r: then() if then else None)

    def change_password(self) -> None:
        if not self.ctrl.saved().password_set:
            self.create_password()
            return
        dlg = PasswordDialog("change", self)
        if dlg.exec():
            self.run_action("set-password", request=dlg.values(), then=lambda _r: QMessageBox
                            .information(self, APP_NAME, self.tr("Your password was changed.")))

    def reset_password(self) -> None:
        dlg = PasswordDialog("reset", self)
        if dlg.exec():
            self.run_action("reset-password", request=dlg.values(), then=lambda _r: QMessageBox
                            .information(self, APP_NAME, self.tr("The password was reset.")))

    def restore_original(self) -> None:
        if QMessageBox.question(self, APP_NAME, self.tr(
                "Put every setting PortGuard changed back to how it was before PortGuard, and "
                "forget all trusted drives?")) != QMessageBox.StandardButton.Yes:
            return
        self.run_action("restore", prompt=self.tr("Enter your PortGuard password to restore "
                                                  "the original settings."))

    def trust_device(self, dev: UsbDevice) -> None:
        if not dev.serial and QMessageBox.question(self, APP_NAME, self.tr(
                "This drive has no serial number, so PortGuard would trust EVERY drive of "
                "this model ({0}). Continue?").format(f"{dev.vendor_id}:{dev.product_id}")
                ) != QMessageBox.StandardButton.Yes:
            return
        label, ok = QInputDialog.getText(self, APP_NAME, self.tr("Name for this drive:"),
                                         text=dev.name[:60])
        if not ok:
            return
        self.run_action("allow", dev.spec, request={"label": label[:100]})

    def install_usbguard(self) -> None:
        if QMessageBox.question(self, APP_NAME, self.tr(
                "PortGuard will install the USBGuard package using your system's package "
                "manager (apt, dnf, pacman or zypper). This needs an internet connection and "
                "administrator permission. Continue?")) != QMessageBox.StandardButton.Yes:
            return
        self.run_action("install-usbguard", then=lambda _r: QMessageBox.information(
            self, APP_NAME, self.tr("USBGuard was installed.")))

    def check_updates(self, info: updates.UpdateInfo | None = None) -> None:
        """Open the update window (it checks GitHub itself unless `info` is given)."""
        if info is None and not self.ctrl.prefs.update_check:
            return  # network access is only allowed after the user opted in
        UpdateDialog(self, info=info).exec()

    def auto_update_check(self, *, now: float | None = None,
                          checker: Callable[[], updates.UpdateInfo] = updates.check_latest
                          ) -> bool:
        """Background check, at most about once a day, only if the user allowed it.

        Errors (offline, etc.) are silent: the user did not ask for this check.
        Returns True when a check was started."""
        prefs = self.ctrl.prefs
        if not (prefs.update_check and prefs.update_auto):
            return False
        now = time.time() if now is None else now
        if now - prefs.last_update_check < AUTO_CHECK_INTERVAL:
            return False
        prefs.last_update_check = now
        run_async(checker, self._auto_update_result, lambda _exc: None)
        return True

    def _auto_update_result(self, info: updates.UpdateInfo) -> None:
        prefs = self.ctrl.prefs
        if not info.newer or info.latest == prefs.notified_version:
            return  # nothing new, or the user was already told about this version
        prefs.notified_version = info.latest
        self._pending_update = info
        self.statusBar().showMessage(
            self.tr("PortGuard {0} is available. Open Settings → Check now to download it.")
            .format(info.latest))
        # Never pop up an unrequested window: without a tray the status bar is enough.
        if self.tray:
            self.tray.showMessage(
                self.tr("PortGuard {0} is available").format(info.latest),
                self.tr("A new version of PortGuard is out. Click here to see what is new "
                        "and download it."))

    def _tray_message_clicked(self) -> None:
        if self._pending_update is not None:
            info, self._pending_update = self._pending_update, None
            self.show_normal()
            self.check_updates(info)

    def _set_autostart(self, enabled: bool) -> None:
        try:
            autostart.set_enabled(enabled)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
