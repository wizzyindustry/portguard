"""Linux backend: USBGuard (preferred) or a kernel-module blacklist, plus a udev
rule for read-only mode. Every file and command is documented in
docs/HOW_IT_WORKS.md.

All paths are resolved against `root` so tests can run against a fake
filesystem tree. Nothing here ever renames or deletes kernel module files.
"""

from __future__ import annotations

import os
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .backend import (
    W_DRIVES_IN_USE,
    W_PARTIAL,
    W_READ_ONLY_BEST_EFFORT,
    W_REPLUG_REQUIRED,
    W_STATE_UNREADABLE,
    W_USBGUARD_IPC_ACL,
    AllowedDevice,
    BackendError,
    Capabilities,
    LockMode,
    LockState,
    Mechanism,
    Status,
    UnsafeOperation,
    Unsupported,
    UsbBackend,
    UsbDevice,
)
from .paths import atomic_write, ensure_dir
from .runner import CommandRunner
from .state import SavedState, StateStore

MODPROBE_CONF = "etc/modprobe.d/portguard-usb-storage.conf"
UDEV_RULE = "etc/udev/rules.d/80-portguard-readonly.rules"
USBGUARD_RULES = "etc/usbguard/rules.conf"
USBGUARD_CONF = "etc/usbguard/usbguard-daemon.conf"
USBGUARD_IPC_DIR = "etc/usbguard/IPCAccessControl.d"
SYS_USB = "sys/bus/usb/devices"
SYS_MODULE = "sys/module"
SYS_BLOCK = "sys/class/block"
SERVICE = "usbguard.service"

MARKER = "# Managed by PortGuard"
_MODE_RE = re.compile(r"^# Managed by PortGuard - mode: (storage|all)\s*$", re.M)
_STORAGE_IFACE_RE = re.compile(r"\b08:[0-9a-f*]{1,2}:[0-9a-f*]{1,2}\b", re.I)

MODPROBE_CONTENT = f"""{MARKER}
# Blocks USB mass storage. Delete this file (or click Unlock) to undo.
blacklist usb-storage
blacklist uas
install usb-storage /bin/false
install uas /bin/false
"""

# Settings PortGuard enforces in usbguard-daemon.conf.
DAEMON_SETTINGS = {
    "RuleFile": "/etc/usbguard/rules.conf",
    "PresentDevicePolicy": "apply-policy",  # also re-check devices already plugged in
    "IPCAllowedUsers": "root",  # only root may change the policy over IPC
    "IPCAllowedGroups": "",
}

_IFACE_CATEGORY = [
    ("08", "storage"), ("06", "phone"), ("0e", "camera"), ("01", "audio"),
    ("07", "printer"), ("02", "network"), ("0a", "network"), ("e0", "bluetooth"),
    ("03", "input"), ("09", "hub"),
]


def build_usbguard_rules(mode: LockMode, allowlist: list[AllowedDevice],
                         generated: list[str]) -> str:
    lines = [
        f"{MARKER} - mode: {mode.value}",
        "# Do not edit: PortGuard rewrites this file. Your original rules are",
        "# backed up in /var/lib/portguard/backup and restored on unlock/uninstall.",
        "",
        "# 1. Trusted drives (PortGuard allow-list)",
    ]
    for d in allowlist:
        rule = f"allow id {d.vendor_id}:{d.product_id}"
        if d.serial:
            rule += f' serial "{d.serial}"'  # serial charset is validated, no quoting issues
        lines.append(rule)
    lines += [
        "",
        "# 2. Block any device that has a USB mass-storage interface (class 08)",
        "block with-interface one-of { 08:*:* }",
        "",
    ]
    if mode is LockMode.STORAGE:
        lines += ["# 3. Allow every other device (keyboards, mice, webcams, audio, ...)", "allow"]
    else:
        lines += ["# 3. Devices connected when the lock was applied (usbguard generate-policy)"]
        lines += generated
        lines += [
            "",
            "# 4. Keyboards, mice and hubs plugged in later",
            "allow with-interface one-of { 03:*:* 09:*:* }",
            "",
            "# Everything else is blocked (ImplicitPolicyTarget=block)",
        ]
    return "\n".join(lines) + "\n"


