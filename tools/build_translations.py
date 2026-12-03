"""Update and compile Qt translations.

  python tools/build_translations.py            # compile .ts -> .qm (used by CI)
  python tools/build_translations.py --update   # also re-scan the source for new strings

Adding a language: copy portguard/app/i18n/portguard_sw.ts to portguard_<code>.ts,
change the `language` attribute, translate it with Qt Linguist
(`pyside6-linguist`), add the code to LANGUAGES in portguard/app/prefs.py and to
the language list in portguard/app/pages.py, then run this script.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
I18N = ROOT / "portguard" / "app" / "i18n"
SOURCES = sorted(str(p) for p in (ROOT / "portguard" / "app").glob("*.py"))


def tool(name: str) -> str:
    exe = shutil.which(f"pyside6-{name}")
    if not exe:
        sys.exit(f"pyside6-{name} not found: pip install PySide6")
    return exe


def main() -> None:
    ts_files = sorted(I18N.glob("portguard_*.ts"))
    if "--update" in sys.argv:
        for ts in ts_files:
            subprocess.run([tool("lupdate"), *SOURCES, "-ts", str(ts)], check=True)
    for ts in ts_files:
        subprocess.run([tool("lrelease"), str(ts), "-qm", str(ts.with_suffix(".qm"))],
                       check=True)


if __name__ == "__main__":
    main()
