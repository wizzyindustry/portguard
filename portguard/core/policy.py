"""When is the PortGuard password required?

Shared by the helper (which enforces it) and the GUI (which uses it to ask for
the password before showing the administrator prompt, so the user is not asked
for elevation twice). Rule: anything that weakens protection needs the password;
making protection stronger does not.
"""

from __future__ import annotations

from collections.abc import Iterable

from .backend import LockState


def target_state(verb: str, arg: str | None) -> LockState | None:
    if verb == "lock":
        return LockState.ALL_LOCKED if arg == "all" else LockState.STORAGE_LOCKED
    if verb == "readonly-on":
        return LockState.READ_ONLY
    return None


def needs_password(verb: str, arg: str | None, flags: Iterable[str], current: LockState,
                   saved_mode: LockState | None = None) -> bool:
    flags = set(flags)
    target = target_state(verb, arg)
    if target is not None:
        return target.strictness < current.strictness
    if verb in ("install-usbguard", "reset-password"):
        return False
    if verb == "status":
        # Accepting a weaker state than the one PortGuard applied weakens protection.
        return ("--accept" in flags and saved_mode is not None
                and current.strictness < saved_mode.strictness)
    if verb == "restore":
        return "--force" not in flags
    return True  # unlock, readonly-off, allow, disallow, set-password (if one exists)
