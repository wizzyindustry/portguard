"""Abstract USB backend interface shared by the Windows and Linux backends."""

from __future__ import annotations

import abc
import enum
import re
from dataclasses import asdict, dataclass, field
from typing import Any


class LockState(str, enum.Enum):
    """What the system currently enforces for USB storage."""

    UNLOCKED = "unlocked"
    READ_ONLY = "read_only"
    STORAGE_LOCKED = "storage_locked"
    ALL_LOCKED = "all_locked"

    @property
    def strictness(self) -> int:
        """Higher means more protective. Used to decide when a password is needed."""
        return _STRICTNESS[self]


_STRICTNESS = {
    LockState.UNLOCKED: 0,
    LockState.READ_ONLY: 1,
    LockState.STORAGE_LOCKED: 2,
    LockState.ALL_LOCKED: 3,
}


class LockMode(str, enum.Enum):
    """What `lock` should block."""

    STORAGE = "storage"  # USB mass storage only (default, safe)
    ALL = "all"  # advanced: everything except keyboards, mice and hubs


# Warning codes. The GUI translates these; the CLI prints them as-is.
W_DOMAIN_JOINED = "domain_joined"
W_MDM_ENROLLED = "mdm_enrolled"
W_PREEXISTING_POLICY = "preexisting_policy"
W_REPLUG_REQUIRED = "replug_required"
W_DRIVES_IN_USE = "drives_in_use"
W_PARTIAL = "partial"
W_USBGUARD_IPC_ACL = "usbguard_ipc_acl"
W_STATE_UNREADABLE = "state_unreadable"
W_READ_ONLY_BEST_EFFORT = "read_only_best_effort"


@dataclass
class Mechanism:
    """One OS-level setting that contributes to the lock."""

    name: str  # stable id, e.g. "registry.deny_all"
    description: str  # English text for logs and CLI; GUI translates by name
    active: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Status:
    state: LockState
    mechanisms: list[Mechanism] = field(default_factory=list)
    partial: bool = False  # some but not all mechanisms of the state are active
    warnings: list[str] = field(default_factory=list)
    method: str = ""  # e.g. "registry", "usbguard", "modprobe"

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "mechanisms": [m.to_dict() for m in self.mechanisms],
            "partial": self.partial,
            "warnings": list(self.warnings),
            "method": self.method,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Status:
        return cls(
            state=LockState(data.get("state", LockState.UNLOCKED.value)),
            mechanisms=[Mechanism(**m) for m in data.get("mechanisms", [])],
            partial=bool(data.get("partial", False)),
            warnings=[str(w) for w in data.get("warnings", [])],
            method=str(data.get("method", "")),
        )


# Device categories shown in the GUI.
CATEGORIES = (
    "storage", "phone", "input", "hub", "audio", "camera",
    "printer", "network", "bluetooth", "serial", "other",
)

_HEX4 = r"[0-9a-f]{4}"
# Serial numbers are restricted to a safe character set: they end up inside
# USBGuard rules, so nothing that could break quoting is accepted.
SERIAL_RE = re.compile(r"^[A-Za-z0-9._-]{1,126}$")
DEVICE_SPEC_RE = re.compile(rf"^({_HEX4}):({_HEX4})(?::([A-Za-z0-9._-]{{1,126}}))?$")


@dataclass(frozen=True)
class UsbDevice:
    vendor_id: str  # 4 lowercase hex digits
    product_id: str
    name: str
    category: str  # one of CATEGORIES
    serial: str | None
    connected: bool = True
    is_storage: bool = False
    blocked: bool = False

    @property
    def spec(self) -> str:
        """`vid:pid[:serial]` as accepted by the helper `allow` verb."""
        base = f"{self.vendor_id}:{self.product_id}"
        if self.serial and SERIAL_RE.fullmatch(self.serial):
            return f"{base}:{self.serial}"
        return base

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AllowedDevice:
    vendor_id: str
    product_id: str
    serial: str | None = None
    label: str = ""

    @property
    def spec(self) -> str:
        base = f"{self.vendor_id}:{self.product_id}"
        return f"{base}:{self.serial}" if self.serial else base

    @classmethod
    def parse(cls, spec: str, label: str = "") -> AllowedDevice:
        m = DEVICE_SPEC_RE.fullmatch(spec)
        if not m:
            raise InvalidArgument(f"not a valid device id: {spec!r}")
        return cls(m.group(1), m.group(2), m.group(3), label)

    def matches(self, dev: UsbDevice) -> bool:
        if (dev.vendor_id, dev.product_id) != (self.vendor_id, self.product_id):
            return False
        return self.serial is None or self.serial == dev.serial

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Capabilities:
    read_only: bool
    allow_list: bool
    block_all: bool
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --- errors -----------------------------------------------------------------


class BackendError(Exception):
    """Base error. `code` is stable and translated by the GUI."""

    code = "internal"

    def __init__(self, message: str = "", **extra: Any) -> None:
        super().__init__(message or self.code)
        self.extra = extra


class PermissionDenied(BackendError):
    code = "permission_denied"


class DeviceBusy(BackendError):
    code = "busy"


class Unsupported(BackendError):
    code = "unsupported"


class UnsafeOperation(BackendError):
    """Refused because it could lock the user out (e.g. system disk is on USB)."""

    code = "unsafe"


class InvalidArgument(BackendError):
    code = "invalid_argument"


# --- interface --------------------------------------------------------------


class UsbBackend(abc.ABC):
    """Implemented once per OS. Mutating methods need administrator/root rights."""

    @abc.abstractmethod
    def status(self) -> Status:
        """Read the real system state (works without privileges where the OS allows)."""

    @abc.abstractmethod
    def lock_storage(self) -> Status:
        """Block USB mass storage. Keyboards, mice and other devices keep working."""

    def lock_all(self) -> Status:
        """Advanced: block every USB device except input devices and hubs."""
        raise Unsupported("block-all mode is not available on this system")

    @abc.abstractmethod
    def unlock_storage(self) -> Status:
        """Undo lock_storage/lock_all, restoring the values recorded before locking."""

    @abc.abstractmethod
    def set_read_only(self, enabled: bool) -> Status:
        """Allow reading USB storage but block writing."""

    @abc.abstractmethod
    def list_devices(self) -> list[UsbDevice]:
        """Connected USB devices (root hubs excluded)."""

    def allowed_devices(self) -> list[AllowedDevice]:
        return []

    def allow_device(self, device: AllowedDevice) -> Status:
        raise Unsupported("trusted drives are not available on this system")

    def remove_allowed(self, device: AllowedDevice) -> Status:
        raise Unsupported("trusted drives are not available on this system")

    @abc.abstractmethod
    def verify(self) -> bool:
        """Re-read the system and confirm it matches what PortGuard last applied."""

    @abc.abstractmethod
    def restore_original(self) -> Status:
        """Put every value PortGuard changed back to what it was before. Used by uninstall."""

    @abc.abstractmethod
    def capabilities(self) -> Capabilities:
        """Which optional features work on this machine."""
