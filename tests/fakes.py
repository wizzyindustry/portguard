"""Test doubles for the OS layers."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from portguard.core.runner import CommandResult


class FakeRunner:
    def __init__(self, responder: Callable[[list[str]], CommandResult] | None = None):
        self.calls: list[list[str]] = []
        self.responder = responder

    def run(self, args, *, timeout: float = 120) -> CommandResult:
        assert isinstance(args, list | tuple) and all(isinstance(a, str) for a in args)
        self.calls.append(list(args))
        if self.responder:
            return self.responder(list(args))
        return CommandResult(0, "", "")


class FakeRegistry:
    """HKLM as {key: {name: value}}. Keys are case-sensitive here for simplicity."""

    def __init__(self, data: dict[str, dict[str, Any]] | None = None):
        self.data: dict[str, dict[str, Any]] = {k: dict(v) for k, v in (data or {}).items()}

    def get_value(self, key, name):
        return self.data.get(key, {}).get(name)

    def set_dword(self, key, name, value):
        parts = key.split("\\")
        for i in range(1, len(parts) + 1):  # CreateKeyEx creates parents too
            self.data.setdefault("\\".join(parts[:i]), {})
        self.data[key][name] = int(value)

    def delete_value(self, key, name):
        self.data.get(key, {}).pop(name, None)

    def key_exists(self, key):
        return key in self.data

    def subkeys(self, key):
        prefix = key + "\\"
        return sorted({k[len(prefix):].split("\\")[0] for k in self.data if k.startswith(prefix)})

    def delete_key_if_empty(self, key):
        if key in self.data and not self.data[key] and not self.subkeys(key):
            del self.data[key]

    def snapshot(self):
        return {k: dict(v) for k, v in self.data.items()}


class FakeSysInfo:
    def __init__(self, entities=None, on_usb=False, domain=False):
        self.entities = entities or []
        self.on_usb = on_usb
        self.domain = domain

    def usb_entities(self):
        return self.entities

    def system_disk_on_usb(self):
        return self.on_usb

    def domain_joined(self):
        return self.domain
