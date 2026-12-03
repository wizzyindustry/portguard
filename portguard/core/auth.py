"""PortGuard app password: hashing, verification and brute-force lockout.

Only a hash is stored (Argon2id via argon2-cffi; PBKDF2-SHA256 if argon2 is
not installed). The file is readable by administrators/root only, and it is
read and written only by the privileged helper.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .backend import BackendError, InvalidArgument
from .paths import atomic_write

MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 60
MIN_LENGTH = 6
MAX_LENGTH = 1024
PBKDF2_ITERATIONS = 600_000


class AuthFailed(BackendError):
    code = "auth_failed"


class AuthLockedOut(BackendError):
    code = "locked_out"


class NotConfigured(BackendError):
    code = "not_configured"


def hash_password(password: str) -> str:
    try:
        from argon2 import PasswordHasher

        return PasswordHasher().hash(password)  # argon2id by default
    except ImportError:
        salt = os.urandom(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
        b64 = base64.b64encode
        return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${b64(salt).decode()}${b64(digest).decode()}"


def check_hash(password: str, stored: str) -> bool:
    if stored.startswith("pbkdf2_sha256$"):
        try:
            _, iters, salt_b64, hash_b64 = stored.split("$")
            salt = base64.b64decode(salt_b64)
            expected = base64.b64decode(hash_b64)
            digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(iters))
        except (ValueError, TypeError):
            return False
        return hmac.compare_digest(digest, expected)
    if stored.startswith("$argon2"):
        from argon2 import PasswordHasher
        from argon2.exceptions import InvalidHashError, VerificationError

        try:
            return PasswordHasher().verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False
    return False


def validate_new_password(password: Any) -> str:
    if not isinstance(password, str):
        raise InvalidArgument("password must be text")
    if len(password) < MIN_LENGTH:
        raise InvalidArgument(f"password must have at least {MIN_LENGTH} characters",
                              reason="too_short")
    if len(password) > MAX_LENGTH:
        raise InvalidArgument("password is too long", reason="too_long")
    return password


class PasswordStore:
    def __init__(
        self, path: Path, *, secure: bool = False, clock: Callable[[], float] = time.time
    ) -> None:
        self.path = path
        self.secure = secure
        self.clock = clock

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except ValueError:
            return {}

    def _save(self, data: dict[str, Any]) -> None:
        atomic_write(self.path, json.dumps(data), secure=self.secure, private=True)

    def is_configured(self) -> bool:
        return bool(self._load().get("hash"))

    def lockout_remaining(self) -> int:
        until = float(self._load().get("locked_until", 0))
        return max(0, int(until - self.clock() + 0.999))

    def verify(self, password: Any) -> None:
        """Raise AuthLockedOut / AuthFailed / NotConfigured; return None on success."""
        data = self._load()
        if not data.get("hash"):
            raise NotConfigured("no PortGuard password has been set")
        now = self.clock()
        until = float(data.get("locked_until", 0))
        if until > now:
            raise AuthLockedOut("too many wrong passwords", retry_after=int(until - now + 0.999))
        if isinstance(password, str) and len(password) <= MAX_LENGTH and check_hash(
            password, data["hash"]
        ):
            if data.get("failed") or data.get("locked_until"):
                data["failed"] = 0
                data["locked_until"] = 0
                self._save(data)
            return
        failed = int(data.get("failed", 0)) + 1
        if failed >= MAX_ATTEMPTS:
            data["failed"] = 0
            data["locked_until"] = now + LOCKOUT_SECONDS
            self._save(data)
            raise AuthLockedOut("too many wrong passwords", retry_after=LOCKOUT_SECONDS)
        data["failed"] = failed
        self._save(data)
        raise AuthFailed("wrong password", attempts_left=MAX_ATTEMPTS - failed)

    def set_password(self, new_password: Any, *, current: Any = None, force: bool = False) -> None:
        """Set or change the password. Changing requires `current` unless `force`
        (the admin recovery path, where OS elevation is the proof of identity)."""
        new_password = validate_new_password(new_password)
        if self.is_configured() and not force:
            self.verify(current)
        self._save({"hash": hash_password(new_password), "failed": 0, "locked_until": 0})
