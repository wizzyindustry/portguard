"""Optional update check: the only network access PortGuard ever makes.

It runs only when the user has allowed it in Settings (off by default): either
when they click "Check now", or (if they also turn on automatic checks) at most
about once a day. It sends one plain GET to the public GitHub Releases API, with
no identifiers and no telemetry.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .. import GITHUB_REPO, __version__

API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{GITHUB_REPO}/releases"
MAX_NOTES = 4000  # characters of release notes shown in the window

# Why a check failed. The GUI turns each kind into a plain-language message.
OFFLINE = "offline"  # no internet / DNS failure / timeout
NOT_FOUND = "not_found"  # no published release (or the repository is not public)
RATE_LIMITED = "rate_limited"  # GitHub's limit of 60 anonymous requests per hour
SERVER = "server"  # GitHub returned another error
BAD_RESPONSE = "bad_response"  # the answer could not be understood


class UpdateError(Exception):
    def __init__(self, kind: str, detail: str = "") -> None:
        super().__init__(detail or kind)
        self.kind = kind
        self.detail = detail


@dataclass
class UpdateInfo:
    current: str
    latest: str
    url: str  # release page to open in the browser (always on github.com)
    notes: str  # release notes (Markdown), shortened
    newer: bool


def parse_version(v: str) -> tuple[int, ...]:
    """'v1.2.10' -> (1, 2, 10). Missing parts count as 0."""
    nums = [int(x) for x in re.findall(r"\d+", v)[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def is_newer(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def _safe_page(url: Any) -> str:
    """Only ever open this project's own GitHub pages."""
    if isinstance(url, str) and url.startswith(f"https://github.com/{GITHUB_REPO}/"):
        return url
    return RELEASES_PAGE


Opener = Callable[..., Any]


def check_latest(timeout: float = 10, opener: Opener | None = None,
                 current: str = __version__) -> UpdateInfo:
    """Ask GitHub for the latest release. Raises UpdateError with a `kind`."""
    req = urllib.request.Request(API_URL, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "PortGuard-update-check",
    })
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(req, timeout=timeout) as resp:
            raw = resp.read(512 * 1024)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError(NOT_FOUND, "no published release") from exc
        if exc.code in (403, 429):
            raise UpdateError(RATE_LIMITED, f"HTTP {exc.code}") from exc
        raise UpdateError(SERVER, f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        raise UpdateError(OFFLINE, str(getattr(exc, "reason", exc))) from exc
    try:
        data = json.loads(raw.decode("utf-8"))
        tag = str(data["tag_name"])
    except (ValueError, KeyError, TypeError) as exc:
        raise UpdateError(BAD_RESPONSE, "unexpected answer from GitHub") from exc
    if not re.search(r"\d", tag):
        raise UpdateError(BAD_RESPONSE, f"unexpected version {tag!r}")
    notes = str(data.get("body") or "")[:MAX_NOTES]
    latest = tag.lstrip("vV")
    return UpdateInfo(current, latest, _safe_page(data.get("html_url")), notes,
                      is_newer(latest, current))
