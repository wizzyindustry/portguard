"""Where PortGuard keeps its files, and how they are protected.

Layout of the data directory (Windows: %ProgramData%\\PortGuard,
Linux: /var/lib/portguard):

    state.json    current mode, original OS values, trusted drives.
                  Writable by admin/root only, readable by everyone so the
                  unprivileged GUI can show status.
    auth.json     password hash + failed-attempt counter. Admin/root only.
    audit.log     JSON-lines activity log. Writable by admin/root only.
    backup/       copies of OS files PortGuard replaced (Linux). Admin/root only.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"

# Well-known SIDs, so icacls works on every Windows display language.
_SID_SYSTEM = "*S-1-5-18"
_SID_ADMINS = "*S-1-5-32-544"
_SID_USERS = "*S-1-5-32-545"


def data_dir() -> Path:
    if IS_WINDOWS:
        base = os.environ.get("ProgramData") or r"C:\ProgramData"
        return Path(base) / "PortGuard"
    return Path("/var/lib/portguard")


def is_elevated() -> bool:
    """True when running as Administrator (Windows) or root (Linux)."""
    if sys.platform == "win32":
        try:
            import ctypes

            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    return os.geteuid() == 0


def _icacls(path: Path, *args: str) -> None:
    import subprocess

    subprocess.run(
        ["icacls", str(path), *args],
        capture_output=True,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def secure_path(path: Path, *, private: bool, is_dir: bool) -> None:
    """Make `path` admin-writable only; `private` also hides it from normal users.

    Ownership is reset to Administrators/root first, so a folder that a normal
    user created in advance cannot be used to tamper with PortGuard's files.
    """
    if sys.platform == "win32":
        inherit = "(OI)(CI)" if is_dir else ""
        grants = [f"{_SID_SYSTEM}:{inherit}F", f"{_SID_ADMINS}:{inherit}F"]
        if not private:
            grants.append(f"{_SID_USERS}:{inherit}RX")
        _icacls(path, "/setowner", _SID_ADMINS)
        _icacls(path, "/inheritance:r", "/grant:r", *grants)
        return
    if os.geteuid() == 0:
        os.chown(path, 0, 0)
    if is_dir:
        os.chmod(path, 0o700 if private else 0o755)
    else:
        os.chmod(path, 0o600 if private else 0o644)


def ensure_dir(path: Path, *, secure: bool, private: bool = False) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if secure:
        secure_path(path, private=private, is_dir=True)


def atomic_write(path: Path, data: str | bytes, *, secure: bool, private: bool) -> None:
    """Write via a temp file + rename so a crash never leaves a half-written file.

    Permissions are applied to the (still empty) temp file *before* any data is
    written, so a private file such as auth.json is never readable by others,
    not even briefly. A rename keeps the file's permissions on NTFS and POSIX.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = data.encode("utf-8") if isinstance(data, str) else data
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))  # mode 0600
    try:
        if secure:
            secure_path(Path(tmp), private=private, is_dir=False)
        elif not IS_WINDOWS:
            os.chmod(tmp, 0o600 if private else 0o644)
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
