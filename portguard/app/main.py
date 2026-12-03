"""GUI entry point."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QLocale, QTranslator
from PySide6.QtWidgets import QApplication

from .. import APP_ID, APP_NAME, ORG_NAME, __version__

I18N_DIR = Path(__file__).parent / "i18n"


def install_translator(app: QApplication, language: str) -> QTranslator | None:
    code = language if language != "system" else QLocale.system().name().split("_")[0]
    if code == "en":
        return None  # English is the source language
    tr = QTranslator(app)
    if tr.load(str(I18N_DIR / f"portguard_{code}.qm")):
        app.installTranslator(tr)
        return tr
    return None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(APP_ID)
    app.setQuitOnLastWindowClosed(False)

    from .controller import Controller
    from .main_window import MainWindow
    from .pages import icon

    app.setWindowIcon(icon("app"))
    ctrl = Controller()
    install_translator(app, ctrl.prefs.language)
    window = MainWindow(ctrl)
    if "--tray" not in argv or window.tray is None:
        window.show()
    if window.tray is None:
        app.setQuitOnLastWindowClosed(True)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
