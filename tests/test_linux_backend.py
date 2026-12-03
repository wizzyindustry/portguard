import sys
from pathlib import Path

import pytest

from portguard.core import linux as L
from portguard.core.backend import (
    W_DRIVES_IN_USE,
    AllowedDevice,
    LockMode,
    LockState,
    UnsafeOperation,
    Unsupported,
)
from portguard.core.runner import CommandResult
from portguard.core.state import StateStore

from .fakes import FakeRunner

# sysfs interface directories are named like "1-2:1.0"; NTFS cannot create those.
needs_posix_names = pytest.mark.skipif(sys.platform == "win32",
                                       reason="sysfs names contain ':' (Linux CI runs these)")

GENERATED = """\
allow id 1d6b:0002 serial "0000:00:14.0" name "xHCI Host Controller" with-interface 09:00:00
allow id 046d:c52b serial "" name "USB Receiver" with-interface { 03:01:01 03:01:02 03:00:00 }
allow id 0781:5567 serial "4C53" name "Cruzer" with-interface 08:06:50
"""


def mkfile(p: Path, text: str = "") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


def add_device(root, name, vid, pid, product, ifaces, serial=None, authorized="1",
               bound=True):
    d = root / L.SYS_USB / name
    mkfile(d / "idVendor", vid + "\n")
    mkfile(d / "idProduct", pid + "\n")
    mkfile(d / "product", product + "\n")
    mkfile(d / "bDeviceClass", "00\n")
    mkfile(d / "authorized", authorized + "\n")
    if serial:
        mkfile(d / "serial", serial + "\n")
    for i, cls in enumerate(ifaces):
        idir = d / f"{name}:1.{i}"
        mkfile(idir / "bInterfaceClass", cls + "\n")
        if bound:
            mkfile(idir / "driver", "")


class Sys:
    """Minimal simulated system: systemctl, modprobe and usbguard."""

    def __init__(self, root: Path, *, usbguard=True, active=False, enabled=False):
        self.root = root
        self.usbguard = usbguard
        self.active = active
        self.enabled = enabled
        self.busy = False
        self.runner = FakeRunner(self.respond)
        mkfile(root / "proc/self/mounts", "/dev/nvme0n1p2 / ext4 rw 0 0\n")
        (root / L.SYS_BLOCK).mkdir(parents=True)
        for mod in ("usb_storage", "uas"):
            mkfile(root / L.SYS_MODULE / mod / "initstate", "live\n")
        mkfile(root / L.SYS_USB / "usb1" / "authorized_default", "1\n")
        if usbguard:
            mkfile(root / L.USBGUARD_CONF, "RuleFile=/etc/usbguard/rules.conf\n"
                   "IPCAllowedUsers=root\nIPCAllowedGroups=wheel\n")
            mkfile(root / L.USBGUARD_RULES, "# user's own rules\nallow id 1234:5678\n")

    def which(self, name):
        if name == "usbguard" and not self.usbguard:
            return None
        return f"/usr/bin/{name}"

    def respond(self, args):
        if args[:2] == ["systemctl", "is-active"]:
            return CommandResult(0 if self.active else 3, "active\n" if self.active else
                                 "inactive\n")
        if args[:2] == ["systemctl", "is-enabled"]:
            return CommandResult(0, "enabled\n" if self.enabled else "disabled\n")
        if args[:2] == ["systemctl", "restart"] or args[:2] == ["systemctl", "start"]:
            self.active = True
        if args[:2] == ["systemctl", "stop"]:
            self.active = False
        if args[:2] == ["systemctl", "enable"]:
            self.enabled = True
        if args[:2] == ["systemctl", "disable"]:
            self.enabled = False
        if args[:2] == ["modprobe", "-r"] and not self.busy:
            (self.root / L.SYS_MODULE / args[2] / "initstate").unlink(missing_ok=True)
        if args[0] == "modprobe" and len(args) == 2:
            mkfile(self.root / L.SYS_MODULE / args[1] / "initstate", "live\n")
        if args[:2] == ["usbguard", "generate-policy"]:
            return CommandResult(0, GENERATED, "")
        return CommandResult(0, "", "")

    def backend(self):
        data = self.root / "var/lib/portguard"
        return L.LinuxBackend(StateStore(data / "state.json"), data, root=self.root,
                              runner=self.runner, which=self.which)


def snapshot(root: Path):
    out = {}
    for p in sorted((root / "etc").rglob("*")):
        if p.is_file():
            out[str(p.relative_to(root))] = p.read_text()
    return out


# --- USBGuard path --------------------------------------------------------------


