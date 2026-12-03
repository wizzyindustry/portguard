# PortGuard

**Lock and unlock USB storage with one click: on Windows and Linux.**

PortGuard stops flash drives, external disks and phones in storage mode from working
on your computer, to protect it from data theft and USB-borne malware. Keyboards,
mice, webcams, headsets, printers and phone charging **keep working**. Unlocking needs
your PortGuard password. Everything PortGuard changes can be undone, and uninstalling it
puts your computer back exactly as it was.

Scripts and registry tweaks that do this already exist, but most people don't know how
to find, read or safely run them. PortGuard wraps the same proven, built-in operating
system mechanisms in a simple window with a password, clear status and a safe undo.

**License:** GPL-3.0-or-later (see [LICENSE](LICENSE))

> **Be aware:** PortGuard is a deterrent for shared, office, school and home computers.
> Anyone who has **administrator (root) rights** on the computer can undo it, just as they
> can change any other system setting. See [Limitations](#limitations).

---

## Contents

- [Screenshots](#screenshots)
- [Download](#download)
- [Install](#install): [Windows](#windows) · [Ubuntu / Debian](#ubuntu--debian) · [Fedora / RHEL](#fedora--rhel) · [Arch](#arch-linux) · [AppImage](#appimage-any-distribution)
- [How to verify your download](#how-to-verify-your-download-checksums)
- [Using PortGuard](#using-portguard)
- [FAQ](#faq)
- [Limitations](#limitations)
- [How it works](#how-it-works)
- [Design decisions](#design-decisions)
- [Building from source](#building-from-source)
- [Contributing](#contributing)

---

## Screenshots

| Locked | Unlocked |
|---|---|
| ![PortGuard showing "USB storage is LOCKED" with a red closed padlock and an "Unlock USB storage" button](docs/images/status-locked.png) | ![PortGuard showing "USB storage is UNLOCKED" with a green open padlock and a "Lock USB storage" button](docs/images/status-unlocked.png) |

| Devices | Settings |
|---|---|
| ![Devices tab listing a blocked flash drive, an allowed webcam and an allowed keyboard receiver](docs/images/devices.png) | ![Settings tab with lock mode, start-at-sign-in, notifications, language, password recovery and updates](docs/images/settings.png) |

In Kiswahili:

![PortGuard in Kiswahili showing "Hifadhi ya USB IMEFUNGWA"](docs/images/status-locked-sw.png)

The status is shown with **text and an icon shape** (closed padlock, open padlock, eye),
not only with colour. (Screenshots are generated with `python tools/screenshots.py` from a
simulated system.)

> **Step-by-step installer pictures** (UAC prompt, SmartScreen, Ubuntu Software) will be
> added from the first real release build, because they show the actual installer windows.

## Download

Go to the [**Releases page**](https://github.com/wizzyindustry/portguard/releases/latest) and
download **one** file:

| Your computer | File to download |
|---|---|
| Windows 10 / 11 (64-bit) | `PortGuard-Setup-x.y.z.exe` |
| Ubuntu, Debian, Linux Mint, Pop!_OS | `portguard_x.y.z_amd64.deb` |
| Fedora, RHEL, Rocky, Alma, openSUSE | `portguard-x.y.z.x86_64.rpm` |
| Arch, or any other distribution | `PortGuard-x.y.z-x86_64.AppImage` |

Not sure which Linux you have? Open a terminal and type `cat /etc/os-release`.

## Install

### Windows

1. Double-click `PortGuard-Setup-x.y.z.exe`.
2. Windows may show **"Windows protected your PC"** (SmartScreen), because new open-source
   apps are not yet known to Microsoft. Click **More info → Run anyway**. You can
   [verify the file](#how-to-verify-your-download-checksums) first if you like.
3. Click **Yes** when Windows asks whether the installer may make changes.
4. Follow the steps (Next → Install → Finish). PortGuard opens at the end.

To uninstall: **Settings → Apps → Installed apps → PortGuard → Uninstall**. Your USB
settings are restored automatically.

### Ubuntu / Debian

Double-click the `.deb` file to open it in the Software app and click **Install**, or in a
terminal:

```sh
cd ~/Downloads
sudo apt install ./portguard_*_amd64.deb
```

For trusted drives and the advanced mode, also install USBGuard (PortGuard can do this
for you from **Settings**):

```sh
sudo apt install usbguard
```

Uninstall: `sudo apt remove portguard`. Your USB settings are restored automatically.

### Fedora / RHEL

```sh
cd ~/Downloads
sudo dnf install ./portguard-*.x86_64.rpm
sudo dnf install usbguard        # optional, recommended
```

Uninstall: `sudo dnf remove portguard`.

### Arch Linux

Use the AppImage (below), or install USBGuard first (`sudo pacman -S usbguard`) and then
use the AppImage.

### AppImage (any distribution)

```sh
chmod +x PortGuard-*-x86_64.AppImage
./PortGuard-*-x86_64.AppImage
```

Your file manager can also do this: right-click → **Properties → Allow executing as
program**, then double-click.

AppImages are not "installed", so there is no automatic restore on removal. **Before
deleting the AppImage, open PortGuard → Settings → Restore original settings.** For
everyday use the `.deb`/`.rpm` packages are recommended.

PortGuard needs **polkit** (`pkexec`) to ask for administrator permission. All mainstream
desktops include it. If it is missing, install `pkexec` (Debian/Ubuntu) or `polkit`
(Fedora/Arch).

## How to verify your download (checksums)

Every release includes a file `SHA256SUMS.txt` listing the SHA-256 fingerprint of each
download. If the fingerprint of your file matches, the file was not damaged or
tampered with.

**Windows** (PowerShell, in your Downloads folder):

```powershell
Get-FileHash .\PortGuard-Setup-0.1.0.exe -Algorithm SHA256
```

**Linux:**

```sh
sha256sum -c SHA256SUMS.txt --ignore-missing
```

Compare the long string with the one in `SHA256SUMS.txt`. It must match exactly.

## Using PortGuard

1. **First lock:** click **Lock USB storage**. PortGuard asks you to create a password
   (at least 6 characters; keep it somewhere safe), then shows a one-page summary of what
   will be blocked, what keeps working and how to undo it.
2. **Approve the permission prompt** (Windows: *Yes* in the blue UAC window; Linux: your
   administrator password). PortGuard needs it every time it changes a system setting.
3. The status turns red: **USB storage is LOCKED**. **Unplug and reconnect** any drive that
   was already plugged in.
4. **To unlock:** click **Unlock USB storage**, enter your PortGuard password and approve
   the prompt.

**Tabs:**

- **Status:** the real state of the computer, read directly from the system, plus any
  warnings. *Technical details* shows each individual setting.
- **Devices:** USB devices connected right now and whether they are allowed or blocked.
  On Linux with USBGuard you can **trust** a specific flash drive so it keeps working
  while locked.
- **Activity:** when the computer was locked/unlocked, wrong passwords, blocked devices.
  **Export to CSV** for a spreadsheet.
- **Settings:** lock mode (storage only / read-only / advanced), start at sign-in,
  notifications, language (English, Kiswahili), password change and recovery, restore
  original settings, optional update check.

Closing the window keeps PortGuard in the system tray. **The lock stays active even if
PortGuard is closed**, because it lives in the operating system, not in the app.

## FAQ

**Will my keyboard and mouse stop working?**
No. By default only USB *storage* is blocked. Keyboards and mice are never blocked, in any
mode.

**Does it block charging?**
No. Charging is electrical. On Linux with USBGuard, a blocked phone in *storage* mode may
charge more slowly because it is not configured as a USB device.

**I forgot my PortGuard password.**
Open **Settings → Forgot password (administrator)**. Anyone who can approve the
administrator prompt on this computer can set a new password.

**I plugged in a drive and it still works.**
Drives that were connected before locking keep working until they are unplugged. Unplug
and reconnect it. On Linux without USBGuard, a mounted drive keeps the driver busy: safely
eject it and click Lock again.

**The status says "partly applied".**
Something changed one of the settings (for example another program or an administrator).
Click **Repair lock**.

**Does PortGuard send any data anywhere?**
No. There is no telemetry. The only network access is the optional **Check for updates**
button, which is off by default and only contacts the public GitHub Releases API.

**Does it work on a work/school computer?**
It installs, but if your organisation manages the computer (domain Group Policy or
Intune), central policy can override PortGuard. PortGuard warns you when it detects this.
Ask your IT department first.

**Can it block someone from booting another operating system from a USB stick?**
No. That is controlled by the BIOS/UEFI. Set a firmware password and disable USB boot there.

**Why is trusting drives Linux-only?**
On Windows, the built-in "allowed devices" policy does not override the two blocking
layers PortGuard uses, so it cannot be made reliable yet. We'd rather not ship a feature
that only half works. See [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## Limitations

- **Administrator/root bypass.** Anyone with administrator rights can undo any OS setting,
  including these. PortGuard does not claim otherwise.
- **Domain-managed PCs.** Group Policy or Intune can override local settings at any time.
- **Reboots/replugs.** Changes apply to newly connected drives. Connected drives must be
  replugged, and in rare cases the PC must be restarted.
- **Windows:** no trusted drives and no "block all" mode in this version.
- **Linux without USBGuard:** phones in file-transfer (MTP) mode are not blocked, and
  there are no trusted drives or "block all" mode. If `usb-storage` is compiled into the
  kernel, USBGuard is required.
- **Linux read-only mode** is best effort (a udev rule). Replug drives after enabling it.
- **Malicious USB hardware** that only pretends to be a keyboard (BadUSB) is not blocked,
  because keyboards must keep working. Serial numbers of trusted drives can be faked.
- **Booting from USB** is a BIOS/UEFI setting and is out of scope.

## How it works

PortGuard uses only documented, built-in mechanisms: no custom drivers, and no deleted or
renamed system files.

| | Lock storage | Read-only |
|---|---|---|
| **Windows** | Removable Storage Access policy `Deny_All=1` **and** `USBSTOR`/`UASPStor` driver `Start=4` | `Deny_Write=1` for removable disks |
| **Linux** | USBGuard rule `block with-interface one-of { 08:*:* }`, or kernel modules `usb-storage`/`uas` blacklisted | udev rule running `blockdev --setro` |

The GUI runs as you. A small helper program (the only part that runs with administrator
rights) makes the changes, and only through a fixed list of actions. Every key, file,
rule and command is explained in **[docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md)**, which
is written to help you learn how USB protection works on each operating system.

## Design decisions

Choices made while building v0.1, so they are visible and easy to revisit:

- **Password checks happen in the privileged helper.** The password hash is readable only
  by administrators/root, so the GUI sends the password to the helper over a private
  channel (stdin on Linux, a one-time named pipe after UAC on Windows), never on the
  command line.
- **Three helper verbs beyond the original spec:** `set-password`, `reset-password` (the
  admin recovery path) and `install-usbguard` (installing USBGuard with consent). Writing
  an admin-only hash and installing packages both need administrator rights.
- **`lock` takes an optional mode** (`storage` or `all`) instead of a separate verb.
  `restore --force` skips the password for the uninstaller, and `status --accept` records the
  current state during startup reconcile.
- **Windows: trusted drives and "block all" are Linux-only in v0.1** (see FAQ).
- **Windows also disables `UASPStor`.** Fast external SSDs use it instead of `USBSTOR`.
  The spec's Linux part covers `uas` for the same reason.
- **No `gpupdate /force`.** It is not needed for these values, and on domain PCs it could
  re-apply domain policy over them.
- **USBGuard `generate-policy` is used only in advanced mode.** In storage mode, a final
  `allow` rule already keeps every non-storage device working.
- **Refuses to lock when the OS itself runs from a USB disk.** Locking would make the
  machine unbootable ("never lock the user out").
- **Only security-relevant settings need the password** (lock mode, trusted drives,
  unlock, restore). Language, notifications and start-at-sign-in are personal
  preferences stored per user. The lock itself does not depend on them.
- **Polling every 4 seconds** detects blocked-device insertions in the GUI (the same way on
  both OSes, without extra system services).
- **Linux packages are built with nfpm.** It is a single tool that makes both `.deb` and
  `.rpm` from one config.

## Building from source

Requirements: Python 3.11+.

```sh
git clone https://github.com/wizzyindustry/portguard.git
cd portguard
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python tools/build_translations.py
python -m portguard             # start the GUI
pytest                          # run the tests
```

Installers (CI does this automatically when a `v*` tag is pushed, see
[.github/workflows/release.yml](.github/workflows/release.yml)):

```sh
python tools/build_assets.py                 # icons + Windows version resource
pyinstaller packaging/portguard.spec --noconfirm
# Windows:
iscc /DAppVersion=0.1.0 packaging\windows\portguard.iss
# Linux:
VERSION=0.1.0 nfpm pkg --config packaging/linux/nfpm.yaml --packager deb --target dist/
VERSION=0.1.0 nfpm pkg --config packaging/linux/nfpm.yaml --packager rpm --target dist/
VERSION=0.1.0 sh packaging/linux/build_appimage.sh
```

When running from source on Linux, privileged actions use
`pkexec env PYTHONPATH=… python -m portguard.helper`, which shows polkit's generic prompt
instead of PortGuard's own.

**Renaming the project** (for a fork): see [docs/RENAMING.md](docs/RENAMING.md).
**Switching the license** to MIT: set `LICENSE_ID = "MIT"` in `portguard/__init__.py` and
run `python tools/set_license.py`.

## Contributing

Contributions are welcome, especially **translations**, testing on more distributions,
and documentation. See [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). Please report security problems privately as
described in [SECURITY.md](SECURITY.md).
