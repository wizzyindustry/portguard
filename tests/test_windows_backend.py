import pytest

from portguard.core.backend import (
    W_DOMAIN_JOINED,
    W_MDM_ENROLLED,
    W_PARTIAL,
    W_PREEXISTING_POLICY,
    AllowedDevice,
    LockState,
    UnsafeOperation,
    Unsupported,
)
from portguard.core.state import StateStore
from portguard.core.windows import (
    POLICY_KEY,
    READONLY_KEY,
    UASPSTOR_KEY,
    USBSTOR_KEY,
    WindowsBackend,
    parse_entities,
)

from .fakes import FakeRegistry, FakeRunner, FakeSysInfo

# A fresh Windows install: driver services exist, no removable-storage policy.
DEFAULT_REG = {
    "SOFTWARE": {},
    "SOFTWARE\\Policies": {},
    "SOFTWARE\\Policies\\Microsoft": {},
    "SOFTWARE\\Policies\\Microsoft\\Windows": {},
    "SYSTEM": {},
    "SYSTEM\\CurrentControlSet": {},
    "SYSTEM\\CurrentControlSet\\Services": {},
    USBSTOR_KEY: {"Start": 3, "Type": 1},
    UASPSTOR_KEY: {"Start": 3, "Type": 1},
}


@pytest.fixture
def env(tmp_path):
    reg = FakeRegistry(DEFAULT_REG)
    runner = FakeRunner()
    sysinfo = FakeSysInfo()
    be = WindowsBackend(StateStore(tmp_path / "state.json"), reg, sysinfo, runner)
    return be, reg, runner, sysinfo


def test_initial_status_unlocked(env):
    be, *_ = env
    st = be.status()
    assert st.state is LockState.UNLOCKED
    assert not st.partial
    assert {m.name for m in st.mechanisms} == {
        "registry.deny_all", "service.usbstor", "service.uaspstor", "registry.deny_write"}


def test_lock_writes_exact_values(env):
    be, reg, runner, _ = env
    st = be.lock_storage()
    assert reg.data[POLICY_KEY] == {"Deny_All": 1}
    assert reg.data[USBSTOR_KEY]["Start"] == 4
    assert reg.data[UASPSTOR_KEY]["Start"] == 4
    assert st.state is LockState.STORAGE_LOCKED and not st.partial
    assert ["sc.exe", "stop", "USBSTOR"] in runner.calls
    assert be.verify()


def test_unlock_restores_originals_exactly(env):
    be, reg, *_ = env
    before = reg.snapshot()
    be.lock_storage()
    st = be.unlock_storage()
    assert reg.snapshot() == before  # RemovableStorageDevices key removed again
    assert st.state is LockState.UNLOCKED
    assert be.store.load().originals == {}
    assert be.verify()


def test_unlock_restores_nondefault_original(env):
    be, reg, *_ = env
    reg.data[USBSTOR_KEY]["Start"] = 2  # unusual original value must come back
    be.lock_storage()
    be.lock_storage()  # locking twice must not overwrite the recorded original
    be.unlock_storage()
    assert reg.data[USBSTOR_KEY]["Start"] == 2


def test_existing_policy_key_is_kept(env):
    be, reg, *_ = env
    reg.data[POLICY_KEY] = {"SomethingElse": 7}
    be.lock_storage()
    be.unlock_storage()
    assert reg.data[POLICY_KEY] == {"SomethingElse": 7}


def test_read_only_mode(env):
    be, reg, *_ = env
    before = reg.snapshot()
    st = be.set_read_only(True)
    assert reg.data[READONLY_KEY] == {"Deny_Write": 1}
    assert "Deny_All" not in reg.data.get(POLICY_KEY, {})
    assert reg.data[USBSTOR_KEY]["Start"] == 3
    assert st.state is LockState.READ_ONLY
    be.set_read_only(False)
    assert reg.snapshot() == before


def test_switch_lock_to_read_only_and_back(env):
    be, reg, *_ = env
    before = reg.snapshot()
    be.lock_storage()
    assert be.set_read_only(True).state is LockState.READ_ONLY
    assert reg.data[USBSTOR_KEY]["Start"] == 3
    assert be.lock_storage().state is LockState.STORAGE_LOCKED
    assert "Deny_Write" not in reg.data.get(READONLY_KEY, {})
    be.restore_original()
    assert reg.snapshot() == before


def test_restore_original_after_everything(env):
    be, reg, *_ = env
    before = reg.snapshot()
    be.lock_storage()
    be.set_read_only(True)
    st = be.restore_original()
    assert reg.snapshot() == before
    assert st.state is LockState.UNLOCKED
    saved = be.store.load()
    assert saved.originals == {} and saved.mode is LockState.UNLOCKED