def test_usbguard_lock_storage_rules(tmp_path):
    s = Sys(tmp_path)
    be = s.backend()
    st = be.lock_storage()
    rules = (tmp_path / L.USBGUARD_RULES).read_text()
    assert rules.startswith("# Managed by PortGuard - mode: storage")
    lines = [ln for ln in rules.splitlines() if ln and not ln.startswith("#")]
    assert lines == ["block with-interface one-of { 08:*:* }", "allow"]
    conf = (tmp_path / L.USBGUARD_CONF).read_text()
    assert "IPCAllowedGroups=\n" in conf and "IPCAllowedUsers=root" in conf
    assert "PresentDevicePolicy=apply-policy" in conf
    assert ["systemctl", "restart", "usbguard.service"] in s.runner.calls
    assert st.state is LockState.STORAGE_LOCKED and st.method == "usbguard"
    assert be.verify()


def test_usbguard_unlock_restores_everything(tmp_path):
    s = Sys(tmp_path)
    be = s.backend()
    before = snapshot(tmp_path)
    be.lock_storage()
    (tmp_path / L.SYS_USB / "usb1" / "authorized_default").write_text("0")  # usbguard did this
    add_device(tmp_path, "1-2", "0781", "5567", "Cruzer", [], authorized="0")
    st = be.unlock_storage()
    assert snapshot(tmp_path) == before
    assert not s.active and not s.enabled  # service was off before, so it is off again
    assert (tmp_path / L.SYS_USB / "usb1" / "authorized_default").read_text() == "1"
    assert (tmp_path / L.SYS_USB / "1-2" / "authorized").read_text() == "1"
    assert st.state is LockState.UNLOCKED
    assert be.store.load().originals == {}


def test_usbguard_previously_active_is_restarted_not_stopped(tmp_path):
    s = Sys(tmp_path, active=True, enabled=True)
    be = s.backend()
    be.lock_storage()
    be.unlock_storage()
    assert s.active and s.enabled
    assert (tmp_path / L.USBGUARD_RULES).read_text().startswith("# user's own rules")


def test_usbguard_block_all_with_generated_policy(tmp_path):
    s = Sys(tmp_path)
    be = s.backend()
    st = be.lock_all()
    rules = (tmp_path / L.USBGUARD_RULES).read_text()
    assert "mode: all" in rules
    assert 'allow id 046d:c52b' in rules  # keyboard receiver kept
    assert "0781:5567" not in rules  # storage device from generate-policy dropped
    assert "allow with-interface one-of { 03:*:* 09:*:* }" in rules
    assert not any(ln.strip() == "allow" for ln in rules.splitlines())
    assert st.state is LockState.ALL_LOCKED


def test_allowlist_rules_come_first(tmp_path):
    s = Sys(tmp_path)
    be = s.backend()
    be.lock_storage()
    be.allow_device(AllowedDevice.parse("0781:5567:4C530001"))
    rules = [ln for ln in (tmp_path / L.USBGUARD_RULES).read_text().splitlines()
             if ln and not ln.startswith("#")]
    assert rules[0] == 'allow id 0781:5567 serial "4C530001"'
    assert rules[1].startswith("block")
    be.remove_allowed(AllowedDevice.parse("0781:5567:4C530001"))
    assert "4C530001" not in (tmp_path / L.USBGUARD_RULES).read_text()


def test_build_rules_is_pure():
    text = L.build_usbguard_rules(LockMode.STORAGE, [AllowedDevice("aaaa", "bbbb")], [])
    assert "allow id aaaa:bbbb\n" in text


def test_patch_daemon_conf_appends_missing():
    out = L.patch_daemon_conf("# comment\nIPCAllowedUsers=alice\n")
    assert "IPCAllowedUsers=root" in out and "alice" not in out
    assert "RuleFile=/etc/usbguard/rules.conf" in out


# --- module fallback -------------------------------------------------------------


def test_modprobe_lock_and_unlock(tmp_path):
    s = Sys(tmp_path, usbguard=False)
    be = s.backend()
    before = snapshot(tmp_path)
    st = be.lock_storage()
    conf = (tmp_path / L.MODPROBE_CONF).read_text()
    for line in ("blacklist usb-storage", "blacklist uas", "install usb-storage /bin/false",
                 "install uas /bin/false"):
        assert line in conf
    assert s.runner.calls.index(["modprobe", "-r", "uas"]) < s.runner.calls.index(
        ["modprobe", "-r", "usb_storage"])
    assert st.state is LockState.STORAGE_LOCKED and not st.partial and st.method == "modprobe"
    st = be.unlock_storage()
    assert snapshot(tmp_path) == before
    assert ["modprobe", "usb_storage"] in s.runner.calls
    assert st.state is LockState.UNLOCKED


