"""Render README screenshots offscreen against a simulated system.

  python tools/screenshots.py            -> docs/images/*.png

Uses an in-memory registry and sample devices, so the images are reproducible
and never show the real devices of the machine that renders them. Nothing on the
real system is read or changed.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":  # the offscreen platform has no font configuration on Windows
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                                                         "Fonts"))

from PySide6.QtCore import QSettings, QStandardPaths  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from portguard.core.auth import PasswordStore  # noqa: E402
from portguard.core.log import AuditLog  # noqa: E402
from portguard.core.runner import CommandResult  # noqa: E402
from portguard.core.state import StateStore  # noqa: E402
from portguard.core.windows import USBSTOR_KEY, WindowsBackend  # noqa: E402
from portguard.helper.cli import Helper, parse_args  # noqa: E402

OUT = ROOT / "docs" / "images"
SAMPLE_DEVICES = [
    {"DeviceID": r"USB\VID_0781&PID_5567\4C530001231120115142", "Name": "SanDisk Cruzer Blade",
     "PNPClass": "USB", "Service": "USBSTOR", "ConfigManagerErrorCode": 22},
    {"DeviceID": r"USB\VID_046D&PID_C52B\5&2B1A&0&2", "Name": "Logitech USB Receiver",
     "PNPClass": "USB", "Service": "usbccgp"},
    {"DeviceID": r"USB\VID_046D&PID_C52B&MI_00\6&1", "Name": "Logitech USB Receiver",
     "PNPClass": "Keyboard", "Service": "kbdhid"},
    {"DeviceID": r"USB\VID_0BDA&PID_5689\200901010001", "Name": "Integrated Webcam",
     "PNPClass": "Camera", "Service": "usbvideo"},
]


class MemRegistry:
    def __init__(self) -> None:
        self.data: dict[str, dict[str, Any]] = {USBSTOR_KEY: {"Start": 3}}

    def get_value(self, key: str, name: str) -> Any:
        return self.data.get(key, {}).get(name)

    def set_dword(self, key: str, name: str, value: int) -> None:
        self.data.setdefault(key, {})[name] = value

    def delete_value(self, key: str, name: str) -> None:
        self.data.get(key, {}).pop(name, None)

    def key_exists(self, key: str) -> bool:
        return key in self.data

    def delete_key_if_empty(self, key: str) -> None:
        if key in self.data and not self.data[key]:
            del self.data[key]

    def subkeys(self, key: str) -> list[str]:
        return []


class SampleSystem:
    def usb_entities(self) -> list[dict[str, Any]]:
        return SAMPLE_DEVICES

    def system_disk_on_usb(self) -> bool:
        return False

    def domain_joined(self) -> bool:
        return False


class NoRunner:
    def run(self, args: Any, *, timeout: float = 120) -> CommandResult:
        return CommandResult(0)


class Client:
    def __init__(self, helper: Helper) -> None:
        self.helper = helper

    def call(self, verb: str, arg: str | None = None, flags: tuple[str, ...] = (),
             request: dict[str, str] | None = None) -> dict[str, Any]:
        argv = [verb] + ([arg] if arg else []) + list(flags)
        return self.helper.handle(parse_args(argv), dict(request or {}))


def settle(app: QApplication, seconds: float = 0.6) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="portguard-shots-"))
    QStandardPaths.setTestModeEnabled(True)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp))
    app = QApplication(sys.argv[:1])
    app.setOrganizationName("PortGuardShots")
    app.setApplicationName("PortGuardShots")
    app.setStyle("Fusion")

    from portguard.app.controller import Controller
    from portguard.app.main import install_translator
    from portguard.app.main_window import MainWindow

    OUT.mkdir(parents=True, exist_ok=True)
    for lang in ("en", "sw"):
        tr = install_translator(app, lang)
        be = WindowsBackend(StateStore(tmp / f"{lang}-state.json"), MemRegistry(),
                            SampleSystem(), NoRunner())  # type: ignore[arg-type]
        log = AuditLog(tmp / f"{lang}-audit.log")
        helper = Helper(be, PasswordStore(tmp / f"{lang}-auth.json"), log, tmp)
        ctrl = Controller(backend=be, client=Client(helper))  # type: ignore[arg-type]
        ctrl.system_log = log
        ctrl.user_log = AuditLog(tmp / f"{lang}-user.log")
        helper.handle(parse_args(["set-password"]), {"new_password": "example123"})
        win = MainWindow(ctrl)
        win.resize(820, 600)
        win.show()
        settle(app)
        suffix = "" if lang == "en" else "-sw"
        win.grab().save(str(OUT / f"status-unlocked{suffix}.png"))
        ctrl.perform("lock", "storage", (), {}, lambda _r: None)
        settle(app)
        ctrl.refresh_devices()
        settle(app)
        win.grab().save(str(OUT / f"status-locked{suffix}.png"))
        if lang == "en":
            for idx, name in ((1, "devices"), (2, "activity"), (3, "settings")):
                win.tabs.setCurrentIndex(idx)
                settle(app, 0.3)
                win.grab().save(str(OUT / f"{name}.png"))
        win.close()
        if tr:
            app.removeTranslator(tr)
    print("screenshots written to", OUT)


if __name__ == "__main__":
    main()