def test_unlock_without_state_uses_windows_defaults(env, tmp_path):
    be, reg, *_ = env
    be.lock_storage()
    (tmp_path / "state.json").unlink()  # state lost
    be.unlock_storage()
    assert "Deny_All" not in reg.data.get(POLICY_KEY, {})
    assert reg.data[USBSTOR_KEY]["Start"] == 3


def test_partial_lock_detected(env):
    be, reg, *_ = env
    reg.data[USBSTOR_KEY]["Start"] = 4  # only one layer active
    st = be.status()
    assert st.state is LockState.STORAGE_LOCKED and st.partial and W_PARTIAL in st.warnings


def test_preexisting_policy_warning(env):
    be, reg, *_ = env
    reg.data[POLICY_KEY] = {"Deny_All": 1}  # set by IT before PortGuard
    be.lock_storage()
    st = be.unlock_storage()
    assert reg.data[POLICY_KEY]["Deny_All"] == 1  # original kept
    assert W_PREEXISTING_POLICY in st.warnings or st.state is LockState.STORAGE_LOCKED


def test_refuses_when_windows_runs_from_usb(env):
    be, reg, _, sysinfo = env
    sysinfo.on_usb = True
    before = reg.snapshot()
    with pytest.raises(UnsafeOperation):
        be.lock_storage()
    assert reg.snapshot() == before


def test_no_uaspstor_service(env):
    be, reg, *_ = env
    del reg.data[UASPSTOR_KEY]
    be.lock_storage()
    assert UASPSTOR_KEY not in reg.data
    assert be.verify()


def test_allowlist_and_block_all_unsupported(env):
    be, *_ = env
    with pytest.raises(Unsupported):
        be.allow_device(AllowedDevice.parse("0781:5567"))
    with pytest.raises(Unsupported):
        be.lock_all()
    caps = be.capabilities()
    assert not caps.allow_list and not caps.block_all and caps.read_only


def test_domain_and_mdm_warnings(env):
    be, reg, _, sysinfo = env
    sysinfo.domain = True
    reg.data["SOFTWARE\\Microsoft\\Enrollments\\ABC"] = {"ProviderID": "MS DM Server",
                                                       "EnrollmentState": 1}
    w = be.status().warnings
    assert W_DOMAIN_JOINED in w and W_MDM_ENROLLED in w


def test_builtin_enrollments_are_not_mdm(env):
    """Home PCs carry internal Windows enrollments; they must not trigger the warning."""
    be, reg, *_ = env
    for i, provider in enumerate(("Local Authority", "Cloud Authority", "Deploy Authority")):
        reg.data[f"SOFTWARE\\Microsoft\\Enrollments\\K{i}"] = {"ProviderID": provider,
                                                            "EnrollmentState": 1}
    reg.data["SOFTWARE\\Microsoft\\Enrollments\\OLD"] = {"ProviderID": "MS DM Server",
                                                      "EnrollmentState": 0}  # unenrolled
    assert W_MDM_ENROLLED not in be.status().warnings


def test_parse_entities():
    rows = [
        {"DeviceID": r"USB\ROOT_HUB30\4&1", "Name": "Root hub", "PNPClass": "USB",
         "Service": "USBHUB3"},
        {"DeviceID": r"USB\VID_0781&PID_5567\4C530001231120115142", "Name": "USB Mass Storage",
         "PNPClass": "USB", "Service": "USBSTOR", "ConfigManagerErrorCode": 22},
        {"DeviceID": r"USBSTOR\DISK&VEN_SANDISK\4C53&0", "Name": "SanDisk", "PNPClass": "DiskDrive",
         "Service": "disk"},
        {"DeviceID": r"USB\VID_046D&PID_C52B\5&2B1A&0&2", "Name": "USB Composite Device",
         "PNPClass": "USB", "Service": "usbccgp"},
        {"DeviceID": r"USB\VID_046D&PID_C52B&MI_00\6&1", "Name": "USB Input Device",
         "PNPClass": "HIDClass", "Service": "HidUsb"},
    ]
    devs = parse_entities(rows)
    assert len(devs) == 2
    stick, receiver = devs
    assert (stick.vendor_id, stick.product_id, stick.serial) == ("0781", "5567",
                                                                 "4C530001231120115142")
    assert stick.is_storage and stick.blocked and stick.category == "storage"
    assert receiver.category == "input" and receiver.serial is None and not receiver.is_storage
