"""Per-user preferences (QSettings). Nothing security-relevant is stored here:
the lock itself lives in the OS, and the password hash is admin-only."""

from __future__ import annotations

from PySide6.QtCore import QSettings

from .. import APP_NAME, ORG_NAME

MODES = ("storage", "read_only", "all")
LANGUAGES = ("system", "en", "sw")


class Prefs:
    def __init__(self) -> None:
        self.s = QSettings(ORG_NAME, APP_NAME)

    def _bool(self, key: str, default: bool) -> bool:
        v = self.s.value(key, default)
        return v in (True, "true", "1", 1)

    @property
    def mode(self) -> str:
        v = str(self.s.value("mode", "storage"))
        return v if v in MODES else "storage"

    @mode.setter
    def mode(self, v: str) -> None:
        self.s.setValue("mode", v if v in MODES else "storage")

    @property
    def notify(self) -> bool:
        return self._bool("notify", True)

    @notify.setter
    def notify(self, v: bool) -> None:
        self.s.setValue("notify", bool(v))

    @property
    def language(self) -> str:
        v = str(self.s.value("language", "system"))
        return v if v in LANGUAGES else "system"

    @language.setter
    def language(self, v: str) -> None:
        self.s.setValue("language", v)

    @property
    def update_check(self) -> bool:
        return self._bool("update_check", False)  # off by default: no network unless asked

    @update_check.setter
    def update_check(self, v: bool) -> None:
        self.s.setValue("update_check", bool(v))

    @property
    def explainer_seen(self) -> bool:
        return self._bool("explainer_seen", False)

    @explainer_seen.setter
    def explainer_seen(self, v: bool) -> None:
        self.s.setValue("explainer_seen", bool(v))

    @property
    def tray_hint_shown(self) -> bool:
        return self._bool("tray_hint_shown", False)

    @tray_hint_shown.setter
    def tray_hint_shown(self, v: bool) -> None:
        self.s.setValue("tray_hint_shown", bool(v))
