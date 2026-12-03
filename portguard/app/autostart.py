"""'Start with system' for the current user. No administrator rights needed.

Windows: HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run\\PortGuard
Linux:   ~/.config/autostart/portguard.desktop (XDG autostart)
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .. import APP_NAME, APP_SLUG

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def launch_command() -> list[str]:
    appimage = os.environ.get("APPIMAGE")
    if appimage:
        return [appimage, "--tray"]
    if getattr(sys, "frozen", False):
        return [sys.executable, "--tray"]
    exe = sys.executable
    if sys.platform == "win32" and exe.lower().endswith("python.exe"):
        exe = exe[:-10] + "pythonw.exe"
    return [exe, "-m", "portguard", "--tray"]


def _desktop_file() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "autostart" / f"{APP_SLUG}.desktop"


def is_enabled() -> bool:
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                winreg.QueryValueEx(k, APP_NAME)
                return True
        except FileNotFoundError:
            return False
    return _desktop_file().exists()


def set_enabled(enabled: bool) -> None:
    if sys.platform == "win32":
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            if enabled:
                winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ,
                                  subprocess.list2cmdline(launch_command()))
            else:
                try:
                    winreg.DeleteValue(k, APP_NAME)
                except FileNotFoundError:
                    pass
        return
    path = _desktop_file()
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        exec_line = " ".join(f'"{a}"' if " " in a else a for a in launch_command())
        path.write_text(
            "[Desktop Entry]\nType=Application\n"
            f"Name={APP_NAME}\nExec={exec_line}\nIcon={APP_SLUG}\n"
            "X-GNOME-Autostart-enabled=true\nNoDisplay=false\n",
            encoding="utf-8",
        )
    else:
        path.unlink(missing_ok=True)
