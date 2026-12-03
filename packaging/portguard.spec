# PyInstaller spec for PortGuard (one-folder build).
#   pyinstaller packaging/portguard.spec --noconfirm
# Windows output: dist/portguard/portguard.exe (GUI, runs as the user)
#                 dist/portguard/portguard-helper.exe (console, manifest
#                 requestedExecutionLevel=requireAdministrator -> UAC)
# Linux output:   dist/portguard/portguard (GUI; `portguard --helper` = helper)
# ruff: noqa
import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))  # noqa: F821 (SPECPATH from PyInstaller)
IS_WIN = sys.platform == "win32"

hidden = [
    "portguard.helper.cli",
    "portguard.app.main",
    "portguard.core.windows" if IS_WIN else "portguard.core.linux",
    "argon2",
    "_argon2_cffi_bindings",
]
if IS_WIN:
    hidden += ["wmi", "pythoncom", "pywintypes", "win32com.client"]

datas = [
    (os.path.join(ROOT, "portguard", "app", "resources", "icons"),
     os.path.join("portguard", "app", "resources", "icons")),
    (os.path.join(ROOT, "portguard", "app", "i18n", "*.qm"),
     os.path.join("portguard", "app", "i18n")),
]

# Qt modules PortGuard does not use (keeps the download small).
excludes = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
    "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtPdf", "PySide6.QtBluetooth",
    "PySide6.QtNetwork", "PySide6.QtSql", "PySide6.QtTest", "tkinter",
]

a = Analysis(  # noqa: F821
    [os.path.join(ROOT, "packaging", "launcher.py")],
    pathex=[ROOT],
    hiddenimports=hidden,
    datas=datas,
    excludes=excludes,
    noarchive=False,
)
# Drop large files a widgets-only app never loads: the software OpenGL fallback
# (~20 MB) and Qt's own translation catalogues (~7 MB; PortGuard ships its own .qm).
a.binaries = [b for b in a.binaries if not b[0].lower().endswith("opengl32sw.dll")]
a.datas = [d for d in a.datas
           if not d[0].replace("\\", "/").startswith("PySide6/translations/")]

pyz = PYZ(a.pure)  # noqa: F821

icon = os.path.join(ROOT, "packaging", "icons", "portguard.ico") if IS_WIN else None
version_file = os.path.join(ROOT, "build", "version_info.txt") if IS_WIN else None
if version_file and not os.path.exists(version_file):
    version_file = None

gui = EXE(  # noqa: F821
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="portguard",
    console=False,
    icon=icon,
    version=version_file,
)
targets = [gui]

if IS_WIN:
    helper = EXE(  # noqa: F821
        pyz, a.scripts, [],
        exclude_binaries=True,
        name="portguard-helper",
        console=True,  # the GUI hides the window; console gives stdout for scripts
        uac_admin=True,  # embeds requestedExecutionLevel="requireAdministrator"
        icon=icon,
        version=version_file,
    )
    targets.append(helper)

coll = COLLECT(  # noqa: F821
    *targets, a.binaries, a.datas,
    strip=False,
    upx=False,
    name="portguard",
)
