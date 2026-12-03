"""Windows backend: Removable Storage Access policy + USB storage driver services.

Every key and value touched here is documented in docs/HOW_IT_WORKS.md.

Layers applied by lock_storage():
  1. HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\RemovableStorageDevices
     Deny_All = 1 (the "All Removable Storage classes: Deny all access" policy;
     registry-backed, so it also works on Home editions without gpedit).
  2. HKLM\\SYSTEM\\CurrentControlSet\\Services\\USBSTOR      Start = 4 (disabled)
     HKLM\\SYSTEM\\CurrentControlSet\\Services\\UASPStor     Start = 4 (USB Attached
     SCSI drives use this driver instead of USBSTOR).
Read-only mode sets Deny_Write = 1 under the Removable Disks class GUID.

The original value of everything is recorded before the first change, and
unlock/restore put exactly that value back (or delete what did not exist).
"""

from __future__ import annotations

import re
from typing import Any, Protocol

from .backend import (
    W_DOMAIN_JOINED,
    W_MDM_ENROLLED,
    W_PARTIAL,
    W_PREEXISTING_POLICY,
    W_REPLUG_REQUIRED,
    W_STATE_UNREADABLE,
    Capabilities,
    LockState,
    Mechanism,
    PermissionDenied,
    Status,
    UnsafeOperation,
    Unsupported,
    UsbBackend,
    UsbDevice,
)
from .runner import CommandRunner
from .state import SavedState, StateStore

POLICY_KEY = r"SOFTWARE\Policies\Microsoft\Windows\RemovableStorageDevices"
REMOVABLE_DISKS_GUID = "{53f5630d-b6bf-11d0-94f2-00a0c91efb8b}"
READONLY_KEY = POLICY_KEY + "\\" + REMOVABLE_DISKS_GUID
USBSTOR_KEY = r"SYSTEM\CurrentControlSet\Services\USBSTOR"
UASPSTOR_KEY = r"SYSTEM\CurrentControlSet\Services\UASPStor"
ENROLLMENTS_KEY = r"SOFTWARE\Microsoft\Enrollments"
# Internal enrollments Windows creates on unmanaged PCs (not real device management).
_BUILTIN_ENROLLMENT_PROVIDERS = {
    "local authority", "cloud authority", "deploy authority", "wmi_bridge_server",
    "sccm", "windowsupdateforbusiness",
}

SERVICE_DEMAND_START = 3  # Windows default for USBSTOR / UASPStor
SERVICE_DISABLED = 4

METHOD = "registry"


class Registry(Protocol):
    """Minimal HKLM access. The real one uses winreg; tests use a dict."""

    def get_value(self, key: str, name: str) -> Any | None: ...
    def set_dword(self, key: str, name: str, value: int) -> None: ...
    def delete_value(self, key: str, name: str) -> None: ...
    def key_exists(self, key: str) -> bool: ...
    def delete_key_if_empty(self, key: str) -> None: ...
    def subkeys(self, key: str) -> list[str]: ...


