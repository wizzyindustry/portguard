"""PyInstaller entry script. The same bundle runs the GUI or the helper
depending on the executable name / --helper flag (see portguard/__main__.py)."""

import sys

from portguard.__main__ import run

if __name__ == "__main__":
    sys.exit(run())
