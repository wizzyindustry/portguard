"""Switch the project license in one step.

1. Edit LICENSE_ID in portguard/__init__.py ("GPL-3.0-or-later" or "MIT").
2. Run: python tools/set_license.py

This rewrites LICENSE, the license field in pyproject.toml and
packaging/linux/nfpm.yaml, and the license badge line in README.md.
"""

from __future__ import annotations

import datetime
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from portguard import LICENSE_ID  # noqa: E402

TEXTS = {"GPL-3.0-or-later": "GPL-3.0.txt", "MIT": "MIT.txt"}


def main() -> None:
    if LICENSE_ID not in TEXTS:
        sys.exit(f"LICENSE_ID must be one of {sorted(TEXTS)}, got {LICENSE_ID!r}")
    text = (ROOT / "licenses" / TEXTS[LICENSE_ID]).read_text(encoding="utf-8")
    text = text.replace("{year}", str(datetime.date.today().year))
    (ROOT / "LICENSE").write_text(text, encoding="utf-8")

    def sub(path: str, pattern: str, repl: str) -> None:
        p = ROOT / path
        new = re.sub(pattern, repl, p.read_text(encoding="utf-8"), flags=re.M)
        p.write_text(new, encoding="utf-8")

    sub("pyproject.toml", r'^license = \{ text = ".*" \}$',
        f'license = {{ text = "{LICENSE_ID}" }}')
    sub("packaging/linux/nfpm.yaml", r"^license: .*$", f"license: {LICENSE_ID}")
    sub("README.md", r"^\*\*License:\*\* .*$",
        f"**License:** {LICENSE_ID} (see [LICENSE](LICENSE))")
    print(f"License set to {LICENSE_ID}")


if __name__ == "__main__":
    main()
