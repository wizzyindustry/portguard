"""Generate build assets that are not kept in git:

  packaging/icons/portguard.svg       (copy of the app icon)
  packaging/icons/portguard-256.png   (Linux desktop icon)
  packaging/icons/portguard.ico       (Windows: 16-256 px, PNG-compressed)
  build/version_info.txt              (Windows file version resource)

Run: python tools/build_assets.py   (needs PySide6; works headless)
"""

from __future__ import annotations

import os
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

from portguard import __version__  # noqa: E402

SVG = ROOT / "portguard" / "app" / "resources" / "icons" / "app.svg"
OUT = ROOT / "packaging" / "icons"


def render_png(size: int) -> bytes:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    QSvgRenderer(str(SVG)).render(p)
    p.end()
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba.data())


def write_ico(path: Path, sizes: list[int]) -> None:
    """ICO container with embedded PNGs (supported since Windows Vista)."""
    images = [(s, render_png(s)) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, data in images:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    path.write_bytes(header + entries + blobs)


def version_info() -> str:
    nums = [int(x) for x in __version__.split(".")[:3]] + [0]
    t = tuple(nums[:4])
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'PortGuard contributors'),
      StringStruct('FileDescription', 'PortGuard USB lock'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('ProductName', 'PortGuard'),
      StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def main() -> None:
    QGuiApplication(sys.argv[:1])
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SVG, OUT / "portguard.svg")
    (OUT / "portguard-256.png").write_bytes(render_png(256))
    write_ico(OUT / "portguard.ico", [16, 24, 32, 48, 64, 128, 256])
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    (build / "version_info.txt").write_text(version_info(), encoding="utf-8")
    print("assets written to", OUT)


if __name__ == "__main__":
    main()