def test_modprobe_busy_drive(tmp_path):
    s = Sys(tmp_path, usbguard=False)
    s.busy = True
    be = s.backend()
    st = be.lock_storage()
    assert st.partial and W_DRIVES_IN_USE in st.warnings
    assert (tmp_path / L.MODPROBE_CONF).exists()  # still blocks new drives after reboot
    assert not be.verify()


def test_block_all_needs_usbguard(tmp_path):
    be = Sys(tmp_path, usbguard=False).backend()
    with pytest.raises(Unsupported):
        be.lock_all()
    assert not (tmp_path / L.MODPROBE_CONF).exists()


def test_builtin_usb_storage_unsupported(tmp_path):
    s = Sys(tmp_path, usbguard=False)
    (tmp_path / L.SYS_MODULE / "usb_storage" / "initstate").unlink()
    with pytest.raises(Unsupported):
        s.backend().lock_storage()


def test_refuses_when_root_on_usb(tmp_path):
    s = Sys(tmp_path)
    be = s.backend()
    be._block_on_usb = lambda name, depth=0: True  # type: ignore[method-assign]
    with pytest.raises(UnsafeOperation):
        be.lock_storage()


# --- read-only ---------------------------------------------------------------------


def test_read_only_udev_rule(tmp_path):
    s = Sys(tmp_path, usbguard=False)
    be = s.backend()
    before = snapshot(tmp_path)
    st = be.set_read_only(True)
    rule = (tmp_path / L.UDEV_RULE).read_text()
    assert 'ENV{ID_BUS}=="usb"' in rule and "--setro %N" in rule
    assert ["udevadm", "control", "--reload"] in s.runner.calls
    assert st.state is LockState.READ_ONLY
    st = be.set_read_only(False)
    assert snapshot(tmp_path) == before and st.state is LockState.UNLOCKED


def test_lock_from_read_only_switches_mode(tmp_path):
    s = Sys(tmp_path)
    be = s.backend()
    before = snapshot(tmp_path)
    be.set_read_only(True)
    assert be.lock_storage().state is LockState.STORAGE_LOCKED
    assert not (tmp_path / L.UDEV_RULE).exists()
    be.restore_original()
    assert snapshot(tmp_path) == before


def test_restore_original_everything(tmp_path):
    s = Sys(tmp_path)
    be = s.backend()
    before = snapshot(tmp_path)
    be.lock_all()
    be.allow_device(AllowedDevice.parse("0781:5567"))
    st = be.restore_original()
    assert snapshot(tmp_path) == before
    saved = be.store.load()
    assert st.state is LockState.UNLOCKED and saved.originals == {} and saved.allowlist == []


def test_restore_on_untouched_system_changes_nothing(tmp_path):
    s = Sys(tmp_path)
    be = s.backend()
    before = snapshot(tmp_path)
    be.restore_original()
    assert snapshot(tmp_path) == before
    mutating = [c for c in s.runner.calls
                if c[0] in ("modprobe", "udevadm", "blockdev") or c[:2] in (
                    ["systemctl", "restart"], ["systemctl", "stop"], ["systemctl", "disable"])]
    assert mutating == []


# --- devices ----------------------------------------------------------------------


@needs_posix_names
def test_list_devices(tmp_path):
    s = Sys(tmp_path)
    add_device(tmp_path, "1-1", "046d", "c52b", "USB Receiver", ["03", "03"])
    add_device(tmp_path, "1-2", "0781", "5567", "Cruzer", ["08"], serial="4C53", bound=False)
    add_device(tmp_path, "1-3", "0bda", "5689", "Webcam", ["0e", "0e", "01"])
    devs = s.backend().list_devices()
    assert [d.name for d in devs] == ["Cruzer", "USB Receiver", "Webcam"]
    stick, recv, cam = devs
    assert stick.is_storage and stick.blocked and stick.serial == "4C53"
    assert recv.category == "input" and not recv.blocked
    assert cam.category == "camera"


def test_install_usbguard_stops_service(tmp_path):
    s = Sys(tmp_path, usbguard=False)
    be = s.backend()
    s.usbguard = False

    def which(name):
        return "/usr/bin/apt-get" if name == "apt-get" else None

    be.which = which
    L.install_usbguard(be)
    assert ["apt-get", "install", "-y", "usbguard"] in s.runner.calls
    assert ["systemctl", "disable", "--now", "usbguard.service"] in s.runner.calls