def filter_generated_policy(text: str) -> list[str]:
    """Keep `allow` rules from generate-policy, minus anything with storage."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("allow ") and not _STORAGE_IFACE_RE.search(line):
            out.append(line)
    return out


def patch_daemon_conf(text: str | None) -> str:
    seen: set[str] = set()
    out: list[str] = []
    for line in (text or "").splitlines():
        key = line.split("=", 1)[0].strip()
        if "=" in line and not line.lstrip().startswith("#") and key in DAEMON_SETTINGS:
            out.append(f"{key}={DAEMON_SETTINGS[key]}")
            seen.add(key)
        else:
            out.append(line)
    missing = [k for k in DAEMON_SETTINGS if k not in seen]
    if missing:
        out += ["", f"{MARKER}"] + [f"{k}={DAEMON_SETTINGS[k]}" for k in missing]
    return "\n".join(out) + "\n"


class LinuxBackend(UsbBackend):
    def __init__(
        self,
        store: StateStore,
        data_dir: Path,
        *,
        root: Path = Path("/"),
        runner: CommandRunner | None = None,
        which: Callable[[str], str | None] = shutil.which,
        secure: bool = False,
    ) -> None:
        self.store = store
        self.data_dir = data_dir
        self.root = root
        self.runner = runner or CommandRunner()
        self.which = which
        self.secure = secure

    # -- small helpers ---------------------------------------------------------

    def _p(self, rel: str) -> Path:
        return self.root / rel

    def _read(self, rel: str | Path) -> str | None:
        p = rel if isinstance(rel, Path) else self._p(rel)
        try:
            return p.read_text(encoding="utf-8", errors="replace")
        except (FileNotFoundError, NotADirectoryError):
            return None

    def _write(self, rel: str, text: str, *, private: bool) -> None:
        atomic_write(self._p(rel), text, secure=self.secure, private=private)

    def _run(self, *args: str) -> Any:
        return self.runner.run(list(args))

    def _backup_dir(self) -> Path:
        d = self.data_dir / "backup"
        ensure_dir(d, secure=self.secure, private=True)
        return d

    def _backup_file(self, st: SavedState, rel: str) -> None:
        key = f"file:/{rel}"
        if key in st.originals:
            return
        p = self._p(rel)
        if p.exists():
            name = rel.replace("/", "__")
            atomic_write(self._backup_dir() / name, p.read_bytes(),
                         secure=self.secure, private=True)
            st.remember(key, True, {"backup": name, "mode": p.stat().st_mode & 0o7777})
        else:
            st.remember(key, False)
        self.store.save(st)  # persist the record before the file is changed

    def _restore_file(self, st: SavedState, rel: str) -> bool:
        """Put the original file back. Returns False if there was no record."""
        key = f"file:/{rel}"
        orig = st.originals.get(key)
        if orig is None:
            return False
        p = self._p(rel)
        if orig.exists and isinstance(orig.value, dict):
            backup = self.data_dir / "backup" / str(orig.value["backup"])
            data = backup.read_bytes()
            mode = int(orig.value.get("mode", 0o644))
            atomic_write(p, data, secure=False, private=False)
            if os.name != "nt":
                os.chmod(p, mode)
            try:
                backup.unlink()
            except OSError:
                pass
        else:
            try:
                p.unlink()
            except FileNotFoundError:
                pass
        st.forget(key)
        return True

    def usbguard_available(self) -> bool:
        return self.which("usbguard") is not None and self._p("etc/usbguard").is_dir()

    def _service_state(self) -> tuple[bool, bool]:
        enabled = self._run("systemctl", "is-enabled", SERVICE).stdout.strip() == "enabled"
        active = self._run("systemctl", "is-active", SERVICE).stdout.strip() == "active"
        return enabled, active

    def _module_loaded(self, name: str) -> bool:
        return (self._p(SYS_MODULE) / name / "initstate").exists()

    def _module_builtin(self, name: str) -> bool:
        d = self._p(SYS_MODULE) / name
        return d.exists() and not (d / "initstate").exists()

    def _usb_controllers(self) -> list[Path]:
        base = self._p(SYS_USB)
        if not base.is_dir():
            return []
        return sorted(p for p in base.iterdir() if re.fullmatch(r"usb\d+", p.name))

    def _usb_block_devices(self) -> list[str]:
        base = self._p(SYS_BLOCK)
        if not base.is_dir():
            return []
        return sorted(p.name for p in base.iterdir() if "/usb" in os.path.realpath(p))

    def _block_on_usb(self, name: str, depth: int = 0) -> bool:
        p = self._p(SYS_BLOCK) / name
        if not p.exists() or depth > 8:
            return False
        if "/usb" in os.path.realpath(p):
            return True
        slaves = p / "slaves"  # device-mapper (LVM/LUKS) sits on top of real disks
        if slaves.is_dir():
            return any(self._block_on_usb(s.name, depth + 1) for s in slaves.iterdir())
        return False

    def root_on_usb(self) -> bool:
        mounts = self._read("proc/self/mounts") or ""
        for line in mounts.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1] == "/" and parts[0].startswith("/dev/"):
                src = parts[0]
                if self.root == Path("/"):
                    src = os.path.realpath(src)
                return self._block_on_usb(Path(src).name)
        return False

    # -- USBGuard -------------------------------------------------------------

    def _usbguard_apply(self, st: SavedState, mode: LockMode) -> None:
        self._backup_file(st, USBGUARD_RULES)
        self._backup_file(st, USBGUARD_CONF)
        if "service:usbguard" not in st.originals:
            enabled, active = self._service_state()
            defaults = {
                c.name: (self._read(c / "authorized_default") or "1").strip()
                for c in self._usb_controllers()
            }
            st.remember("service:usbguard", True,
                        {"enabled": enabled, "active": active, "authorized_default": defaults})
            self.store.save(st)
        generated: list[str] = []
        if mode is LockMode.ALL:
            res = self._run("usbguard", "generate-policy", "--no-hashes")
            if not res.ok:
                raise BackendError(f"usbguard generate-policy failed: {res.stderr.strip()}")
            generated = filter_generated_policy(res.stdout)
        self._write(USBGUARD_RULES, build_usbguard_rules(mode, st.allowlist, generated),
                    private=True)
        self._write(USBGUARD_CONF, patch_daemon_conf(self._read(USBGUARD_CONF)), private=True)
        self._run("systemctl", "enable", SERVICE)
        res = self._run("systemctl", "restart", SERVICE)
        if not res.ok:
            # Never leave a half-configured daemon behind.
            self._usbguard_revert(st)
            raise BackendError(f"could not start USBGuard: {res.stderr.strip()}")

    def _usbguard_revert(self, st: SavedState) -> None:
        had_rules = self._restore_file(st, USBGUARD_RULES)
        self._restore_file(st, USBGUARD_CONF)
        svc = st.originals.get("service:usbguard")
        if svc is not None and isinstance(svc.value, dict):
            val = svc.value
            if val.get("active"):
                self._run("systemctl", "restart", SERVICE)
            else:
                self._run("systemctl", "stop", SERVICE)
                self._reauthorize(val.get("authorized_default") or {})
            if not val.get("enabled"):
                self._run("systemctl", "disable", SERVICE)
            st.forget("service:usbguard")
        elif not had_rules:
            # No record (state lost): make sure nothing stays blocked by our rules.
            rules = self._read(USBGUARD_RULES) or ""
            if MARKER in rules:
                self._write(USBGUARD_RULES, f"{MARKER} - unlocked\nallow\n", private=True)
                self._run("systemctl", "restart", SERVICE)

    def _reauthorize(self, defaults: dict[str, str]) -> None:
        """After stopping USBGuard, undo the kernel authorization it left behind."""
        for ctrl in self._usb_controllers():
            value = defaults.get(ctrl.name, "1")
            if value not in ("0", "1", "2", "-1"):
                value = "1"
            try:
                (ctrl / "authorized_default").write_text(value)
            except OSError:
                pass
        base = self._p(SYS_USB)
        if base.is_dir():
            for dev in base.iterdir():
                auth = dev / "authorized"
                if ":" not in dev.name and (self._read(auth) or "").strip() == "0":
                    try:
                        auth.write_text("1")
                    except OSError:
                        pass

    # -- module blacklist ----------------------------------------------------------

    def _modprobe_apply(self, st: SavedState) -> list[str]:
        if self._module_builtin("usb_storage"):
            raise Unsupported("usb-storage is built into this kernel; install USBGuard",
                              reason="usb_storage_builtin")
        self._backup_file(st, MODPROBE_CONF)
        self._write(MODPROBE_CONF, MODPROBE_CONTENT, private=False)
        busy = []
        for mod in ("uas", "usb_storage"):  # uas depends on usb_storage: unload it first
            if self._module_loaded(mod):
                self._run("modprobe", "-r", mod)
                if self._module_loaded(mod):
                    busy.append(mod)
        return busy

    def _modprobe_revert(self, st: SavedState) -> None:
        if not self._restore_file(st, MODPROBE_CONF):
            try:
                if MARKER in (self._read(MODPROBE_CONF) or ""):
                    self._p(MODPROBE_CONF).unlink()
            except FileNotFoundError:
                pass
        self._run("modprobe", "usb_storage")
        self._run("modprobe", "uas")

    # -- read-only udev rule ---------------------------------------------------

    def _udev_rule(self) -> str:
        blockdev = self.which("blockdev") or "/sbin/blockdev"
        return (
            f"{MARKER}: make USB block devices read-only (best effort).\n"
            'ACTION=="add|change", SUBSYSTEM=="block", ENV{ID_BUS}=="usb", '
            f'RUN+="{blockdev} --setro %N"\n'
        )

    def _readonly_apply(self, st: SavedState) -> None:
        self._backup_file(st, UDEV_RULE)
        self._write(UDEV_RULE, self._udev_rule(), private=False)
        self._run("udevadm", "control", "--reload")
        self._run("udevadm", "trigger", "--action=change", "--subsystem-match=block")

    def _readonly_revert(self, st: SavedState) -> None:
        if not self._restore_file(st, UDEV_RULE):
            p = self._p(UDEV_RULE)
            if MARKER in (self._read(UDEV_RULE) or ""):
                p.unlink()
        self._run("udevadm", "control", "--reload")
        for name in self._usb_block_devices():
            self._run("blockdev", "--setrw", f"/dev/{name}")

    # -- interface ---------------------------------------------------------------

    def status(self) -> Status:
        saved = self.store.load()
        warnings: list[str] = []
        if saved.corrupt:
            warnings.append(W_STATE_UNREADABLE)
        mechs: list[Mechanism] = []

        try:
            rules = self._read(USBGUARD_RULES)
            rules_readable = True
        except PermissionError:  # 0600 root: the unprivileged GUI cannot read it
            rules, rules_readable = None, False
        ug_mode: str | None = None
        if rules_readable:
            m = _MODE_RE.search(rules or "")
            ug_mode = m.group(1) if m else None
        elif saved.method == "usbguard":
            ug_mode = "all" if saved.mode is LockState.ALL_LOCKED else "storage"

        ug_active = False
        if self.usbguard_available():
            ug_active = self._run("systemctl", "is-active", SERVICE).stdout.strip() == "active"
            mechs.append(Mechanism("usbguard.rules", "USBGuard rules written by PortGuard",
                                   ug_mode is not None))
            mechs.append(Mechanism("usbguard.service", "USBGuard daemon running", ug_active))

        try:
            modprobe_on = MARKER in (self._read(MODPROBE_CONF) or "")
        except PermissionError:
            modprobe_on = False
        loaded = self._module_loaded("usb_storage")
        mechs.append(Mechanism("modprobe.blacklist", "usb-storage/uas kernel modules blacklisted",
                               modprobe_on))
        mechs.append(Mechanism("kernel.usb_storage_unloaded",
                               "usb-storage kernel module not loaded", not loaded))
        try:
            udev_on = MARKER in (self._read(UDEV_RULE) or "")
        except PermissionError:
            udev_on = False
        mechs.append(Mechanism("udev.readonly", "udev rule making USB disks read-only", udev_on))

        partial = False
        method = ""
        if ug_mode is not None:
            state = LockState.ALL_LOCKED if ug_mode == "all" else LockState.STORAGE_LOCKED
            partial = not ug_active
            method = "usbguard"
            ipc = self._p(USBGUARD_IPC_DIR)
            try:
                if ipc.is_dir() and any(ipc.iterdir()):
                    warnings.append(W_USBGUARD_IPC_ACL)
            except PermissionError:
                pass
        elif modprobe_on:
            state = LockState.STORAGE_LOCKED
            method = "modprobe"
            if loaded:
                partial = True
                warnings.append(W_DRIVES_IN_USE)
        elif udev_on:
            state = LockState.READ_ONLY
            method = "udev"
            warnings.append(W_READ_ONLY_BEST_EFFORT)
        else:
            state = LockState.UNLOCKED
        if partial:
            warnings.append(W_PARTIAL)
        return Status(state, mechs, partial, warnings, method)

    def _lock(self, mode: LockMode) -> Status:
        if self.root_on_usb():
            raise UnsafeOperation("Linux itself is running from a USB disk", reason="system_on_usb")
        st = self.store.load()
        current = self.status()
        if current.state is LockState.READ_ONLY:
            self._readonly_revert(st)
        extra = [W_REPLUG_REQUIRED]
        if self.usbguard_available():
            if current.method == "modprobe":
                self._modprobe_revert(st)  # switch to the better mechanism
            self._usbguard_apply(st, mode)
            st.method = "usbguard"
        else:
            if mode is LockMode.ALL:
                raise Unsupported("block-all mode needs USBGuard", reason="needs_usbguard")
            busy = self._modprobe_apply(st)
            if busy:
                extra.append(W_DRIVES_IN_USE)
            st.method = "modprobe"
        st.mode = LockState.ALL_LOCKED if mode is LockMode.ALL else LockState.STORAGE_LOCKED
        self.store.save(st)
        return self._with(self.status(), extra)

    def lock_storage(self) -> Status:
        return self._lock(LockMode.STORAGE)

    def lock_all(self) -> Status:
        return self._lock(LockMode.ALL)

    def unlock_storage(self) -> Status:
        st = self.store.load()
        current = self.status()
        if current.method == "usbguard" or "service:usbguard" in st.originals:
            self._usbguard_revert(st)
        if current.method == "modprobe" or f"file:/{MODPROBE_CONF}" in st.originals:
            self._modprobe_revert(st)
        st.mode = LockState.UNLOCKED
        st.method = ""
        self.store.save(st)
        return self._with(self.status(), [W_REPLUG_REQUIRED])

    def set_read_only(self, enabled: bool) -> Status:
        if enabled:
            if self.status().state in (LockState.STORAGE_LOCKED, LockState.ALL_LOCKED):
                self.unlock_storage()
            st = self.store.load()
            self._readonly_apply(st)
            st.mode = LockState.READ_ONLY
            st.method = "udev"
        else:
            st = self.store.load()
            self._readonly_revert(st)
            st.mode = LockState.UNLOCKED
            st.method = ""
        self.store.save(st)
        return self._with(self.status(), [W_REPLUG_REQUIRED])

    @staticmethod
    def _with(status: Status, extra: list[str]) -> Status:
        for w in extra:
            if w not in status.warnings:
                status.warnings.append(w)
        return status

    def list_devices(self) -> list[UsbDevice]:
        base = self._p(SYS_USB)
        if not base.is_dir():
            return []
        allow = self.store.load().allowlist
        out = []
        for d in sorted(base.iterdir()):
            if not re.fullmatch(r"\d+-[\d.]+", d.name):
                continue  # skip root hubs (usbN) and interface entries (1-1:1.0)

            def rd(name: str, d: Path = d) -> str:
                return (self._read(d / name) or "").strip()

            vid, pid = rd("idVendor").lower(), rd("idProduct").lower()
            if not (re.fullmatch(r"[0-9a-f]{4}", vid) and re.fullmatch(r"[0-9a-f]{4}", pid)):
                continue
            ifaces = [i for i in d.iterdir() if i.name.startswith(d.name + ":")]
            classes: dict[str, bool] = {}
            iface_names = ""
            for i in ifaces:
                cls = (self._read(i / "bInterfaceClass") or "").strip().lower()
                if cls:
                    classes[cls] = classes.get(cls, False) or (i / "driver").exists()
                iface_names += " " + (self._read(i / "interface") or "")
            dev_cls = rd("bDeviceClass").lower()
            if dev_cls and dev_cls not in ("00", "ef", "ff") and dev_cls not in classes:
                classes[dev_cls] = True
            category = next((c for code, c in _IFACE_CATEGORY if code in classes), "other")
            if category == "phone" and "mtp" not in iface_names.lower():
                category = "camera"  # still-image class without MTP = digital camera
            is_storage = "08" in classes
            authorized = rd("authorized") != "0"
            serial = rd("serial") or None
            name = " ".join(x for x in (rd("manufacturer"), rd("product")) if x) or "USB device"
            dev = UsbDevice(vid, pid, name, category, serial, True, is_storage, False)
            trusted = any(a.matches(dev) for a in allow)
            blocked = (not authorized) or (is_storage and not classes.get("08", False)
                                           and not trusted)
            out.append(UsbDevice(vid, pid, name, category, serial, True, is_storage, blocked))
        return sorted(out, key=lambda x: (x.category != "storage", x.name.lower()))

    def allowed_devices(self) -> list[AllowedDevice]:
        return list(self.store.load().allowlist)

    def _update_allowlist(self, fn: Callable[[list[AllowedDevice]], list[AllowedDevice]]) -> Status:
        if not self.usbguard_available():
            raise Unsupported("trusted drives need USBGuard", reason="needs_usbguard")
        st = self.store.load()
        st.allowlist = fn(st.allowlist)
        self.store.save(st)
        current = self.status()
        if current.method == "usbguard":
            mode = LockMode.ALL if current.state is LockState.ALL_LOCKED else LockMode.STORAGE
            self._usbguard_apply(st, mode)
            self.store.save(st)
        return self.status()

    def allow_device(self, device: AllowedDevice) -> Status:
        return self._update_allowlist(
            lambda lst: [d for d in lst if d.spec != device.spec] + [device])

    def remove_allowed(self, device: AllowedDevice) -> Status:
        return self._update_allowlist(lambda lst: [d for d in lst if d.spec != device.spec])

    def verify(self) -> bool:
        actual = self.status()
        return actual.state is self.store.load().mode and not actual.partial

    def _applied(self, st: SavedState, rel: str) -> bool:
        """Did PortGuard write this file (recorded original, or our marker in it)?"""
        try:
            return f"file:/{rel}" in st.originals or MARKER in (self._read(rel) or "")
        except PermissionError:
            return True

    def restore_original(self) -> Status:
        """Undo only what PortGuard applied; never touch mechanisms it did not use."""
        st = self.store.load()
        self._usbguard_revert(st)
        if self._applied(st, MODPROBE_CONF):
            self._modprobe_revert(st)
        if self._applied(st, UDEV_RULE):
            self._readonly_revert(st)
        for key in [k for k in st.originals if k.startswith("file:/")]:
            self._restore_file(st, key[len("file:/"):])
        st.originals.clear()
        st.allowlist.clear()
        st.mode = LockState.UNLOCKED
        st.method = ""
        self.store.save(st)
        return self.status()

    def capabilities(self) -> Capabilities:
        ug = self.usbguard_available()
        notes = ["read_only_best_effort"]
        if not ug:
            notes.append("usbguard_missing")
        return Capabilities(read_only=True, allow_list=ug, block_all=ug, notes=notes)


# -- installing USBGuard (only with the user's consent, via the helper) ----------

_INSTALLERS: list[tuple[str, list[str]]] = [
    ("apt-get", ["apt-get", "install", "-y", "usbguard"]),
    ("dnf", ["dnf", "install", "-y", "usbguard"]),
    ("pacman", ["pacman", "-S", "--noconfirm", "--needed", "usbguard"]),
    ("zypper", ["zypper", "--non-interactive", "install", "usbguard"]),
]


def install_usbguard(backend: LinuxBackend) -> None:
    if backend.usbguard_available():
        return
    for tool, cmd in _INSTALLERS:
        if backend.which(tool):
            res = backend.runner.run(cmd, timeout=900)
            if not res.ok:
                raise BackendError(f"{tool} failed: {res.stderr.strip()[-500:]}")
            break
    else:
        raise Unsupported("no supported package manager found", reason="no_package_manager")
    # Some distributions start USBGuard right after install with a block-by-default
    # policy. PortGuard only wants it when the user clicks Lock, so stop it and
    # undo any kernel authorization changes it made.
    backend.runner.run(["systemctl", "disable", "--now", SERVICE])
    backend._reauthorize({})
