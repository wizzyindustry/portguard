"""Update check: GitHub answers, failures, the update window and automatic checks."""

import io
import json
import os
import socket
import time
import urllib.error

import pytest

from portguard import GITHUB_REPO
from portguard.app import updates


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def opener_returning(payload):
    def opener(req, timeout):
        assert req.full_url == updates.API_URL  # only ever the public releases API
        assert timeout <= 10
        return FakeResp(json.dumps(payload).encode())
    return opener


def opener_raising(exc):
    def opener(req, timeout):
        raise exc
    return opener


def http_error(code):
    return urllib.error.HTTPError(updates.API_URL, code, "x", {}, None)


RELEASE = {"tag_name": "v0.2.0", "body": "## Added\n- things",
           "html_url": f"https://github.com/{GITHUB_REPO}/releases/tag/v0.2.0"}


def test_newer_version_found():
    info = updates.check_latest(opener=opener_returning(RELEASE), current="0.1.0")
    assert info.newer and info.latest == "0.2.0" and info.current == "0.1.0"
    assert info.url.endswith("/releases/tag/v0.2.0")
    assert "things" in info.notes


def test_same_version_is_up_to_date():
    info = updates.check_latest(opener=opener_returning(RELEASE), current="0.2.0")
    assert not info.newer


@pytest.mark.parametrize("latest,current,newer", [
    ("0.1.10", "0.1.9", True), ("1.0", "0.9.9", True), ("0.1.0", "0.1.0", False),
    ("0.1.0", "0.2.0", False),
])
def test_version_compare(latest, current, newer):
    assert updates.is_newer(latest, current) is newer


def test_foreign_download_link_is_never_opened():
    evil = dict(RELEASE, html_url="https://evil.example/portguard.exe")
    info = updates.check_latest(opener=opener_returning(evil), current="0.1.0")
    assert info.url == updates.RELEASES_PAGE


@pytest.mark.parametrize("exc,kind", [
    (urllib.error.URLError(socket.gaierror("Name or service not known")), updates.OFFLINE),
    (TimeoutError("timed out"), updates.OFFLINE),
    (ConnectionResetError(), updates.OFFLINE),
    (http_error(404), updates.NOT_FOUND),  # private repository or no release yet
    (http_error(403), updates.RATE_LIMITED),
    (http_error(500), updates.SERVER),
])
def test_failures_are_classified(exc, kind):
    with pytest.raises(updates.UpdateError) as e:
        updates.check_latest(opener=opener_raising(exc))
    assert e.value.kind == kind


@pytest.mark.parametrize("payload", [{"name": "no tag"}, {"tag_name": "latest"}, ["x"]])
def test_bad_answers(payload):
    with pytest.raises(updates.UpdateError) as e:
        updates.check_latest(opener=opener_returning(payload))
    assert e.value.kind == updates.BAD_RESPONSE


# --- GUI ------------------------------------------------------------------------------

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from .test_gui_smoke import app, ctrl, wait_until  # noqa: E402,F401  (fixtures)


def make_dialog(app, checker, **kw):  # noqa: F811
    from portguard.app.update_dialog import UpdateDialog

    opened = []
    d = UpdateDialog(checker=checker, open_url=opened.append, **kw)
    assert wait_until(app, lambda: d.state != "checking")
    return d, opened


def raise_kind(kind):
    def checker():
        raise updates.UpdateError(kind)
    return checker


def test_dialog_new_version_offers_download(app):  # noqa: F811
    info = updates.UpdateInfo("0.1.0", "0.2.0", RELEASES := updates.RELEASES_PAGE + "/x",
                              "## Added\n- things", True)
    d, opened = make_dialog(app, lambda: info)
    assert d.state == "available"
    assert d.download.isVisibleTo(d) and not d.retry.isVisibleTo(d)
    assert "0.2.0" in d.message.text() and "0.1.0" in d.message.text()
    assert "things" in d.notes.toPlainText()
    d.download.click()
    assert opened == [RELEASES]


def test_dialog_up_to_date(app):  # noqa: F811
    d, _ = make_dialog(app, lambda: updates.UpdateInfo("0.1.0", "0.1.0", "", "", False))
    assert d.state == "current" and not d.download.isVisibleTo(d)


@pytest.mark.parametrize("kind,state,retry", [
    (updates.OFFLINE, "offline", True),
    (updates.NOT_FOUND, "not_found", False),
    (updates.RATE_LIMITED, "rate_limited", True),
    (updates.SERVER, "error", True),
])
def test_dialog_failures(app, kind, state, retry):  # noqa: F811
    d, opened = make_dialog(app, raise_kind(kind))
    assert d.state == state
    assert d.retry.isVisibleTo(d) is retry
    assert "HTTP" not in d.message.text()  # never a raw technical error
    if kind == updates.NOT_FOUND:
        d.releases.click()
        assert opened == [updates.RELEASES_PAGE]


def test_dialog_retry_after_offline(app):  # noqa: F811
    answers = [raise_kind(updates.OFFLINE),
               lambda: updates.UpdateInfo("0.1.0", "0.1.0", "", "", False)]
    d, _ = make_dialog(app, lambda: answers.pop(0)())
    assert d.state == "offline"
    d.retry.click()
    assert wait_until(app, lambda: d.state == "current")


def test_auto_check_only_when_allowed_and_daily(app, ctrl):  # noqa: F811
    from portguard.app.main_window import AUTO_CHECK_INTERVAL, MainWindow

    w = MainWindow(ctrl)
    calls = []

    def checker():
        calls.append(1)
        return updates.UpdateInfo("0.1.0", "0.2.0", updates.RELEASES_PAGE, "", True)

    p = ctrl.prefs
    p.update_check, p.update_auto, p.last_update_check, p.notified_version = (
        False, True, 0, "")
    assert not w.auto_update_check(checker=checker)  # network not allowed: no check
    p.update_check = True
    p.update_auto = False
    assert not w.auto_update_check(checker=checker)  # automatic checks off
    p.update_auto = True
    now = time.time()
    assert w.auto_update_check(now=now, checker=checker)
    assert wait_until(app, lambda: p.notified_version == "0.2.0")
    assert "0.2.0" in w.statusBar().currentMessage()
    assert not w.auto_update_check(now=now + 3600, checker=checker)  # not again so soon
    # A day later: checked again, but the same version is not announced twice.
    w.statusBar().clearMessage()
    assert w.auto_update_check(now=now + AUTO_CHECK_INTERVAL + 1, checker=checker)
    assert wait_until(app, lambda: len(calls) == 2)
    app.processEvents()
    assert w.statusBar().currentMessage() == ""
    w.close()
