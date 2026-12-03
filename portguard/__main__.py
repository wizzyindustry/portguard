"""`python -m portguard` and the frozen executables start here.

The same frozen bundle contains both programs:
  * portguard-helper(.exe), or `portguard --helper ...`  -> privileged helper
  * portguard(.exe)                                     -> GUI
"""

import os
import sys


def run() -> int:
    exe = os.path.basename(sys.argv[0]).lower()
    if "helper" in exe:
        from portguard.helper.cli import main as helper_main

        return helper_main(sys.argv[1:])
    if len(sys.argv) > 1 and sys.argv[1] == "--helper":
        from portguard.helper.cli import main as helper_main

        return helper_main(sys.argv[2:])
    from portguard.app.main import main as gui_main

    return gui_main()


if __name__ == "__main__":
    sys.exit(run())
