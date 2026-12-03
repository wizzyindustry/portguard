"""portguard-helper: the small, auditable program that changes system settings.

Usage (arguments are fixed; anything else is rejected):

    portguard-helper lock [storage|all]
    portguard-helper unlock
    portguard-helper readonly-on
    portguard-helper readonly-off
    portguard-helper allow    <vid:pid[:serial]>
    portguard-helper disallow <vid:pid[:serial]>
    portguard-helper status   [--accept]
    portguard-helper restore  [--force] [--purge]
    portguard-helper set-password
    portguard-helper reset-password        (admin recovery: no old password needed)
    portguard-helper install-usbguard      (Linux only)

Secrets never go on the command line. The caller sends one JSON object
({"password": "...", "new_password": "..."}) on stdin, or, on Windows when
started through UAC, over a one-time named pipe given with
`--pipe portguard-<32 hex> --key <64 hex>`. The helper answers with one JSON
object on stdout (or the pipe).

Rules:
  * No shell, no arbitrary commands: each verb maps to one backend method.
  * Every argument is matched against a strict regular expression.
  * Actions that weaken protection need the PortGuard password.
  * Every action and every failed password is written to the audit log.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ..core import log as audit
from ..core import policy
from ..core.auth import AuthFailed, AuthLockedOut, NotConfigured, PasswordStore
from ..core.backend import (
    DEVICE_SPEC_RE,
    AllowedDevice,
    BackendError,
    InvalidArgument,
    LockState,
    PermissionDenied,
    Status,
    Unsupported,
    UsbBackend,
)
from ..core.paths import data_dir, ensure_dir, is_elevated

VERBS = (
    "lock", "unlock", "readonly-on", "readonly-off", "allow", "disallow",
    "status", "restore", "set-password", "reset-password", "install-usbguard",
)
LOCK_MODE_RE = re.compile(r"^(storage|all)$")
PIPE_RE = re.compile(r"^portguard-[0-9a-f]{32}$")
KEY_RE = re.compile(r"^[0-9a-f]{64}$")

# verb -> (argument regex or None, argument required?, allowed flags)
_SPEC: dict[str, tuple[re.Pattern[str] | None, bool, frozenset[str]]] = {
    "lock": (LOCK_MODE_RE, False, frozenset()),
    "unlock": (None, False, frozenset()),
    "readonly-on": (None, False, frozenset()),
    "readonly-off": (None, False, frozenset()),
    "allow": (DEVICE_SPEC_RE, True, frozenset()),
    "disallow": (DEVICE_SPEC_RE, True, frozenset()),
    "status": (None, False, frozenset({"--accept"})),
    "restore": (None, False, frozenset({"--force", "--purge"})),
    "set-password": (None, False, frozenset()),
    "reset-password": (None, False, frozenset()),
    "install-usbguard": (None, False, frozenset()),
}
REQUEST_FIELDS = {"password", "new_password", "label"}
MAX_REQUEST = 64 * 1024


class UsageError(Exception):
    pass


@dataclass(frozen=True)
class Command:
    verb: str
    arg: str | None = None
    flags: frozenset[str] = field(default_factory=frozenset)
    pipe: str | None = None
    key: str | None = None


def parse_args(argv: list[str]) -> Command:
    if not argv:
        raise UsageError("missing verb")
    verb, rest = argv[0], list(argv[1:])
    if verb not in _SPEC:
        raise UsageError(f"unknown verb: {verb!r}")
    arg_re, required, allowed_flags = _SPEC[verb]
    pipe = key = None
    flags: set[str] = set()
    arg: str | None = None
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok in ("--pipe", "--key"):
            if i + 1 >= len(rest):
                raise UsageError(f"{tok} needs a value")
            val = rest[i + 1]
            if tok == "--pipe":
                if pipe is not None or not PIPE_RE.fullmatch(val):
                    raise UsageError("invalid --pipe")
                pipe = val
            else:
                if key is not None or not KEY_RE.fullmatch(val):
                    raise UsageError("invalid --key")
                key = val
            i += 2
            continue
        if tok.startswith("-"):
            if tok not in allowed_flags or tok in flags:
                raise UsageError(f"unexpected option: {tok!r}")
            flags.add(tok)
        else:
            if arg is not None or arg_re is None or not arg_re.fullmatch(tok):
                raise UsageError(f"invalid argument: {tok!r}")
            arg = tok
        i += 1
    if required and arg is None:
        raise UsageError(f"{verb} needs an argument")
    if (pipe is None) != (key is None):
        raise UsageError("--pipe and --key go together")
    return Command(verb, arg, frozenset(flags), pipe, key)


def validate_request(raw: Any) -> dict[str, str]:
    if raw in (None, ""):
        return {}
    if not isinstance(raw, dict):
        raise InvalidArgument("request must be a JSON object")
    out: dict[str, str] = {}
    for k, v in raw.items():
        if k not in REQUEST_FIELDS:
            raise InvalidArgument(f"unexpected field {k!r}")
        if not isinstance(v, str) or len(v) > 1024:
            raise InvalidArgument(f"invalid field {k!r}")
        out[k] = v
    return out


class Helper:
    """Verb dispatch. Constructed with real objects in main(), fakes in tests."""

    def __init__(self, backend: UsbBackend, passwords: PasswordStore,
                 log: audit.AuditLog, base: Path) -> None:
        self.backend = backend
        self.passwords = passwords
        self.log = log
        self.base = base

    # -- password policy --------------------------------------------------------

    def needs_password(self, cmd: Command, current: LockState,
                       saved_mode: LockState | None = None) -> bool:
        return policy.needs_password(cmd.verb, cmd.arg, cmd.flags, current, saved_mode)

    def check_password(self, password: str | None) -> None:
        try:
            self.passwords.verify(password)
        except NotConfigured:
            return  # nothing to check before the first-run password exists
        except AuthLockedOut:
            self.log.write(audit.AUTH_LOCKOUT)
            raise
        except AuthFailed:
            self.log.write(audit.AUTH_FAILED)
            raise

    # -- dispatch ---------------------------------------------------------------

    def handle(self, cmd: Command, request: dict[str, str]) -> dict[str, Any]:
        try:
            result = self._dispatch(cmd, request)
            return self._ok(result)
        except BackendError as exc:
            if not isinstance(exc, AuthFailed | AuthLockedOut):
                self.log.write(audit.ERROR, verb=cmd.verb, code=exc.code, message=str(exc))
            resp: dict[str, Any] = {"ok": False, "error": exc.code, "message": str(exc)}
            resp.update(exc.extra)
            return resp
        except Exception as exc:  # never crash without telling the GUI why
            self.log.write(audit.ERROR, verb=cmd.verb, code="internal", message=repr(exc))
            return {"ok": False, "error": "internal", "message": repr(exc)}

    def _ok(self, status: Status | None) -> dict[str, Any]:
        st = status or self.backend.status()
        return {
            "ok": True,
            "status": st.to_dict(),
            "verified": self.backend.verify(),
            "capabilities": self.backend.capabilities().to_dict(),
        }

    def _dispatch(self, cmd: Command, req: dict[str, str]) -> Status | None:
        b = self.backend
        verb = cmd.verb
        if verb == "set-password":
            # set_password itself checks the current password (with lockout counting).
            try:
                self.passwords.set_password(req.get("new_password"), current=req.get("password"))
            except AuthFailed:
                self.log.write(audit.AUTH_FAILED)
                raise
            self._mark_password_set()
            self.log.write(audit.PASSWORD_SET)
            return None
        if verb == "reset-password":
            self.passwords.set_password(req.get("new_password"), force=True)
            self._mark_password_set()
            self.log.write(audit.PASSWORD_RESET)
            return None

        current = b.status()
        store = getattr(b, "store", None)
        saved_mode = store.load().mode if store is not None else None
        if self.needs_password(cmd, current.state, saved_mode):
            self.check_password(req.get("password"))

        if verb == "status":
            if "--accept" in cmd.flags:
                self._accept(current)
                self.log.write("accept", state=current.state.value)
            return current
        if verb == "lock":
            st = b.lock_all() if cmd.arg == "all" else b.lock_storage()
            self.log.write(audit.LOCK, mode=cmd.arg or "storage", verified=b.verify())
            return st
        if verb == "unlock":
            st = b.unlock_storage()
            self.log.write(audit.UNLOCK, verified=b.verify())
            return st
        if verb in ("readonly-on", "readonly-off"):
            on = verb == "readonly-on"
            st = b.set_read_only(on)
            self.log.write(audit.READONLY_ON if on else audit.READONLY_OFF, verified=b.verify())
            return st
        if verb in ("allow", "disallow"):
            if cmd.arg is None:
                raise InvalidArgument("missing device id")
            dev = AllowedDevice.parse(cmd.arg, label=req.get("label", "")[:100])
            st = b.allow_device(dev) if verb == "allow" else b.remove_allowed(dev)
            self.log.write(audit.ALLOW if verb == "allow" else audit.DISALLOW, device=dev.spec)
            return st
        if verb == "restore":
            st = b.restore_original()
            self.log.write(audit.RESTORE, purge="--purge" in cmd.flags)
            if "--purge" in cmd.flags:
                self._purge()
            return st
        if verb == "install-usbguard":
            from ..core.linux import LinuxBackend, install_usbguard

            if not isinstance(b, LinuxBackend):
                raise Unsupported("USBGuard is Linux-only", reason="linux_only")
            install_usbguard(b)
            self.log.write("install_usbguard")
            return None
        raise UsageError(verb)  # unreachable: parse_args only accepts known verbs

    def _mark_password_set(self) -> None:
        store = getattr(self.backend, "store", None)
        if store is not None:
            st = store.load()
            st.password_set = True
            store.save(st)

    def _accept(self, current: Status) -> None:
        store = getattr(self.backend, "store", None)
        if store is not None:
            st = store.load()
            st.mode = current.state
            st.method = current.method
            store.save(st)

    def _purge(self) -> None:
        """Uninstall: remove everything PortGuard stored (after restoring originals)."""
        shutil.rmtree(self.base, ignore_errors=True)


# -- transport -------------------------------------------------------------------


class Channel(Protocol):
    def read(self) -> Any: ...
    def send(self, response: dict[str, Any]) -> None: ...


class StdioChannel:
    def read(self) -> Any:
        if sys.stdin is None or sys.stdin.isatty():
            return {}
        data = sys.stdin.read(MAX_REQUEST + 1)
        if len(data) > MAX_REQUEST:
            raise InvalidArgument("request too large")
        data = data.strip()
        return json.loads(data) if data else {}

    def send(self, response: dict[str, Any]) -> None:
        sys.stdout.write(json.dumps(response) + "\n")
        sys.stdout.flush()


class PipeChannel:
    """Windows: one request/response over a named pipe the GUI created.

    Only recv_bytes/send_bytes are used: never recv(), which would unpickle."""

    def __init__(self, name: str, key: str) -> None:
        from multiprocessing.connection import Client

        self.conn = Client(rf"\\.\pipe\{name}", family="AF_PIPE", authkey=bytes.fromhex(key))

    def read(self) -> Any:
        return json.loads(self.conn.recv_bytes(MAX_REQUEST).decode("utf-8") or "{}")

    def send(self, response: dict[str, Any]) -> None:
        self.conn.send_bytes(json.dumps(response).encode("utf-8"))
        self.conn.close()


def build_default_helper() -> Helper:
    from ..core.factory import create_backend

    base = data_dir()
    ensure_dir(base, secure=True)
    backend = create_backend(privileged=True, base=base)
    return Helper(
        backend,
        PasswordStore(base / "auth.json", secure=True),
        audit.AuditLog(base / "audit.log", secure=True),
        base,
    )


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        cmd = parse_args(args)
    except UsageError as exc:
        sys.stdout.write(json.dumps({"ok": False, "error": "usage", "message": str(exc)}) + "\n")
        return 2
    channel: Channel
    try:
        channel = PipeChannel(cmd.pipe, cmd.key) if cmd.pipe and cmd.key else StdioChannel()
    except OSError as exc:
        sys.stdout.write(json.dumps({"ok": False, "error": "ipc", "message": str(exc)}) + "\n")
        return 3
    try:
        request = validate_request(channel.read())
    except (ValueError, InvalidArgument) as exc:
        channel.send({"ok": False, "error": "invalid_argument", "message": str(exc)})
        return 2
    if not is_elevated():
        err = PermissionDenied("the helper must run as Administrator/root")
        channel.send({"ok": False, "error": err.code, "message": str(err)})
        return 4
    response = build_default_helper().handle(cmd, request)
    channel.send(response)
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
