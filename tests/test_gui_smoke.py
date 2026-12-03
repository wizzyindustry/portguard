"""Headless GUI tests: the real controller/window, a fake OS and an in-process helper."""

import os
import time

import pytest

pytest.importorskip("PySide6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QSettings, QStandardPaths  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from portguard.app import messages  # noqa: E402
from portguard.core.auth import PasswordStore  # noqa: E402
from portguard.core.backend import LockState  # noqa: E402
from portguard.core.log import AuditLog  # noqa: E402
from portguard.core.state import StateStore  # noqa: E402
from portguard.core.windows import POLICY_KEY, WindowsBackend  # noqa: E402
from portguard.helper.cli import Helper, parse_args  # noqa: E402

from .fakes import FakeRegistry, FakeRunner, FakeSysInfo  # noqa: E402
from .test_windows_backend import DEFAULT_REG  # noqa: E402

STICK = {"DeviceID": r"USB\VID_0781&PID_5567\4C5300012311", "Name": "USB Mass Storage",
         "PNPClass": "USB", "Service": "USBSTOR", "ConfigManagerErrorCode": 22}


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    QStandardPaths.setTestModeEnabled(True)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                      str(tmp_path_factory.mktemp("settings")))
    a = QApplication.instance() or QApplication([])
    a.setOrganizationName("PortGuardTest")
    a.setApplicationName("PortGuardTest")
    return a


class InProcessClient:
    """Stands in for UAC/pkexec: runs the real helper logic against the fake OS."""

    def __init__(self, helper):
        self.helper = helper
        self.calls = []

    def call(self, verb, arg=None, flags=(), request=None):
        argv = [verb] + ([arg] if arg else []) + list(flags)
        self.calls.append((argv, dict(request or {})))
        return self.helper.handle(parse_args(argv), dict(request or {}))


def wait_until(app, cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def ctrl(app, tmp_path):
    from portguard.app.controller import Controller

    reg = FakeRegistry(DEFAULT_REG)
    sysinfo = FakeSysInfo(entities=[])
    be = WindowsBackend(StateStore(tmp_path / "state.json"), reg, sysinfo, FakeRunner())
    helper = Helper(be, PasswordStore(tmp_path / "auth.json"), AuditLog(tmp_path / "audit.log"),
                    tmp_path)
    c = Controller(backend=be, client=InProcessClient(helper))
    c.system_log = helper.log
    c.user_log = AuditLog(tmp_path / "user.log")
    c.prefs.explainer_seen = False
    c.prefs.mode = "storage"
    c.reg, c.sysinfo = reg, sysinfo  # for assertions
    return c


def perform(app, ctrl, verb, arg=None, flags=(), request=None):
    box = {}
    ctrl.perform(verb, arg, tuple(flags), request or {}, lambda r: box.setdefault("r", r))
    assert wait_until(app, lambda: "r" in box), "helper call did not finish"
    return box["r"]


def test_lock_unlock_flow_through_controller(app, ctrl):
    r = perform(app, ctrl, "set-password", request={"new_password": "secret123"})
    assert r["ok"]
    assert ctrl.saved().password_set
    r = perform(app, ctrl, "lock", "storage")
    assert r["ok"] and ctrl.status.state is LockState.STORAGE_LOCKED
    assert ctrl.reg.data[POLICY_KEY]["Deny_All"] == 1
    r = perform(app, ctrl, "unlock", request={"password": "nope"})
    assert r["error"] == "auth_failed"
    assert "4" in messages.action_error("unlock", r)
    r = perform(app, ctrl, "unlock", request={"password": "secret123"})
    assert r["ok"] and ctrl.status.state is LockState.UNLOCKED
    events = [e["event"] for e in ctrl.activity()]
    assert events == ["password_set", "lock", "auth_failed", "unlock"]


def test_blocked_device_detection(app, ctrl):
    got = []
    ctrl.blockedDevice.connect(got.append)
    ctrl.refresh_devices()
    assert wait_until(app, lambda: not ctrl._first_scan)
    ctrl.sysinfo.entities = [STICK]
    ctrl.refresh_devices()
    assert wait_until(app, lambda: bool(got))
    assert got[0].vendor_id == "0781" and got[0].blocked
    assert any(e["event"] == "blocked_device" for e in ctrl.activity())


def test_main_window_builds_and_reflects_status(app, ctrl):
    from portguard.app.main_window import MainWindow

    w = MainWindow(ctrl)
    assert wait_until(app, lambda: w.status_page.headline.text() != "")
    assert w.status_page.headline.text() == messages.state_headline("unlocked")
    assert w.status_page.toggle.text() == "Lock USB storage"
    perform(app, ctrl, "lock", "storage")
    app.processEvents()
    assert w.status_page.headline.text() == messages.state_headline("storage_locked")
    assert w.status_page.toggle.text() == "Unlock USB storage"
    assert not w.settings_page.r_all.isEnabled()  # block-all is Linux-only
    assert w.settings_page.lang.accessibleName() == "Language"  # not the group title
    assert "Linux only" in w.devices_page.note.text()
    w.close()


def test_prefs_never_touch_real_user_settings(app, tmp_path):
    """Regression: Prefs must follow the test's redirection, not the real registry."""
    from portguard.app.prefs import Prefs

    p = Prefs()
    assert p.s.format() == QSettings.Format.IniFormat
    assert "PortGuardTest" not in p.s.fileName()  # uses the app's own names...
    assert p.s.fileName().endswith(".ini")  # ...inside the test's temporary folder


def test_dialogs_validate_passwords(app):
    from portguard.app.dialogs import ExplainerDialog, PasswordDialog, ReconcileDialog

    d = PasswordDialog("create")
    d.new.setText("abc")
    d.confirm.setText("abc")
    d._accept()
    assert d.error.isVisibleTo(d) and "6" in d.error.text()
    d.new.setText("secret123")
    d.confirm.setText("secret124")
    d._accept()
    assert "not the same" in d.error.text()
    d.confirm.setText("secret123")
    d._accept()
    assert d.result() == PasswordDialog.DialogCode.Accepted
    assert d.values() == {"new_password": "secret123"}
    for mode in ("storage", "read_only", "all"):
        ExplainerDialog(mode)
    ReconcileDialog("storage_locked", "unlocked")


def test_kiswahili_translation_loads(app):
    from portguard.app.main import I18N_DIR, install_translator

    if not (I18N_DIR / "portguard_sw.qm").exists():
        pytest.skip("run tools/build_translations.py first")
    tr = install_translator(app, "sw")
    try:
        assert tr is not None
        assert messages.state_headline("storage_locked") == "Hifadhi ya USB IMEFUNGWA"
        assert QCoreApplication.translate("StatusPage", "Check again") == "Angalia tena"
    finally:
        app.removeTranslator(tr)
