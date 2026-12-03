# How PortGuard works

This page lists **every** setting, file and command PortGuard touches, so you can
audit it, learn from it, or undo it by hand. If PortGuard ever changes something
that is not on this page, that is a bug. Please report it.

- [The big picture](#the-big-picture)
- [Windows](#windows)
- [Linux](#linux)
- [PortGuard's own files](#portguards-own-files)
- [The privileged helper](#the-privileged-helper)
- [Network access (update check only)](#network-access-update-check-only)
- [The app password](#the-app-password)
- [Undoing everything by hand](#undoing-everything-by-hand)
- [Limits: what PortGuard cannot do](#limits-what-portguard-cannot-do)

---

## The big picture

```
 ┌───────────────────────────┐        fixed verbs only         ┌──────────────────────────┐
 │  PortGuard window (GUI)    │  lock / unlock / readonly-on …  │  portguard-helper         │
 │  runs as YOU (normal user) │ ──────────────────────────────▶ │  runs as Administrator /  │
 │  reads status, shows it    │   + password over stdin/pipe    │  root, only after UAC /   │
 │  never changes the system  │ ◀────────────────────────────── │  polkit approval          │
 └───────────────────────────┘        JSON result              └──────────┬───────────────┘
                                                                         │ changes only the
                                                                         ▼ settings listed below
                                                    Windows registry / Linux config files
```

1. The GUI can **read** the system state without special rights, so the status you see is
   always the real one.
2. To **change** anything, the GUI starts the helper through the operating system's own
   permission prompt (UAC on Windows, `pkexec`/polkit on Linux).
3. The helper accepts a short, fixed list of verbs. Every argument is checked against a
   strict pattern. It never runs a shell and never runs a command made from your input.
4. Before changing a setting for the first time, the helper records its **original value**.
   Unlock and uninstall put that exact value back.
5. After every change the helper reads the system again (`verify`) and the GUI shows that
   real result.

---

## Windows

PortGuard uses two independent, documented Windows mechanisms. Both are applied when
you lock, so if one is overridden the other still blocks drives.

### Layer 1: Removable Storage Access policy

This is the registry form of the Group Policy setting *Computer Configuration →
Administrative Templates → System → Removable Storage Access → "All Removable Storage
classes: Deny all access"*. Writing the registry value directly means it also works on
Windows **Home**, which has no Group Policy editor.

| Key | Value | Type | Locked | Unlocked |
|---|---|---|---|---|
| `HKLM\SOFTWARE\Policies\Microsoft\Windows\RemovableStorageDevices` | `Deny_All` | DWORD | `1` | original value (normally: value absent) |

`Deny_All` covers every removable-storage class: removable disks, CD/DVD, floppy, tape and
**WPD** (phones and cameras in file-transfer/MTP mode).

### Layer 2: USB storage driver services

| Key | Value | Type | Locked | Windows default |
|---|---|---|---|---|
| `HKLM\SYSTEM\CurrentControlSet\Services\USBSTOR` | `Start` | DWORD | `4` (disabled) | `3` (start on demand) |
| `HKLM\SYSTEM\CurrentControlSet\Services\UASPStor` | `Start` | DWORD | `4` (disabled) | `3` |

`USBSTOR` is the driver for normal USB flash drives and disks. `UASPStor` is used by
fast "USB Attached SCSI" drives (many external SSDs), so it is disabled too. (`UASPStor`
only exists on Windows 8 and later; PortGuard skips it if the key is missing.)

After writing these values, PortGuard runs `sc.exe stop USBSTOR` and `sc.exe stop
UASPStor`. Windows usually refuses to stop a driver while a drive is attached. That is
expected and ignored, which is why the app asks you to **unplug and reconnect** drives
(in rare cases a restart is needed).

Keyboards, mice, webcams, audio and printers use other drivers (`HidUsb`, `usbvideo`,
`usbaudio`, `usbprint` …), so they keep working. Charging is electrical and is never
affected.

### Read-only mode

| Key | Value | Type | On | Off |
|---|---|---|---|---|
| `HKLM\SOFTWARE\Policies\Microsoft\Windows\RemovableStorageDevices\{53f5630d-b6bf-11d0-94f2-00a0c91efb8b}` | `Deny_Write` | DWORD | `1` | original value (normally absent) |

`{53f5630d-b6bf-11d0-94f2-00a0c91efb8b}` is the device-interface class of removable
disks. This is the registry form of the Group Policy *"Removable Disks: Deny write
access"*. Reading is still allowed. Read-only and lock are mutually exclusive:
switching from one to the other first restores the values of the other.

### Keys PortGuard creates

If `RemovableStorageDevices` (or the `{53f5630d…}` subkey) did not exist before, PortGuard
records that and deletes the key again on unlock, but **only if it is empty**, so values
someone else added later are never lost.

### Why no `gpupdate /force`?

Windows' storage stack reads these policy values when a device arrives, so `gpupdate` is
not needed. Running it on a domain-joined PC could even re-apply the domain's policy over
PortGuard's values. PortGuard therefore never runs it.

### Safety checks before locking

- If Windows itself is running from a USB disk (Windows To Go, some portable setups),
  PortGuard **refuses to lock**: disabling `USBSTOR`/`UASPStor` would stop the PC from
  booting. Detected with WMI: `Win32_LogicalDisk(SystemDrive)` → partition →
  `Win32_DiskDrive.InterfaceType == "USB"`.
- **Domain-joined** PCs (`NetGetJoinInformation`) and PCs enrolled in **MDM/Intune** get
  a warning: central policy may override local settings. MDM means a subkey of
  `HKLM\SOFTWARE\Microsoft\Enrollments` with `EnrollmentState = 1` and a `ProviderID`
  such as `MS DM Server` (Intune). The internal enrollments Windows creates on every PC
  (`Local Authority`, `Cloud Authority`, `Deploy Authority` …) are ignored.

### Device list

Read with WMI: `SELECT DeviceID, Name, PNPClass, Service, ConfigManagerErrorCode FROM
Win32_PnPEntity WHERE DeviceID LIKE 'USB%'`. The vendor and product IDs come from
`VID_xxxx&PID_xxxx` in the device ID, and the serial number is the last part of the
instance ID (when Windows has a real one). A storage device with a non-zero
`ConfigManagerErrorCode` is shown as **Blocked**.

### Not available on Windows in this version

- **Trusted drives (allow-list).** Windows' *Device Installation Restrictions*
  (`AllowDeviceIDs`) do not override `Deny_All` or a disabled `USBSTOR` driver, so an
  allow-list cannot be made reliable together with the two lock layers. Rather than ship a
  half-working feature, it is Linux-only in v0.1. The app says so.
- **"Block all USB except keyboards and mice".** On Windows this would need
  `DenyDeviceClasses` with retroactive removal, which can disable built-in devices and is
  hard to undo safely. It is Linux-only (USBGuard) in v0.1.

---

## Linux

PortGuard picks the best mechanism available:

1. **USBGuard**, when the `usbguard` program and `/etc/usbguard/` exist. This is preferred.
   It supports trusted drives and the advanced "block all" mode.
2. **Kernel-module blacklist**, the fallback that works everywhere.
3. **udev rule** for read-only mode (independent of 1 and 2).

PortGuard never renames, deletes or modifies kernel module (`.ko`) files.

### 1. USBGuard

[USBGuard](https://usbguard.github.io/) uses the kernel's USB *authorization* feature: a
device that is not authorized is never configured, so no driver ever talks to it.

**Files PortGuard writes** (originals are copied to `/var/lib/portguard/backup/` first):

| File | Mode | What PortGuard writes |
|---|---|---|
| `/etc/usbguard/rules.conf` | `0600 root:root` | the rule set below |
| `/etc/usbguard/usbguard-daemon.conf` | `0600 root:root` | your original file, with these keys set: |

| Daemon setting | Value | Why |
|---|---|---|
| `RuleFile` | `/etc/usbguard/rules.conf` | use PortGuard's rules |
| `PresentDevicePolicy` | `apply-policy` | also block drives already plugged in |
| `IPCAllowedUsers` | `root` | only root may change the policy over IPC |
| `IPCAllowedGroups` | *(empty)* | no group (e.g. `wheel`) gets IPC access |

PortGuard warns if `/etc/usbguard/IPCAccessControl.d/` contains files, because those can
grant other users IPC access.

**Rules for "Block USB storage" (default):**

```
# Managed by PortGuard - mode: storage
# 1. Trusted drives (PortGuard allow-list)
allow id 0781:5567 serial "4C530001231120115142"
# 2. Block any device that has a USB mass-storage interface (class 08)
block with-interface one-of { 08:*:* }
# 3. Allow every other device (keyboards, mice, webcams, audio, ...)
allow
```

USBGuard uses the **first** rule that matches. Trusted drives come first, then anything
with a mass-storage interface (class `08`) is blocked, and everything else is allowed.
A composite device that pretends to be a keyboard *and* a flash drive is blocked, because
it has a class-08 interface.

**Rules for "Advanced: block all USB except keyboards and mice":**

```
# Managed by PortGuard - mode: all
allow id … (trusted drives)
block with-interface one-of { 08:*:* }
# devices connected when the lock was applied (from `usbguard generate-policy --no-hashes`,
#   minus any line with a class-08 interface)
allow id 1d6b:0002 serial "0000:00:14.0" name "xHCI Host Controller" with-interface 09:00:00
allow id 046d:c52b serial "" name "USB Receiver" with-interface { 03:01:01 03:01:02 03:00:00 }
…
# keyboards, mice (HID, class 03) and hubs (class 09) plugged in later
allow with-interface one-of { 03:*:* 09:*:* }
# everything else: blocked by ImplicitPolicyTarget=block (USBGuard default)
```

`generate-policy` is only used in this mode. It keeps the devices that are connected
right now (including built-in laptop webcams, Bluetooth and fingerprint readers) working.
In the default storage mode it is not needed, because the final `allow` rule already
lets every non-storage device through.

**Commands:** `systemctl enable usbguard.service`, `systemctl restart usbguard.service`.
If the restart fails, PortGuard immediately puts the original files back.

**What PortGuard records before the first lock:** whether `usbguard.service` was enabled
and active, and the value of `/sys/bus/usb/devices/usbN/authorized_default` for every USB
controller.

**Unlock** restores the original `rules.conf` and `usbguard-daemon.conf`, then:

- if USBGuard was running before, it is restarted with *your* original rules;
- if it was not, it is stopped (and disabled again if it was disabled). PortGuard then writes
  the recorded values back to `authorized_default` and writes `1` to
  `/sys/bus/usb/devices/*/authorized` for devices left de-authorized, because a stopped
  USBGuard does not undo its kernel settings by itself.

**Installing USBGuard** (only when you click *Install USBGuard* and confirm): one of
`apt-get install -y usbguard`, `dnf install -y usbguard`, `pacman -S --noconfirm --needed
usbguard` or `zypper --non-interactive install usbguard`, followed by `systemctl disable
--now usbguard.service`. Some distributions start USBGuard straight after installing it,
with a "block everything new" policy. PortGuard stops it so nothing changes until you
click Lock.

### 2. Kernel-module blacklist (fallback)

File: `/etc/modprobe.d/portguard-usb-storage.conf` (mode `0644`):

```
# Managed by PortGuard
# Blocks USB mass storage. Delete this file (or click Unlock) to undo.
blacklist usb-storage
blacklist uas
install usb-storage /bin/false
install uas /bin/false
```

- `blacklist` stops the module from being loaded automatically.
- `install … /bin/false` also stops it from being loaded on request: loading "succeeds"
  without doing anything.
- `uas` is the driver for USB Attached SCSI drives, so it is covered too.

Then PortGuard unloads the running modules: `modprobe -r uas`, then `modprobe -r
usb_storage` (`uas` depends on `usb_storage`, so it goes first). If a drive is mounted,
the kernel refuses ("module in use"). The file stays, so the lock still takes effect after
the drive is removed or after a reboot. The app shows *"A USB drive is still in use… eject
it and click Lock again"*.

**Unlock:** delete the file, then `modprobe usb_storage` and `modprobe uas`.

If `usb_storage` is compiled into the kernel (no `/sys/module/usb_storage/initstate`),
blacklisting cannot work. PortGuard says so and suggests installing USBGuard.

Limitation: phones in MTP/PTP (file-transfer) mode do not use `usb-storage`, so the
fallback does not block them. USBGuard's advanced mode does.

### 3. Read-only mode (udev, best effort)

File: `/etc/udev/rules.d/80-portguard-readonly.rules`:

```
# Managed by PortGuard: make USB block devices read-only (best effort).
ACTION=="add|change", SUBSYSTEM=="block", ENV{ID_BUS}=="usb", RUN+="/usr/sbin/blockdev --setro %N"
```

Then `udevadm control --reload` and `udevadm trigger --action=change
--subsystem-match=block`, so drives that are already connected become read-only too.
When turning it off, PortGuard deletes the file, reloads udev and runs
`blockdev --setrw /dev/<name>` for every USB block device.

Why "best effort": a filesystem that was already mounted read-write before the rule ran
may keep its write access until it is unmounted, and a root user can always run
`blockdev --setrw`. Unplug and reconnect drives after turning read-only mode on.

### Safety check before locking

If the root filesystem `/` lives on a USB disk (checked through `/proc/self/mounts` and
`/sys/class/block/<dev>`, following device-mapper `slaves/` for LVM/LUKS), PortGuard
**refuses to lock**.

### Device list

Read directly from sysfs, with no `lsusb` needed: `/sys/bus/usb/devices/<bus>-<port>/`
(`idVendor`, `idProduct`, `manufacturer`, `product`, `serial`, `authorized`) and its
interface directories (`bInterfaceClass`, `driver`). A storage device is shown as
**Blocked** when it is de-authorized or its class-08 interface has no driver bound.

---

## PortGuard's own files

| | Windows | Linux | Permissions |
|---|---|---|---|
| Data folder | `%ProgramData%\PortGuard` | `/var/lib/portguard` | owner Administrators/root; others read-only |
| `state.json` | ✓ | ✓ | admins/root write, everyone read (the GUI shows status) |
| `auth.json` | ✓ | ✓ | **admins/root only** (password hash) |
| `audit.log` (+ `.1`) | ✓ | ✓ | admins/root write, everyone read (Activity tab) |
| `backup/` | – | ✓ | **root only** (copies of replaced files) |
| Your preferences | `HKCU\Software\PortGuard\PortGuard` | `~/.config/PortGuard/PortGuard.conf` | yours |
| Your activity log | `%AppData%\PortGuard\PortGuard\activity.log` | `~/.local/share/PortGuard/PortGuard/activity.log` | yours |
| Start with system | `HKCU\…\CurrentVersion\Run\PortGuard` | `~/.config/autostart/portguard.desktop` | yours |

On Windows the data folder's permissions are set with
`icacls <path> /setowner *S-1-5-32-544` and `icacls <path> /inheritance:r /grant:r
*S-1-5-18:F *S-1-5-32-544:F *S-1-5-32-545:RX` (SYSTEM and Administrators full control,
Users read). `auth.json` gets no Users entry at all. Well-known SIDs are used so this
works in every Windows language. Ownership is reset first, so a folder a normal user
created in advance cannot be abused.

`state.json` example:

```json
{
  "mode": "storage_locked",
  "method": "registry",
  "originals": {
    "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\RemovableStorageDevices\\": {"exists": false, "value": null},
    "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\RemovableStorageDevices\\Deny_All": {"exists": false, "value": null},
    "HKLM\\SYSTEM\\CurrentControlSet\\Services\\USBSTOR\\Start": {"exists": true, "value": 3}
  },
  "allowlist": [],
  "password_set": true
}
```

A key ending in `\` records whether the registry *key* existed. Originals are written once,
the first time PortGuard changes a setting, and never overwritten.

---

## The privileged helper

`portguard-helper` (Windows: `portguard-helper.exe`, whose manifest asks for administrator
rights; Linux: `/usr/libexec/portguard/portguard-helper`, started through `pkexec` and the
polkit action `org.portguard.manage`, `auth_admin`).

| Verb | Argument (exact pattern) | Needs PortGuard password? |
|---|---|---|
| `lock` | optional `storage` or `all` | only if it *weakens* the current lock (e.g. all → storage) |
| `unlock` | – | yes |
| `readonly-on` | – | only if currently locked (it weakens the lock) |
| `readonly-off` | – | yes |
| `allow` | `^[0-9a-f]{4}:[0-9a-f]{4}(:[A-Za-z0-9._-]{1,126})?$` | yes |
| `disallow` | same | yes |
| `status` | optional `--accept` | only `--accept` of a weaker state |
| `restore` | optional `--force`, `--purge` | yes, unless `--force` (uninstaller / admin) |
| `set-password` | – | the current one, if a password exists |
| `reset-password` | – | no: OS administrator approval *is* the check (recovery) |
| `install-usbguard` | – (Linux) | no (it changes nothing until you lock) |

The `set-password`, `reset-password` and `install-usbguard` verbs were added on top of the
original spec: the password hash must only be readable by administrators, so creating,
changing and recovering it has to happen in the helper.

Secrets are never put on the command line, where other programs could see them. They are
sent as one JSON object, `{"password": "…", "new_password": "…"}`:

- **Linux / already elevated:** over stdin (pkexec passes it through).
- **Windows from the normal-user GUI:** UAC cannot redirect stdin, so the GUI creates a
  one-time named pipe `\\.\pipe\portguard-<32 random hex>` protected by a random 256-bit
  key (HMAC challenge), passes the name and key as `--pipe`/`--key`, and the elevated
  helper connects back. Only raw bytes are exchanged (`send_bytes`/`recv_bytes`), never
  Python pickles.

The answer is one JSON object, for example
`{"ok": true, "status": {"state": "storage_locked", …}, "verified": true}` or
`{"ok": false, "error": "auth_failed", "attempts_left": 4}`.

Every action, failed password and error is written to `audit.log`.

---

## Network access (update check only)

PortGuard never contacts the network unless the user turns on **Settings → Updates →
Allow checking GitHub for new versions** (off by default). Then it sends exactly one
request:

```
GET https://api.github.com/repos/wizzyindustry/portguard/releases/latest
Accept: application/vnd.github+json
User-Agent: PortGuard-update-check
```

No cookies, account, device ID or other personal information is sent. It runs when the
user clicks **Check now**, or, if **Check automatically and notify me** is also on, at most
about once every 20 hours while PortGuard is running. Only the version number
(`tag_name`), the release notes and the release page link are read from the answer. The
**Download** button only ever opens a page under `https://github.com/wizzyindustry/portguard/`.
PortGuard never downloads or installs anything by itself.

The time of the last automatic check and the newest version already announced are
stored in the user's preferences (`last_update_check`, `notified_version`), so each new
version is announced only once.

---

## The app password

- Stored only as an **Argon2id** hash (`argon2-cffi` defaults), or PBKDF2-SHA256 with
  600 000 iterations if argon2 is unavailable, in `auth.json`, which only
  administrators/root can read. The helper is the only program that reads it.
- At least 6 characters.
- After **5 wrong attempts**, every attempt is refused for **60 seconds**, even with
  the right password.
- **Forgot it?** *Settings → Forgot password (administrator)* runs `reset-password`, which
  only needs the operating system's administrator approval.
- Locking never needs the password. Unlocking, read-only off, trusted drives, restoring and
  weakening the mode do.

---

## Undoing everything by hand

You should never need this: *Settings → Restore original settings* or uninstalling does
it for you. For learning, or if PortGuard is broken:

**Windows** (administrator Command Prompt):

```bat
reg delete "HKLM\SOFTWARE\Policies\Microsoft\Windows\RemovableStorageDevices" /v Deny_All /f
reg delete "HKLM\SOFTWARE\Policies\Microsoft\Windows\RemovableStorageDevices\{53f5630d-b6bf-11d0-94f2-00a0c91efb8b}" /v Deny_Write /f
reg add "HKLM\SYSTEM\CurrentControlSet\Services\USBSTOR" /v Start /t REG_DWORD /d 3 /f
reg add "HKLM\SYSTEM\CurrentControlSet\Services\UASPStor" /v Start /t REG_DWORD /d 3 /f
```

(If `state.json` shows different original values, use those instead.)

**Linux** (as root):

```sh
rm -f /etc/modprobe.d/portguard-usb-storage.conf /etc/udev/rules.d/80-portguard-readonly.rules
modprobe usb_storage; modprobe uas; udevadm control --reload
# USBGuard: copy back your originals, then restart or stop the service
cp /var/lib/portguard/backup/etc__usbguard__rules.conf /etc/usbguard/rules.conf
cp /var/lib/portguard/backup/etc__usbguard__usbguard-daemon.conf /etc/usbguard/usbguard-daemon.conf
systemctl restart usbguard   # or: systemctl disable --now usbguard
```

---

## Limits: what PortGuard cannot do

- **Anyone with administrator/root rights can undo it.** They can edit the same registry
  values or files. PortGuard is a deterrent for shared, office, school and home PCs. It is
  not protection against the computer's own administrators.
- **Managed PCs:** domain Group Policy or Intune can overwrite local values at any time.
- **Already-connected drives** may keep working until they are unplugged, and in rare
  cases until a restart.
- **Booting another operating system** from a USB stick is controlled by the BIOS/UEFI, not
  by Windows or Linux. Set a firmware password and disable USB boot if that matters to you.
- **Serial numbers can be faked** by malicious hardware, so a trusted-drive rule is a
  convenience, not strong authentication.
- **BadUSB devices** that only pretend to be a keyboard are allowed in every mode, because
  keyboards must keep working.