class WinRegistry:
    """HKEY_LOCAL_MACHINE through the standard-library winreg module (64-bit view)."""

    def __init__(self) -> None:
        import winreg  # imported lazily so the module loads on Linux for tests

        self._w: Any = winreg
        self._view: int = self._w.KEY_WOW64_64KEY

    def _open(self, key: str, access: int) -> Any:
        return self._w.OpenKey(self._w.HKEY_LOCAL_MACHINE, key, 0, access | self._view)

    def get_value(self, key: str, name: str) -> Any | None:
        try:
            with self._open(key, self._w.KEY_READ) as k:
                return self._w.QueryValueEx(k, name)[0]
        except FileNotFoundError:
            return None

    def set_dword(self, key: str, name: str, value: int) -> None:
        try:
            with self._w.CreateKeyEx(
                self._w.HKEY_LOCAL_MACHINE, key, 0, self._w.KEY_SET_VALUE | self._view
            ) as k:
                self._w.SetValueEx(k, name, 0, self._w.REG_DWORD, int(value))
        except PermissionError as exc:
            raise PermissionDenied(f"cannot write HKLM\\{key}") from exc

    def delete_value(self, key: str, name: str) -> None:
        try:
            with self._open(key, self._w.KEY_SET_VALUE) as k:
                self._w.DeleteValue(k, name)
        except FileNotFoundError:
            pass
        except PermissionError as exc:
            raise PermissionDenied(f"cannot write HKLM\\{key}") from exc

    def key_exists(self, key: str) -> bool:
        try:
            with self._open(key, self._w.KEY_READ):
                return True
        except FileNotFoundError:
            return False

    def subkeys(self, key: str) -> list[str]:
        out: list[str] = []
        try:
            with self._open(key, self._w.KEY_READ) as k:
                i = 0
                while True:
                    try:
                        out.append(self._w.EnumKey(k, i))
                    except OSError:
                        break
                    i += 1
        except FileNotFoundError:
            pass
        return out

    def delete_key_if_empty(self, key: str) -> None:
        try:
            with self._open(key, self._w.KEY_READ) as k:
                n_sub, n_val, _ = self._w.QueryInfoKey(k)
            if n_sub == 0 and n_val == 0:
                self._w.DeleteKeyEx(self._w.HKEY_LOCAL_MACHINE, key, self._view, 0)
        except FileNotFoundError:
            pass
        except PermissionError as exc:
            raise PermissionDenied(f"cannot delete HKLM\\{key}") from exc


class SystemInfo(Protocol):
    def usb_entities(self) -> list[dict[str, Any]]: ...
    def system_disk_on_usb(self) -> bool: ...
    def domain_joined(self) -> bool: ...


class WmiSystemInfo:
    """Device listing and environment checks via WMI (the `wmi` package)."""

    def _conn(self) -> Any:
        try:
            import pythoncom  # type: ignore[import-not-found,unused-ignore]

            pythoncom.CoInitialize()  # required in worker threads
        except ImportError:
            pass
        import wmi  # type: ignore[import-not-found,unused-ignore]

        return wmi.WMI()

    def usb_entities(self) -> list[dict[str, Any]]:
        c = self._conn()
        rows = c.query(
            "SELECT DeviceID, Name, PNPClass, Service, ConfigManagerErrorCode "
            "FROM Win32_PnPEntity WHERE DeviceID LIKE 'USB%'"
        )
        return [
            {
                "DeviceID": r.DeviceID or "",
                "Name": r.Name or "",
                "PNPClass": r.PNPClass or "",
                "Service": r.Service or "",
                "ConfigManagerErrorCode": r.ConfigManagerErrorCode or 0,
            }
            for r in rows
        ]

    def system_disk_on_usb(self) -> bool:
        import os

        drive = os.environ.get("SystemDrive", "C:")
        try:
            c = self._conn()
            for ld in c.Win32_LogicalDisk(DeviceID=drive):
                for part in ld.associators("Win32_LogicalDiskToPartition"):
                    for disk in part.associators("Win32_DiskDriveToDiskPartition"):
                        if (disk.InterfaceType or "").upper() == "USB":
                            return True
        except Exception:
            return False
        return False

    def domain_joined(self) -> bool:
        try:
            import ctypes
            from ctypes import wintypes

            netapi = ctypes.WinDLL("netapi32")  # type: ignore[attr-defined,unused-ignore]
            name = wintypes.LPWSTR()
            status = ctypes.c_int()
            rc = netapi.NetGetJoinInformation(None, ctypes.byref(name), ctypes.byref(status))
            if rc == 0:
                netapi.NetApiBufferFree(name)
                return status.value == 3  # NetSetupDomainName
        except Exception:
            pass
        return False


_VIDPID_RE = re.compile(r"VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})")

_PNP_CATEGORY = {
    "diskdrive": "storage",
    "wpd": "phone",
    "hidclass": "input",
    "keyboard": "input",
    "mouse": "input",
    "image": "camera",
    "camera": "camera",
    "media": "audio",
    "audioendpoint": "audio",
    "printer": "printer",
    "net": "network",
    "bluetooth": "bluetooth",
    "ports": "serial",
}
# When a composite device has several functions, show the most notable one.
_CATEGORY_PRIORITY = ["storage", "phone", "camera", "network", "audio", "printer",
                      "bluetooth", "serial", "input", "hub", "other"]
