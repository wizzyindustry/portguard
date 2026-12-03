import pytest

from portguard.core.auth import PasswordStore
from portguard.core.backend import InvalidArgument, LockState
from portguard.core.log import AuditLog
from portguard.core.state import StateStore
from portguard.core.windows import POLICY_KEY, WindowsBackend
from portguard.helper.cli import Command, Helper, UsageError, parse_args, validate_request

from .fakes import FakeRegistry, FakeRunner, FakeSysInfo
from .test_windows_backend import DEFAULT_REG

# --- argument parsing ----------------------------------------------------------------


@pytest.mark.parametrize("argv", [
    [], ["rm"], ["LOCK"], ["exec", "ls"], ["lock", "everything"], ["lock", "storage", "all"],
    ["allow"], ["allow", "0781:5567;reboot"], ["allow", "0781:5567:bad serial"],
    ["allow", "../../etc/passwd"], ["allow", "0781:5567", "0781:5568"],
    ["unlock", "--force"], ["restore", "--force", "--force"], ["status", "--pipe"],
    ["status", "--pipe", "portguard-xyz", "--key", "00"], ["status", "--pipe", "evil", "--key",
                                                           "a" * 64],
    ["status", "--pipe", "portguard-" + "a" * 32],  # pipe without key
    ["unlock", "--purge"], ["lock", "--accept"], ["allow", "--", "0781:5567"],
    ["allow", "0781:5567\n"], ["lock", "storage\n"],  # `$` would accept a trailing newline
])
def test_parse_rejects(argv):
    with pytest.raises(UsageError):
        parse_args(argv)


def test_parse_accepts():
    assert parse_args(["lock"]) == Command("lock")
    assert parse_args(["lock", "all"]).arg == "all"
    c = parse_args(["allow", "0781:5567:4C53-0001_x.y"])
    assert c.arg == "0781:5567:4C53-0001_x.y"
    c = parse_args(["restore", "--purge", "--force"])
    assert c.flags == {"--force", "--purge"}
    c = parse_args(["unlock", "--pipe", "portguard-" + "a" * 32, "--key", "b" * 64])
    assert c.pipe and c.key


@pytest.mark.parametrize("raw", [[], "x", {"cmd": "ls"}, {"password": 5},
                                 {"password": "x" * 2000}])
def test_request_validation(raw):
    with pytest.raises(InvalidArgument):
        validate_request(raw)


def test_request_ok():
    assert validate_request({"password": "a", "new_password": "b"}) == {
        "password": "a", "new_password": "b"}
    assert validate_request(None) == {}


# --- dispatch & password policy ----------------------------------------------------


@pytest.fixture
def helper(tmp_path):
    reg = FakeRegistry(DEFAULT_REG)
    be = WindowsBackend(StateStore(tmp_path / "state.json"), reg, FakeSysInfo(), FakeRunner())
    pw = PasswordStore(tmp_path / "auth.json")
    lg = AuditLog(tmp_path / "audit.log")
    h = Helper(be, pw, lg, tmp_path)
    resp = h.handle(Command("set-password"), {"new_password": "secret123"})
    assert resp["ok"], resp
    return h, reg


def events(h):
    return [e["event"] for e in h.log.read()]


def test_lock_needs_no_password_unlock_does(helper):
    h, reg = helper
    r = h.handle(Command("lock"), {})
    assert r["ok"] and r["status"]["state"] == "storage_locked" and r["verified"]
    r = h.handle(Command("unlock"), {})
    assert not r["ok"] and r["error"] == "auth_failed" and r["attempts_left"] == 4
    assert reg.data[POLICY_KEY]["Deny_All"] == 1
    r = h.handle(Command("unlock"), {"password": "secret123"})
    assert r["ok"] and r["status"]["state"] == "unlocked"
    assert events(h) == ["password_set", "lock", "auth_failed", "unlock"]


def test_weakening_lock_needs_password(helper):
    h, _ = helper
    h.handle(Command("lock"), {})
    r = h.handle(Command("readonly-on"), {})
    assert r["error"] == "auth_failed"
    r = h.handle(Command("readonly-on"), {"password": "secret123"})
    assert r["ok"] and r["status"]["state"] == "read_only"
    # strengthening again does not
    assert h.handle(Command("lock"), {})["ok"]


def test_lockout_via_helper(helper):
    h, _ = helper
    h.handle(Command("lock"), {})
    for _ in range(4):
        h.handle(Command("unlock"), {"password": "nope"})
    r = h.handle(Command("unlock"), {"password": "nope"})
    assert r["error"] == "locked_out" and r["retry_after"] == 60
    r = h.handle(Command("unlock"), {"password": "secret123"})
    assert r["error"] == "locked_out"
    assert "auth_lockout" in events(h)


def test_change_password(helper):
    h, _ = helper
    r = h.handle(Command("set-password"), {"password": "bad", "new_password": "another1"})
    assert r["error"] == "auth_failed"
    r = h.handle(Command("set-password"), {"password": "secret123", "new_password": "another1"})
    assert r["ok"]
    r = h.handle(Command("reset-password"), {"new_password": "short"})
    assert r["error"] == "invalid_argument"
    assert h.handle(Command("reset-password"), {"new_password": "recovered"})["ok"]
    assert h.backend.store.load().password_set


def test_restore_force_and_purge(helper, tmp_path):
    h, reg = helper
    h.handle(Command("lock"), {})
    assert h.handle(Command("restore"), {})["error"] == "auth_failed"
    r = h.handle(Command("restore", flags=frozenset({"--force", "--purge"})), {})
    assert r["ok"] and r["status"]["state"] == "unlocked"
    assert POLICY_KEY not in reg.data
    assert not (tmp_path / "auth.json").exists()


def test_unsupported_maps_to_error(helper):
    h, _ = helper
    r = h.handle(Command("allow", "0781:5567"), {"password": "secret123"})
    assert r["error"] == "unsupported"


def test_status_accept(helper):
    h, reg = helper
    h.handle(Command("lock"), {})
    reg.data[POLICY_KEY]["Deny_All"] = 0  # someone edited the registry
    reg.data["SYSTEM\\CurrentControlSet\\Services\\USBSTOR"]["Start"] = 3
    reg.data["SYSTEM\\CurrentControlSet\\Services\\UASPStor"]["Start"] = 3
    r = h.handle(Command("status", flags=frozenset({"--accept"})), {})
    assert r["error"] == "auth_failed"
    r = h.handle(Command("status", flags=frozenset({"--accept"})), {"password": "secret123"})
    assert r["ok"] and h.backend.store.load().mode is LockState.UNLOCKED
