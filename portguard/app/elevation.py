"""Run the privileged helper from the unprivileged GUI.

* Already elevated (or running the helper directly): a plain subprocess,
  request on stdin, response on stdout.
* Linux: `pkexec <helper> <verb> ...` -> the polkit password dialog appears;
  request on stdin, response on stdout (pkexec passes both through).
* Windows: ShellExecuteEx with the "runas" verb -> the UAC prompt appears.
  UAC cannot redirect stdin/stdout, so the GUI opens a one-time named pipe
  (random name + random HMAC key) and the helper connects back to it.

Errors come back as the same JSON shape the helper uses: {"ok": false, "error": ...}.
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from ..core.paths import IS_WINDOWS, is_elevated

ERROR_CANCELLED = 1223  # the user clicked "No" on the UAC prompt
HELPER_TIMEOUT = 15 * 60  # installing USBGuard can take a while


def _frozen_dir() -> Path | None:
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else None


def helper_command() -> list[str]:
    """The argv prefix that starts the helper on this installation."""
    appimage = os.environ.get("APPIMAGE")
    if appimage and not IS_WINDOWS:
        # Root cannot enter the AppImage's FUSE mount, so run the image file itself.
        return [appimage, "--appimage-extract-and-run", "--helper"]
    frozen = _frozen_dir()
    if frozen:
        if IS_WINDOWS:
            return [str(frozen / "portguard-helper.exe")]
        installed = Path("/usr/libexec/portguard/portguard-helper")
        if installed.exists():
            return [str(installed)]  # path matches the polkit policy annotation
        return [str(frozen / "portguard"), "--helper"]
    # Running from source (developers).
    return [sys.executable, "-m", "portguard.helper"]


def _error(code: str, message: str = "") -> dict[str, Any]:
    return {"ok": False, "error": code, "message": message}


def _parse(stdout: str) -> dict[str, Any] | None:
    for line in reversed(stdout.strip().splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict) and "ok" in data:
            return data
    return None


class HelperClient:
    def call(self, verb: str, arg: str | None = None, flags: tuple[str, ...] = (),
             request: dict[str, str] | None = None) -> dict[str, Any]:
        args = [verb] + ([arg] if arg else []) + list(flags)
        payload = json.dumps(request or {})
        if is_elevated():
            return self._direct(helper_command() + args, payload)
        if IS_WINDOWS:
            return self._windows_uac(args, payload)
        return self._pkexec(args, payload)

    # -- transports --------------------------------------------------------------------

    def _direct(self, argv: list[str], payload: str) -> dict[str, Any]:
        try:
            proc = subprocess.run(argv, input=payload, capture_output=True, text=True,
                                  timeout=HELPER_TIMEOUT, check=False,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as exc:
            return _error("helper_failed", str(exc))
        return _parse(proc.stdout) or _error("helper_failed", proc.stderr.strip()[-500:])

    def _pkexec(self, args: list[str], payload: str) -> dict[str, Any]:
        cmd = helper_command()
        if not getattr(sys, "frozen", False) and not os.environ.get("APPIMAGE"):
            # Source checkout: pkexec clears the environment, so pass the import path.
            root = str(Path(__file__).resolve().parents[2])
            cmd = ["env", f"PYTHONPATH={root}"] + cmd
        try:
            proc = subprocess.run(["pkexec", *cmd, *args], input=payload, capture_output=True,
                                  text=True, timeout=HELPER_TIMEOUT, check=False)
        except FileNotFoundError:
            return _error("no_pkexec", "pkexec is not installed")
        except subprocess.TimeoutExpired:
            return _error("helper_failed", "timed out")
        parsed = _parse(proc.stdout)
        if parsed:
            return parsed
        if proc.returncode in (126, 127):  # dialog dismissed / not authorized
            return _error("permission_denied", proc.stderr.strip())
        return _error("helper_failed", proc.stderr.strip()[-500:])

    def _windows_uac(self, args: list[str], payload: str) -> dict[str, Any]:
        import ctypes
        from ctypes import wintypes
        from multiprocessing.connection import Client, Listener

        name = f"portguard-{secrets.token_hex(16)}"
        key = secrets.token_bytes(32)
        address = rf"\\.\pipe\{name}"
        listener = Listener(address, family="AF_PIPE", authkey=key)

        result: dict[str, Any] = {}
        abort = threading.Event()

        def serve() -> None:
            try:
                conn = listener.accept()
            except Exception as exc:  # handshake failure etc.
                result["error"] = _error("ipc", str(exc))
                return
            if abort.is_set():
                conn.close()
                return
            try:
                conn.send_bytes(payload.encode("utf-8"))
                data = conn.recv_bytes(64 * 1024)
                result["response"] = json.loads(data.decode("utf-8"))
            except (EOFError, OSError, ValueError) as exc:
                result["error"] = _error("ipc", str(exc))
            finally:
                conn.close()

        server = threading.Thread(target=serve, daemon=True)
        server.start()

        cmd = helper_command()
        params = subprocess.list2cmdline(cmd[1:] + args + ["--pipe", name, "--key", key.hex()])

        class SHELLEXECUTEINFOW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong),
                ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
                ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                ("dwHotKey", wintypes.DWORD), ("hIconOrMonitor", wintypes.HANDLE),
                ("hProcess", wintypes.HANDLE),
            ]

        SEE_MASK_NOCLOSEPROCESS = 0x00000040
        SEE_MASK_NO_CONSOLE = 0x00008000
        SW_HIDE = 0
        info = SHELLEXECUTEINFOW()
        info.cbSize = ctypes.sizeof(info)
        info.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NO_CONSOLE
        info.lpVerb = "runas"
        info.lpFile = cmd[0]
        info.lpParameters = params
        if not getattr(sys, "frozen", False):
            info.lpDirectory = str(Path(__file__).resolve().parents[2])  # source checkout
        info.nShow = SW_HIDE
        shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        if not shell32.ShellExecuteExW(ctypes.byref(info)):
            err = ctypes.GetLastError()  # type: ignore[attr-defined]
            self._unblock(abort, address, key, Client, server, listener)
            if err == ERROR_CANCELLED:
                return _error("permission_denied", "the administrator prompt was declined")
            return _error("helper_failed", f"could not start helper (error {err})")
        try:
            kernel32.WaitForSingleObject(info.hProcess, HELPER_TIMEOUT * 1000)
            code = wintypes.DWORD()
            kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        finally:
            kernel32.CloseHandle(info.hProcess)
        server.join(timeout=5)
        if "response" not in result and "error" not in result:
            self._unblock(abort, address, key, Client, server, listener)
        listener.close()
        if "response" in result:
            return dict(result["response"])
        return result.get("error") or _error("helper_failed", f"helper exit code {code.value}")

    @staticmethod
    def _unblock(abort: threading.Event, address: str, key: bytes, client: Any,
                 server: threading.Thread, listener: Any) -> None:
        """Wake the accept() thread when the helper never connected."""
        abort.set()
        try:
            client(address, family="AF_PIPE", authkey=key).close()
        except Exception:
            pass
        server.join(timeout=5)
        try:
            listener.close()
        except Exception:
            pass
