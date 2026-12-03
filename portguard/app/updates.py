"""Optional 'Check for updates'. The only network access PortGuard ever makes,
and only when the user clicks the button (the setting is off by default).
Sends a plain GET to the public GitHub Releases API; no identifiers, no telemetry."""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass

from .. import GITHUB_REPO, __version__


@dataclass
class UpdateInfo:
    latest: str
    url: str
    newer: bool


def _parse(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def check_latest(timeout: float = 10) -> UpdateInfo:
    url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "PortGuard-update-check",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https URL)
        data = json.loads(resp.read().decode("utf-8"))
    tag = str(data.get("tag_name", ""))
    page = str(data.get("html_url", f"https://github.com/{GITHUB_REPO}/releases"))
    if not page.startswith("https://github.com/"):
        page = f"https://github.com/{GITHUB_REPO}/releases"
    return UpdateInfo(tag, page, _parse(tag) > _parse(__version__))
