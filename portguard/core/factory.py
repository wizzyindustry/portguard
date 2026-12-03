"""Pick the backend for the running OS."""

from __future__ import annotations

import sys
from pathlib import Path

from .backend import UsbBackend
from .paths import data_dir
from .state import StateStore


def create_backend(*, privileged: bool, base: Path | None = None) -> UsbBackend:
    ddir = base or data_dir()
    store = StateStore(ddir / "state.json", secure=privileged)
    if sys.platform == "win32":
        from .windows import WindowsBackend

        return WindowsBackend(store)
    if sys.platform.startswith("linux"):
        from .linux import LinuxBackend

        return LinuxBackend(store, ddir, secure=privileged)
    raise RuntimeError(f"unsupported platform: {sys.platform}")
