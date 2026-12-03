"""Audit log: one JSON object per line, rotated at 1 MB.

The privileged helper writes the system-wide log (lock/unlock, password
failures). The GUI keeps a per-user log for events it observes itself, such as
a storage device being plugged in while locked. The Activity tab merges both.
"""

from __future__ import annotations

import csv
import getpass
import json
import os
import sys
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .paths import secure_path

MAX_BYTES = 1_000_000

# Event names (stable; the GUI translates them).
LOCK = "lock"
UNLOCK = "unlock"
READONLY_ON = "readonly_on"
READONLY_OFF = "readonly_off"
ALLOW = "allow"
DISALLOW = "disallow"
RESTORE = "restore"
AUTH_FAILED = "auth_failed"
AUTH_LOCKOUT = "auth_lockout"
PASSWORD_SET = "password_set"  # noqa: S105 (event name)
PASSWORD_RESET = "password_reset"  # noqa: S105 (event name)
BLOCKED_DEVICE = "blocked_device"
ERROR = "error"


def current_user() -> str:
    """The human behind the action. Under pkexec this is PKEXEC_UID, not root."""
    uid = os.environ.get("PKEXEC_UID")
    if uid and uid.isdigit() and sys.platform != "win32":
        import pwd

        try:
            return str(pwd.getpwuid(int(uid)).pw_name)
        except KeyError:
            return f"uid {uid}"
    try:
        return getpass.getuser()
    except Exception:
        return "unknown"


class AuditLog:
    def __init__(self, path: Path, *, secure: bool = False) -> None:
        self.path = path
        self.secure = secure

    def write(self, event: str, **details: Any) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            "event": event,
            "user": current_user(),
        }
        entry.update({k: v for k, v in details.items() if v is not None})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._rotate_if_needed()
        new_file = not self.path.exists()
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        if new_file and self.secure:
            secure_path(self.path, private=False, is_dir=False)
        return entry

    def _rotate_if_needed(self) -> None:
        try:
            if self.path.stat().st_size < MAX_BYTES:
                return
        except FileNotFoundError:
            return
        old = self.path.with_suffix(self.path.suffix + ".1")
        os.replace(self.path, old)

    def read(self, limit: int = 1000) -> list[dict[str, Any]]:
        """Newest last. Includes the rotated file. Bad lines are skipped."""
        entries: list[dict[str, Any]] = []
        for p in (self.path.with_suffix(self.path.suffix + ".1"), self.path):
            try:
                with open(p, encoding="utf-8") as fh:
                    for line in fh:
                        try:
                            obj = json.loads(line)
                        except ValueError:
                            continue
                        if isinstance(obj, dict) and "event" in obj:
                            entries.append(obj)
            except (FileNotFoundError, PermissionError):
                continue
        return entries[-limit:]


def export_csv(entries: Iterable[dict[str, Any]], dest: Path) -> None:
    rows = list(entries)
    extra = sorted({k for e in rows for k in e} - {"ts", "event", "user"})
    with open(dest, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["time", "event", "user", *extra])
        for e in rows:
            w.writerow([_cell(e.get(k)) for k in ("ts", "event", "user", *extra)])


def _cell(value: Any) -> str:
    if value is None:
        return ""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    # Prevent spreadsheet formula injection from device names in the log.
    if text[:1] in ("=", "+", "-", "@"):
        text = "'" + text
    return text
