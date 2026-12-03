"""PortGuard: lock and unlock USB storage through a friendly GUI.

Every product-specific name lives here so the project is easy to rename.
Packaging files (Inno Setup script, polkit policy, .desktop file, nfpm config)
repeat a few of these values; docs/RENAMING.md lists every place to change.
"""

__version__ = "0.1.0"

APP_NAME = "PortGuard"
APP_SLUG = "portguard"  # lowercase id for files, folders, packages
APP_ID = "org.portguard.PortGuard"  # reverse-DNS id (desktop file, AppStream)
ORG_NAME = "PortGuard"
POLKIT_ACTION = "org.portguard.manage"
GITHUB_REPO = "wizzyindustry/portguard"  # owner/repo, used only by "Check for updates"

# Change this single value (then run `python tools/set_license.py`) to switch
# the project between GPL-3.0-or-later and MIT.
LICENSE_ID = "GPL-3.0-or-later"
