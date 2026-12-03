# Renaming PortGuard

"PortGuard" is a working name. To rebrand a fork, change these places
(search for `portguard` / `PortGuard` to double-check):

| What | Where |
|---|---|
| Display name, slug, IDs, GitHub repo, license | `portguard/__init__.py` (`APP_NAME`, `APP_SLUG`, `APP_ID`, `ORG_NAME`, `POLKIT_ACTION`, `GITHUB_REPO`, `LICENSE_ID`) |
| Python package name | `pyproject.toml` (`name`, scripts), and the `portguard/` folder if you want to rename the import name |
| Data folder | `portguard/core/paths.py` (`%ProgramData%\PortGuard`, `/var/lib/portguard`) |
| Linux files PortGuard writes | `portguard/core/linux.py` (`MODPROBE_CONF`, `UDEV_RULE`, `MARKER`) |
| Windows installer | `packaging/windows/portguard.iss` (`AppName`, exe names, URLs). **Generate a new `AppId` GUID.** |
| PyInstaller exe names | `packaging/portguard.spec` (`name=`) and `portguard/app/elevation.py` (`portguard-helper.exe`) |
| polkit action | `packaging/linux/org.portguard.manage.policy` (file name, `action id`, exec path) |
| Helper path | `packaging/linux/portguard-helper`, `packaging/linux/nfpm.yaml`, `packaging/linux/preremove.sh`, `portguard/app/elevation.py` |
| Desktop entry | `packaging/linux/org.portguard.PortGuard.desktop` (file name = `APP_ID`) |
| Package metadata | `packaging/linux/nfpm.yaml` |
| AppImage | `packaging/linux/build_appimage.sh` |
| Docs and links | `README.md`, `CHANGELOG.md`, `SECURITY.md`, `docs/*.md` |

Existing installations keep their data in the old folder. If you rename the data folder
in an update, migrate `state.json` so that the recorded original values are not lost.
