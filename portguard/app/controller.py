"""Holds the GUI's view of the system and talks to the backend/helper."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QStandardPaths, QTimer, Signal

from ..core.backend import Capabilities, LockState, Status, UsbBackend, UsbDevice
from ..core.factory import create_backend
from ..core.log import BLOCKED_DEVICE, AuditLog
from ..core.paths import data_dir
from ..core.state import SavedState, StateStore
from .elevation import HelperClient
from .prefs import Prefs
from .workers import run_async

DEVICE_POLL_MS = 4000


class Controller(QObject):
    statusChanged = Signal(object)  # Status
    devicesChanged = Signal(object)  # list[UsbDevice]
    busyChanged = Signal(bool)
    blockedDevice = Signal(object)  # UsbDevice
    logChanged = Signal()

    def __init__(self, backend: UsbBackend | None = None,
                 client: HelperClient | None = None) -> None:
        super().__init__()
        self.backend = backend or create_backend(privileged=False)
        self.client = client or HelperClient()
        self.prefs = Prefs()
        self.status: Status = Status(LockState.UNLOCKED)
        self.caps: Capabilities = self.backend.capabilities()
        self.devices: list[UsbDevice] = []
        self.busy = False
        self._seen_blocked: set[str] = set()
        self._first_scan = True

        self.system_log = AuditLog(data_dir() / "audit.log")
        user_dir = Path(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppDataLocation))
        self.user_log = AuditLog(user_dir / "activity.log")

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_devices)
        self._timer.start(DEVICE_POLL_MS)

    # -- reading (unprivileged) -----------------------------------------------------

    def saved(self) -> SavedState:
        store: StateStore | None = getattr(self.backend, "store", None)
        return store.load() if store else SavedState()

    def refresh_status(self, then: Callable[[Status], None] | None = None) -> None:
        def done(st: Status) -> None:
            self.status = st
            self.caps = self.backend.capabilities()
            self.statusChanged.emit(st)
            if then:
                then(st)

        run_async(self.backend.status, done, lambda exc: None)

    def refresh_devices(self) -> None:
        run_async(self.backend.list_devices, self._got_devices, lambda exc: None)

    def _got_devices(self, devices: list[UsbDevice]) -> None:
        self.devices = devices
        blocked_now = {f"{d.spec}|{d.name}" for d in devices if d.blocked}
        if not self._first_scan:
            for d in devices:
                key = f"{d.spec}|{d.name}"
                if d.blocked and key not in self._seen_blocked:
                    self.user_log.write(BLOCKED_DEVICE, device=d.spec, name=d.name)
                    self.blockedDevice.emit(d)
                    self.logChanged.emit()
        self._seen_blocked = blocked_now
        self._first_scan = False
        self.devicesChanged.emit(devices)

    def activity(self) -> list[dict[str, Any]]:
        entries = self.system_log.read() + self.user_log.read()
        return sorted(entries, key=lambda e: str(e.get("ts", "")))

    # -- changing (through the privileged helper) ------------------------------------

    def perform(self, verb: str, arg: str | None, flags: tuple[str, ...],
                request: dict[str, str], on_done: Callable[[dict[str, Any]], None]) -> None:
        self._set_busy(True)

        def done(resp: dict[str, Any]) -> None:
            self._set_busy(False)
            if isinstance(resp.get("capabilities"), dict):
                self.caps = Capabilities(**resp["capabilities"])
            if resp.get("ok") and isinstance(resp.get("status"), dict):
                self.status = Status.from_dict(resp["status"])
                self.statusChanged.emit(self.status)
            else:
                self.refresh_status()  # always show the real state, never an assumed one
            self.logChanged.emit()
            self.refresh_devices()
            on_done(resp)

        def failed(exc: Exception) -> None:
            done({"ok": False, "error": "helper_failed", "message": repr(exc)})

        run_async(lambda: self.client.call(verb, arg, flags, request), done, failed)

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.busyChanged.emit(busy)