_STORAGE_SERVICES = {"usbstor", "uaspstor"}


def parse_entities(entities: list[dict[str, Any]]) -> list[UsbDevice]:
    """Group Win32_PnPEntity rows into one UsbDevice per physical device."""
    groups: dict[str, dict[str, Any]] = {}
    for e in entities:
        dev_id: str = e.get("DeviceID", "")
        upper = dev_id.upper()
        if not upper.startswith("USB\\VID_"):
            continue  # skips ROOT_HUB entries and USBSTOR\ child disk nodes
        m = _VIDPID_RE.search(dev_id)
        if not m:
            continue
        vid, pid = m.group(1).lower(), m.group(2).lower()
        parts = dev_id.split("\\")
        instance = parts[2] if len(parts) > 2 else ""
        is_interface = "&MI_" in upper
        key = f"{vid}:{pid}" if is_interface else f"{vid}:{pid}:{instance}"
        g = groups.setdefault(key, {"vid": vid, "pid": pid, "name": "", "serial": None,
                                    "cats": set(), "storage": False, "error": False})
        if not is_interface:
            # Windows builds instance ids containing '&' when a device has no serial.
            if instance and "&" not in instance:
                g["serial"] = instance
            g["name"] = g["name"] or e.get("Name", "")
        elif not g["name"]:
            g["name"] = e.get("Name", "")
        pnp = (e.get("PNPClass") or "").lower()
        service = (e.get("Service") or "").lower()
        cat = _PNP_CATEGORY.get(pnp)
        if service in ("usbhub", "usbhub3"):
            cat = "hub"
        if service in _STORAGE_SERVICES or pnp == "diskdrive":
            cat = "storage"
            g["storage"] = True
        if pnp == "wpd":
            g["storage"] = True
        if cat:
            g["cats"].add(cat)
        if int(e.get("ConfigManagerErrorCode") or 0) != 0:
            g["error"] = True
    # Interface rows were keyed without the instance id; merge them into their parent.
    merged: dict[str, dict[str, Any]] = {}
    for key, g in groups.items():
        base = f"{g['vid']}:{g['pid']}"
        if key == base:
            parents = [k for k in groups if k.startswith(base + ":")]
            if parents:
                p = groups[parents[0]]
                p["cats"] |= g["cats"]
                p["storage"] = p["storage"] or g["storage"]
                p["error"] = p["error"] or g["error"]
                if not p["name"]:
                    p["name"] = g["name"]
                continue
        merged[key] = g
    out = []
    for g in merged.values():
        cats = g["cats"] or {"other"}
        category = next(c for c in _CATEGORY_PRIORITY if c in cats or c == "other")
        out.append(UsbDevice(
            vendor_id=g["vid"], product_id=g["pid"], name=g["name"] or "USB device",
            category=category, serial=g["serial"], connected=True,
            is_storage=g["storage"], blocked=g["storage"] and g["error"],
        ))
    return sorted(out, key=lambda d: (d.category != "storage", d.name.lower()))


