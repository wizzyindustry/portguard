"""Persistent record of the mode PortGuard applied and the OS values it replaced.

Original values are recorded the *first* time PortGuard changes a setting and
never overwritten afterwards, so unlocking or uninstalling always returns the
system to how it was before PortGuard touched it.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .backend import AllowedDevice, LockState
from .paths import atomic_write

STATE_VERSION = 1


@dataclass
class Original:
    """A setting as it was before PortGuard changed it."""

    exists: bool
    value: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {"exists": self.exists, "value": self.value}


@dataclass
class SavedState:
    mode: LockState = LockState.UNLOCKED
    method: str = ""
    originals: dict[str, Original] = field(default_factory=dict)
    allowlist: list[AllowedDevice] = field(default_factory=list)
    password_set: bool = False
    updated: str = ""
    corrupt: bool = False  # the file existed but could not be parsed

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": STATE_VERSION,
            "mode": self.mode.value,
            "method": self.method,
            "originals": {k: v.to_dict() for k, v in self.originals.items()},
            "allowlist": [d.to_dict() for d in self.allowlist],
            "password_set": self.password_set,
            "updated": self.updated,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SavedState:
        return cls(
            mode=LockState(data.get("mode", "unlocked")),
            method=str(data.get("method", "")),
            originals={
                str(k): Original(bool(v.get("exists")), v.get("value"))
                for k, v in dict(data.get("originals", {})).items()
            },
            allowlist=[
                AllowedDevice(
                    str(d["vendor_id"]), str(d["product_id"]),
                    d.get("serial") or None, str(d.get("label", "")),
                )
                for d in data.get("allowlist", [])
            ],
            password_set=bool(data.get("password_set", False)),
            updated=str(data.get("updated", "")),
        )

    # -- originals ----------------------------------------------------------

    def remember(self, key: str, exists: bool, value: Any = None) -> None:
        """Record the pre-PortGuard value of `key` unless already recorded."""
        if key not in self.originals:
            self.originals[key] = Original(exists, value)

    def forget(self, key: str) -> None:
        self.originals.pop(key, None)


class StateStore:
    def __init__(self, path: Path, *, secure: bool = False) -> None:
        self.path = path
        self.secure = secure

    def load(self) -> SavedState:
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return SavedState()
        except PermissionError:
            st = SavedState()
            st.corrupt = True
            return st
        try:
            return SavedState.from_dict(json.loads(text))
        except (ValueError, KeyError, TypeError, AttributeError):
            # Keep the damaged file for inspection; never silently discard originals.
            try:
                shutil.copy2(self.path, self.path.with_suffix(".corrupt"))
            except OSError:
                pass
            st = SavedState()
            st.corrupt = True
            return st

    def save(self, state: SavedState) -> None:
        state.updated = datetime.now(UTC).isoformat(timespec="seconds")
        if self.path.exists():
            try:
                shutil.copy2(self.path, self.path.with_suffix(".json.bak"))
            except OSError:
                pass
        atomic_write(
            self.path,
            json.dumps(state.to_dict(), indent=2, sort_keys=True),
            secure=self.secure,
            private=False,
        )
