import json

import pytest

from portguard.core import auth, log
from portguard.core.backend import (
    AllowedDevice,
    InvalidArgument,
    LockState,
    Mechanism,
    Status,
    UsbDevice,
)
from portguard.core.state import SavedState, StateStore

# --- backend types ----------------------------------------------------------


def test_strictness_order():
    order = [LockState.UNLOCKED, LockState.READ_ONLY, LockState.STORAGE_LOCKED,
             LockState.ALL_LOCKED]
    assert [s.strictness for s in order] == sorted(s.strictness for s in order)


def test_status_roundtrip():
    st = Status(LockState.READ_ONLY, [Mechanism("x", "desc", True)], True, ["w"], "registry")
    assert Status.from_dict(json.loads(json.dumps(st.to_dict()))) == st


@pytest.mark.parametrize("spec,expected", [
    ("0781:5567", ("0781", "5567", None)),
    ("0781:5567:4C53000123", ("0781", "5567", "4C53000123")),
])
def test_allowed_device_parse(spec, expected):
    d = AllowedDevice.parse(spec)
    assert (d.vendor_id, d.product_id, d.serial) == expected
    assert d.spec == spec


@pytest.mark.parametrize("bad", [
    "", "0781", "0781:556", "0781:5567:", "0781:5567:a b", 'x:y', "0781:5567:\"; rm -rf /",
    "0781:5567:abc\n", "ABCD:1234",  # uppercase hex is not accepted
])
def test_allowed_device_rejects(bad):
    with pytest.raises(InvalidArgument):
        AllowedDevice.parse(bad)


def test_device_spec_drops_unsafe_serial():
    d = UsbDevice("0781", "5567", "Drive", "storage", 'bad"serial', is_storage=True)
    assert d.spec == "0781:5567"
    assert AllowedDevice.parse("0781:5567").matches(d)
    assert not AllowedDevice.parse("0781:5567:OTHER").matches(d)


# --- state ------------------------------------------------------------------


def test_state_missing_file_defaults(tmp_path):
    st = StateStore(tmp_path / "state.json").load()
    assert st.mode is LockState.UNLOCKED and not st.originals and not st.corrupt


def test_state_roundtrip_and_remember_once(tmp_path):
    store = StateStore(tmp_path / "state.json")
    st = SavedState()
    st.remember("k", True, 3)
    st.remember("k", True, 4)  # second call must not overwrite the original
    st.mode = LockState.STORAGE_LOCKED
    st.allowlist.append(AllowedDevice("0781", "5567", "S1", "My stick"))
    store.save(st)
    again = store.load()
    assert again.originals["k"].value == 3
    assert again.mode is LockState.STORAGE_LOCKED
    assert again.allowlist[0].label == "My stick"


def test_state_corrupt_is_flagged_and_kept(tmp_path):
    p = tmp_path / "state.json"
    p.write_text("{not json")
    st = StateStore(p).load()
    assert st.corrupt
    assert (tmp_path / "state.corrupt").exists()


# --- auth -------------------------------------------------------------------


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_password_set_and_verify(tmp_path):
    ps = auth.PasswordStore(tmp_path / "auth.json")
    assert not ps.is_configured()
    with pytest.raises(auth.NotConfigured):
        ps.verify("whatever")
    ps.set_password("secret123")
    assert ps.is_configured()
    ps.verify("secret123")
    raw = (tmp_path / "auth.json").read_text()
    assert "secret123" not in raw
    assert json.loads(raw)["hash"].startswith(("$argon2id$", "pbkdf2_sha256$"))


def test_password_too_short(tmp_path):
    with pytest.raises(InvalidArgument):
        auth.PasswordStore(tmp_path / "a.json").set_password("123")


def test_lockout_after_five_failures(tmp_path):
    clock = Clock()
    ps = auth.PasswordStore(tmp_path / "auth.json", clock=clock)
    ps.set_password("secret123")
    for left in (4, 3, 2, 1):
        with pytest.raises(auth.AuthFailed) as e:
            ps.verify("wrong")
        assert e.value.extra["attempts_left"] == left
    with pytest.raises(auth.AuthLockedOut):
        ps.verify("wrong")
    # Even the right password is refused during the lockout.
    clock.t += 30
    with pytest.raises(auth.AuthLockedOut) as e:
        ps.verify("secret123")
    assert e.value.extra["retry_after"] == 30
    clock.t += 31
    ps.verify("secret123")


def test_change_password_requires_current(tmp_path):
    ps = auth.PasswordStore(tmp_path / "auth.json")
    ps.set_password("secret123")
    with pytest.raises(auth.AuthFailed):
        ps.set_password("newpass456", current="wrong")
    ps.set_password("newpass456", current="secret123")
    ps.verify("newpass456")
    ps.set_password("recovered1", force=True)  # admin recovery path
    ps.verify("recovered1")


def test_pbkdf2_fallback_roundtrip(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_argon(name, *a, **k):
        if name.startswith("argon2"):
            raise ImportError
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_argon)
    h = auth.hash_password("pw123456")
    assert h.startswith("pbkdf2_sha256$")
    assert auth.check_hash("pw123456", h)
    assert not auth.check_hash("nope", h)


# --- log --------------------------------------------------------------------


def test_log_write_read_and_csv(tmp_path):
    lg = log.AuditLog(tmp_path / "audit.log")
    lg.write(log.LOCK, mode="storage")
    lg.write(log.BLOCKED_DEVICE, device="=HYPERLINK(evil)")
    (tmp_path / "audit.log").open("a").write("garbage\n")
    entries = lg.read()
    assert [e["event"] for e in entries] == ["lock", "blocked_device"]
    out = tmp_path / "out.csv"
    log.export_csv(entries, out)
    text = out.read_text(encoding="utf-8-sig")
    assert "'=HYPERLINK(evil)" in text
    assert text.splitlines()[0].startswith("time,event,user")


def test_log_rotation(tmp_path, monkeypatch):
    monkeypatch.setattr(log, "MAX_BYTES", 200)
    lg = log.AuditLog(tmp_path / "audit.log")
    for i in range(20):
        lg.write(log.LOCK, n=i)
    assert (tmp_path / "audit.log.1").exists()
    assert lg.read()[-1]["n"] == 19