class WindowsBackend(UsbBackend):
    def __init__(
        self,
        store: StateStore,
        registry: Registry | None = None,
        sysinfo: SystemInfo | None = None,
        runner: CommandRunner | None = None,
    ) -> None:
        self.store = store
        self.reg: Registry = registry if registry is not None else WinRegistry()
        self.sysinfo: SystemInfo = sysinfo if sysinfo is not None else WmiSystemInfo()
        self.runner = runner or CommandRunner()
        self._env_warnings: list[str] | None = None

    # -- helpers --------------------------------------------------------------

    def _lock_values(self) -> list[tuple[str, str, int]]:
        values = [(POLICY_KEY, "Deny_All", 1), (USBSTOR_KEY, "Start", SERVICE_DISABLED)]
        if self.reg.key_exists(UASPSTOR_KEY):
            values.append((UASPSTOR_KEY, "Start", SERVICE_DISABLED))
        return values

    @staticmethod
    def _readonly_values() -> list[tuple[str, str, int]]:
        return [(READONLY_KEY, "Deny_Write", 1)]

    @staticmethod
    def _vkey(key: str, name: str) -> str:
        return f"HKLM\\{key}\\{name}"

    @staticmethod
    def _kkey(key: str) -> str:
        return f"HKLM\\{key}\\"  # trailing backslash = the key itself

    def _apply(self, st: SavedState, values: list[tuple[str, str, int]]) -> None:
        for key, name, value in values:
            # Record which policy keys did not exist, so restore can remove them.
            if key.startswith("SOFTWARE\\Policies"):
                parent = key
                while parent.startswith(POLICY_KEY):
                    st.remember(self._kkey(parent), self.reg.key_exists(parent))
                    parent = parent.rsplit("\\", 1)[0]
            current = self.reg.get_value(key, name)
            st.remember(self._vkey(key, name), current is not None, current)
            self.reg.set_dword(key, name, value)

    def _revert(self, st: SavedState, values: list[tuple[str, str, int]],
                defaults: dict[str, int | None]) -> None:
        """Restore recorded originals. Without a record (state lost), fall back
        to the Windows defaults so unlock still works."""
        for key, name, _ in values:
            vk = self._vkey(key, name)
            orig = st.originals.get(vk)
            if orig is not None:
                if orig.exists and orig.value is not None:
                    self.reg.set_dword(key, name, int(orig.value))
                else:
                    self.reg.delete_value(key, name)
                st.forget(vk)
            else:
                default = defaults.get(name)
                if default is None:
                    self.reg.delete_value(key, name)
                else:
                    self.reg.set_dword(key, name, default)
        self._remove_created_keys(st)

    def _remove_created_keys(self, st: SavedState) -> None:
        """Delete policy keys PortGuard created, once no changed value lives under them.

        Deepest keys first; a key is only removed if it is empty, so values that
        someone else added later are never lost."""
        key_records = sorted((k for k in st.originals if k.endswith("\\")), key=len, reverse=True)
        for kk in key_records:
            still_needed = any(
                v.startswith(kk) and not v.endswith("\\") for v in st.originals
            )
            if still_needed:
                continue
            if not st.originals[kk].exists:
                self.reg.delete_key_if_empty(kk[len("HKLM\\"):-1])
            st.forget(kk)

    def _stop_storage_services(self) -> None:
        # Kernel drivers usually refuse to stop while a drive is attached; that is
        # fine, the user is told to replug. Errors are deliberately ignored.
        for svc in ("USBSTOR", "UASPStor"):
            self.runner.run(["sc.exe", "stop", svc], timeout=30)

    def environment_warnings(self) -> list[str]:
        if self._env_warnings is None:
            w = []
            if self.sysinfo.domain_joined():
                w.append(W_DOMAIN_JOINED)
            if self._mdm_enrolled():
                w.append(W_MDM_ENROLLED)
            self._env_warnings = w
        return list(self._env_warnings)

    def _mdm_enrolled(self) -> bool:
        """True for an active enrollment with a real MDM server (Intune: "MS DM Server").

        Windows creates internal enrollments ("Local Authority", "Cloud Authority",
        "Deploy Authority", ...) on ordinary home PCs; those are ignored."""
        for sub in self.reg.subkeys(ENROLLMENTS_KEY):
            key = f"{ENROLLMENTS_KEY}\\{sub}"
            provider = self.reg.get_value(key, "ProviderID")
            if not isinstance(provider, str) or not provider.strip():
                continue
            if provider.strip().lower() in _BUILTIN_ENROLLMENT_PROVIDERS:
                continue
            if self.reg.get_value(key, "EnrollmentState") == 1:
                return True
        return False

    def _finish(self, st: SavedState, mode: LockState, extra: list[str] | None = None) -> Status:
        st.mode = mode
        st.method = METHOD if mode is not LockState.UNLOCKED else ""
        self.store.save(st)
        status = self.status()
        for w in extra or []:
            if w not in status.warnings:
                status.warnings.append(w)
        return status

    # -- interface ------------------------------------------------------------

    def status(self) -> Status:
        def dword(key: str, name: str) -> int | None:
            v = self.reg.get_value(key, name)
            return v if isinstance(v, int) else None

        deny_all = dword(POLICY_KEY, "Deny_All") == 1
        usbstor = dword(USBSTOR_KEY, "Start") == SERVICE_DISABLED
        has_uasp = self.reg.key_exists(UASPSTOR_KEY)
        uasp = dword(UASPSTOR_KEY, "Start") == SERVICE_DISABLED if has_uasp else None
        deny_write = dword(READONLY_KEY, "Deny_Write") == 1

        mechs = [
            Mechanism("registry.deny_all", "Removable storage policy: deny all access", deny_all),
            Mechanism("service.usbstor", "USB mass-storage driver (USBSTOR) disabled", usbstor),
        ]
        if uasp is not None:
            mechs.append(Mechanism("service.uaspstor",
                                   "USB Attached SCSI driver (UASPStor) disabled", uasp))
        mechs.append(Mechanism("registry.deny_write",
                               "Removable disks policy: deny write access", deny_write))

        lock_flags = [deny_all, usbstor] + ([uasp] if uasp is not None else [])
        warnings = self.environment_warnings()
        saved = self.store.load()
        if saved.corrupt:
            warnings.append(W_STATE_UNREADABLE)
        partial = False
        if any(lock_flags):
            state = LockState.STORAGE_LOCKED
            partial = not all(lock_flags)
        elif deny_write:
            state = LockState.READ_ONLY
        else:
            state = LockState.UNLOCKED
        if partial:
            warnings.append(W_PARTIAL)
        # A lock that existed before PortGuard (e.g. set by IT) cannot be undone by unlock.
        for key, name, value in self._lock_values() + self._readonly_values():
            orig = saved.originals.get(self._vkey(key, name))
            if orig and orig.exists and orig.value == value:
                warnings.append(W_PREEXISTING_POLICY)
                break
        return Status(state, mechs, partial, warnings, METHOD if state is not
                      LockState.UNLOCKED else "")

    def lock_storage(self) -> Status:
        if self.sysinfo.system_disk_on_usb():
            raise UnsafeOperation("Windows itself is running from a USB disk",
                                  reason="system_on_usb")
        st = self.store.load()
        if self.status().state is LockState.READ_ONLY:
            self._revert(st, self._readonly_values(), {"Deny_Write": None})
        self._apply(st, self._lock_values())
        self._stop_storage_services()
        return self._finish(st, LockState.STORAGE_LOCKED, [W_REPLUG_REQUIRED])

    def lock_all(self) -> Status:
        raise Unsupported("block-all mode is Linux-only in this version", reason="linux_only")

    def unlock_storage(self) -> Status:
        st = self.store.load()
        self._revert(st, self._lock_values(),
                     {"Deny_All": None, "Start": SERVICE_DEMAND_START})
        return self._finish(st, LockState.UNLOCKED, [W_REPLUG_REQUIRED])

    def set_read_only(self, enabled: bool) -> Status:
        st = self.store.load()
        if enabled:
            if self.status().state is LockState.STORAGE_LOCKED:
                self._revert(st, self._lock_values(),
                             {"Deny_All": None, "Start": SERVICE_DEMAND_START})
            self._apply(st, self._readonly_values())
            return self._finish(st, LockState.READ_ONLY, [W_REPLUG_REQUIRED])
        self._revert(st, self._readonly_values(), {"Deny_Write": None})
        return self._finish(st, LockState.UNLOCKED, [W_REPLUG_REQUIRED])

    def list_devices(self) -> list[UsbDevice]:
        return parse_entities(self.sysinfo.usb_entities())

    def verify(self) -> bool:
        actual = self.status()
        return actual.state is self.store.load().mode and not actual.partial

    def restore_original(self) -> Status:
        st = self.store.load()
        for vk, orig in list(st.originals.items()):
            if vk.endswith("\\"):
                continue
            key, name = vk[len("HKLM\\"):].rsplit("\\", 1)
            if orig.exists and orig.value is not None:
                self.reg.set_dword(key, name, int(orig.value))
            else:
                self.reg.delete_value(key, name)
            st.forget(vk)
        self._remove_created_keys(st)
        st.originals.clear()
        st.allowlist.clear()
        return self._finish(st, LockState.UNLOCKED)

    def capabilities(self) -> Capabilities:
        return Capabilities(
            read_only=True,
            allow_list=False,
            block_all=False,
            notes=["allowlist_linux_only", "block_all_linux_only"],
        )
