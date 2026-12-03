"""Run blocking work (helper calls, WMI/sysfs reads) off the GUI thread."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

_alive: set[_Signals] = set()  # keep signal objects alive until delivered


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(object)


class _Task(QRunnable):
    def __init__(self, fn: Callable[[], Any], signals: _Signals) -> None:
        super().__init__()
        self.fn = fn
        self.signals = signals

    def run(self) -> None:
        try:
            result = self.fn()
        except Exception as exc:
            self.signals.failed.emit(exc)
        else:
            self.signals.done.emit(result)


def run_async(fn: Callable[[], Any], on_done: Callable[[Any], None],
              on_error: Callable[[Exception], None] | None = None) -> None:
    signals = _Signals()
    _alive.add(signals)

    def finish_ok(result: Any) -> None:
        _alive.discard(signals)
        on_done(result)

    def finish_err(exc: Exception) -> None:
        _alive.discard(signals)
        if on_error:
            on_error(exc)

    signals.done.connect(finish_ok)
    signals.failed.connect(finish_err)
    QThreadPool.globalInstance().start(_Task(fn, signals))
