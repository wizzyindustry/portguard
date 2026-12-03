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
  - [If Windows blocks the installer (Error 4551)](#if-windows-blocks-the-installer)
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

Step-by-step pictures from a real Windows 11 install are in [Install → Windows](#windows).

## Download

Go to the [**Releases page**](https://github.com/wizzyindustry/portguard/releases/latest) and
download **one** file:

| Your computer | File to download |
|---|---|
| Windows 10 / 11 (64-bit) | `PortGuard-Setup-x.y.z.exe` |
| Ubuntu, Debian, Linux Mint, Pop!_OS | `portguard_x.y.z_amd64.deb` |
| Fedora, RHEL, Rocky, Alma, openSUSE | `portguard-x.y.z-1.x86_64.rpm` |
| Arch, or any other distribution | `PortGuard-x.y.z-x86_64.AppImage` |

Not sure which Linux you have? Open a terminal and type `cat /etc/os-release`.

## Install

### Windows

These pictures are from a real install on Windows 11.

**1. Run the installer.** Double-click `PortGuard-Setup-x.y.z.exe` in your Downloads
folder. If Windows shows a blue **"Windows protected your PC"** box (SmartScreen), click
**More info → Run anyway**. If you get **"Error 4551"** instead, see
[If Windows blocks the installer](#if-windows-blocks-the-installer) below.

**2. Allow changes.** Click **Yes** when Windows asks whether the app may make changes to
your device.

**3. Accept the license** and click **Next**, then **Next** (keep the suggested folder),
**Next** again, then **Install** and **Finish**. PortGuard opens at the end.

![The PortGuard installer showing the license agreement page with "I accept the agreement" selected](docs/images/install/installer-license.png)

**4. Lock.** Click **Lock USB storage**. The first time, PortGuard asks you to create a
password (at least 6 characters) and shows a short page explaining what will be blocked.
Click **Lock now** and approve the Windows permission prompt. The status turns red. Unplug
and reconnect any flash drive that was already plugged in: it no longer appears in File
Explorer, and PortGuard shows a "USB device blocked" notification.

![PortGuard on Windows 11 showing "USB storage is LOCKED", with the technical details listing the active settings](docs/images/install/windows-locked.png)

**5. Unlock.** Click **Unlock USB storage**, type your PortGuard password, click **OK**
and approve the permission prompt. The status turns green and flash drives work again.

![The "PortGuard password" box asking for the password to unlock](docs/images/install/windows-unlock-password.png)

![PortGuard on Windows 11 showing "USB storage is UNLOCKED"](docs/images/install/windows-unlocked.png)

Closing the window keeps PortGuard in the system tray. The lock stays active even if you
quit PortGuard:

![Windows notification: "PortGuard is still running in the system tray. The USB lock stays active even if you quit PortGuard."](docs/images/install/windows-tray-notice.png)

To uninstall: **Settings → Apps → Installed apps → PortGuard → Uninstall**. Your USB
settings are restored automatically.

#### If Windows blocks the installer

On many Windows 11 computers, **Smart App Control** is switched on. It blocks programs
that are not digitally signed and are new to Microsoft. PortGuard's installer is not
signed yet, so you may see this:

![Error box: "Unable to execute file in the temporary directory. Setup aborted. Error 4551: An Application Control policy has blocked this file."](docs/images/install/smart-app-control-error.png)

This does **not** mean the file is broken or dangerous: Windows simply doesn't know it yet.
Try these steps in order:

1. **Check that the file is genuine.** Follow
   [How to verify your download](#how-to-verify-your-download-checksums). Only continue if
   the fingerprint matches. If it doesn't, delete the file and download it again from the
   official Releases page.
2. **Remove the "downloaded from the internet" mark**, then run the installer again.
   Either right-click the file → **Properties** → tick **Unblock** at the bottom → **OK**,
   or run this in PowerShell:
   ```powershell
   Unblock-File "$env:USERPROFILE\Downloads\PortGuard-Setup-0.1.0.exe"
   ```
   (Change the version number to match your file.)
3. **If it is still blocked**, Smart App Control is refusing all unsigned programs on your
   PC. Your options:
   - wait for a signed release (signing is planned; watch the Releases page), or
   - run PortGuard from source code, which Smart App Control allows because Python itself is
     signed (see [Building from source](#building-from-source)), or
   - ask whoever manages the PC (an organisation's **Application Control / WDAC** policy
     shows the same error and only IT can change it).

> ⚠️ **Do not switch Smart App Control off just to install PortGuard.** Once it is off,
> Windows only lets you turn it back on by resetting or reinstalling Windows.

**"Windows protected your PC" (SmartScreen)** is a different, milder warning. After checking
the fingerprint, click **More info → Run anyway**.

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
  original settings, updates (see below).

**Updates.** In **Settings → Updates**, tick **Allow checking GitHub for new versions**, then
click **Check now**. A window tells you one of these:

- **A new version is available**: shows what's new, with a **Download from GitHub** button
  that opens the official release page. Download and run the new installer; your settings
  and lock are kept.
- **You're up to date**: you already have the newest version.
- **No internet connection**: connect to the internet and click **Try again**.
- **No release information found**: GitHub has no public release to compare with (for
  example while the project page is private). **Open releases page** lets you look yourself.

To be told automatically, also tick **Check automatically and notify me when a new version
is out**. PortGuard then checks at most about once a day and shows a notification (once per
new version). Click the notification to open the update window. Both options are off until
you turn them on.

Closing the window keeps PortGuard in the system tray. **The lock stays active even if
PortGuard is closed**, because it lives in the operating system, not in the app.

## FAQ

**Will my keyboard and mouse stop working?**
No. By default only USB *storage* is blocked. Keyboards and mice are never blocked, in any
mode.

**Does it block charging?**
No. Charging is electrical. On Linux with USBGuard, a blocked phone in *storage* mode may
charge more slowly because it is not configured as a USB device.

**The installer says "Error 4551: An Application Control policy has blocked this file".**
That is Windows Smart App Control blocking an unsigned program. See
[If Windows blocks the installer](#if-windows-blocks-the-installer) for what to do, and
don't switch Smart App Control off just for this.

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
No. There is no telemetry. The only network access is the optional update check, which is
off until you allow it in Settings. It sends one plain request to the public GitHub
Releases API, either when you click **Check now** or, if you turned on automatic checks, at
most about once a day. No personal information is included.

**"Check now" says "No release information found".**
GitHub has no public release to compare with. This happens while the project's GitHub page
is private or before the first release is published. Click **Open releases page** to look
yourself, or try again later.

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
- **The Windows installer is not code-signed yet**, so Smart App Control may block it
  ([what to do](#if-windows-blocks-the-installer)) and SmartScreen may warn about it.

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
