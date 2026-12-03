# Manual test plan

Run this checklist on **real machines** before every release. Automated tests cover the
logic with the OS layers mocked; only real hardware can show that drives are really
blocked and that keyboards really keep working.

**Test matrix:** Windows 10 22H2 · Windows 11 (latest) · Ubuntu 24.04 · Fedora (latest).
On Linux, run the whole list twice: **with USBGuard** installed and **without** it
(module fallback).

**You need:** a USB flash drive with a few files on it, a second flash drive (for the
trusted-drive test), a USB keyboard and a USB mouse (or a wireless receiver), and
optionally a USB webcam/headset and a phone.

Mark each line ✅ / ❌ and write the build version and OS at the top of your copy.

```
Version: ______   OS: ________________   USBGuard: yes / no   Tester: ______   Date: ______
```

## A. Install

| # | Step | Expected | Result |
|---|---|---|---|
| A1 | Download the installer from GitHub Releases and verify its SHA-256 against `SHA256SUMS.txt` | Checksums match | |
| A2 | Install (Windows: `PortGuard-Setup-x.y.z.exe`; Ubuntu: `sudo apt install ./portguard_x.y.z_amd64.deb`; Fedora: `sudo dnf install ./portguard-x.y.z-1.x86_64.rpm`) | Installs without errors; PortGuard appears in the Start menu / app grid | |
| A2b | Windows 11 with **Smart App Control on** (Windows Security → App & browser control → Smart App Control) | Note what happens. Unsigned builds show *Error 4551*; follow README → "If Windows blocks the installer" and record which step worked. Never switch Smart App Control off for the test | |
| A3 | Start PortGuard as a **normal user** | Window opens, status shows **UNLOCKED** with a green open-padlock icon. No admin prompt at start. | |
| A4 | AppImage only: `chmod +x` and run it | Same as A3 | |

## B. First run and password

| # | Step | Expected | Result |
|---|---|---|---|
| B1 | Click **Lock USB storage** | "Create your PortGuard password" dialog appears | |
| B2 | Enter a 3-character password | Dialog refuses: at least 6 characters | |
| B3 | Enter two different passwords | Dialog refuses: not the same | |
| B4 | Enter a valid password twice | Admin prompt (UAC / polkit) appears; after approving, the explainer screen appears | |
| B5 | Read the explainer | It lists what is blocked, what keeps working, how to undo, and the admin-bypass note | |
| B6 | Check the password file permissions (Windows: `icacls "%ProgramData%\PortGuard\auth.json"`; Linux: `ls -l /var/lib/portguard/auth.json`) | Only Administrators/SYSTEM (Windows) or root `-rw-------` (Linux) | |

## C. Lock (storage mode)

| # | Step | Expected | Result |
|---|---|---|---|
| C1 | Click **Lock now** in the explainer and approve the admin prompt | Status turns **LOCKED** (red, closed padlock) | |
| C2 | Decline the admin prompt instead (repeat C1 and click No/Cancel) | Plain message: "…was not given administrator permission. Click the button again and approve the prompt." State unchanged | |
| C3 | Plug in the flash drive | Drive does **not** appear in Explorer / Files. If notifications are on, a "USB device blocked" notification appears. Devices tab shows it as **Blocked** | |
| C4 | Type with the USB keyboard and move the USB mouse | **Both work** | |
| C5 | Webcam / headset / printer (if available) | Still work | |
| C6 | Phone on USB | Still charges. Windows: file transfer (MTP) is blocked. Linux fallback: MTP still works (documented limitation) | |
| C7 | Plug a drive in *before* locking, then lock | App asks to unplug/replug; after replugging the drive is blocked. Linux fallback: if the drive was mounted, the app says "still in use… eject it and click Lock again" | |
| C8 | Activity tab | Shows "Locked" with time and user, plus "Blocked device plugged in" | |
| C9 | Settings → Technical details on the Status tab | Windows: all three mechanisms ON. Linux: USBGuard rules + service ON, or blacklist + module not loaded ON | |

## D. Unlock

| # | Step | Expected | Result |
|---|---|---|---|
| D1 | Click **Unlock USB storage**, enter a wrong password | "Wrong PortGuard password. 4 attempts left…" and the dialog asks again | |
| D2 | Enter a wrong password 5 times in total | "Too many wrong passwords. Please wait 60 seconds" and even the correct password is refused | |
| D3 | After 60 s, enter the correct password and approve the admin prompt | Status turns **UNLOCKED** | |
| D4 | Replug the flash drive | Drive mounts and files open | |
| D5 | Keyboard and mouse | Still work | |

## E. Read-only mode

| # | Step | Expected | Result |
|---|---|---|---|
| E1 | Settings → choose **Read-only**, then click Lock | Status shows **READ-ONLY** (amber) | |
| E2 | Replug the flash drive, open a file | File opens | |
| E3 | Copy a file onto the drive / create a folder on it | Refused (Windows: "You need permission…"; Linux: "Read-only file system") | |
| E4 | Keyboard and mouse | Still work | |
| E5 | Unlock with the password, replug | Writing works again | |

## F. Advanced mode (Linux with USBGuard only)

| # | Step | Expected | Result |
|---|---|---|---|
| F1 | Windows / Linux without USBGuard: open Settings | Advanced option is disabled and its tooltip explains why | |
| F2 | Linux with USBGuard: choose **Advanced**, read the red warning, click Lock | Status shows **USB devices are LOCKED** | |
| F3 | Keyboard and mouse connected before locking | Still work | |
| F4 | Plug in a *different* keyboard or mouse | Works | |
| F5 | Plug in a webcam or headset that was not connected before | Blocked | |
| F6 | Switch the mode back to storage and click Lock | Asks for the password (it weakens the lock) | |

## G. Trusted drives

| # | Step | Expected | Result |
|---|---|---|---|
| G1 | Windows: Devices tab | Note says trusted drives are Linux-only in this version; button disabled | |
| G2 | Linux without USBGuard | Note says USBGuard is needed; Settings shows **Install USBGuard…** | |
| G3 | Click Install USBGuard, confirm, approve | USBGuard installs; status unchanged (still unlocked); USB still works | |
| G4 | Unlocked: select drive 1 in Devices, **Trust this drive**, give it a name, enter password | Drive 1 appears under Trusted drives | |
| G5 | Lock, then plug in drive 1 | **Drive 1 works** | |
| G6 | Plug in drive 2 | Blocked | |
| G7 | Remove drive 1 from trusted (password), replug it | Blocked | |

## H. Persistence and reconcile

| # | Step | Expected | Result |
|---|---|---|---|
| H1 | Lock, then **reboot** | Still locked after reboot: flash drive blocked, keyboard/mouse work | |
| H2 | Quit PortGuard from the tray, replug the drive | Still blocked (the lock lives in the OS, not the app) | |
| H3 | While locked, undo the lock by hand (see HOW_IT_WORKS "Undoing everything by hand"), then start PortGuard | "USB settings were changed" dialog shows *last set: LOCKED / now: UNLOCKED* | |
| H4 | Choose **Apply PortGuard's setting again** | Locked again | |
| H5 | Repeat H3, choose **Keep the current state**, enter password | Stays unlocked; no dialog on next start | |
| H6 | Windows: set only `USBSTOR\Start=4` by hand | Status shows LOCKED with "only partly applied" and a **Repair lock** button that fixes it | |

## I. Tray, settings, accessibility, language

| # | Step | Expected | Result |
|---|---|---|---|
| I1 | Close the window | It hides to the tray with a one-time hint | |
| I2 | Tray icon menu | Shows the current status; Lock/Unlock works from the menu | |
| I3 | Settings → Start when I sign in → sign out and in | PortGuard starts in the tray | |
| I4 | Use only the keyboard (Tab, Space, Enter, arrow keys) | Every button, tab and dialog can be reached and used | |
| I5 | Switch the OS to dark mode | App follows; all text is readable | |
| I6 | Settings → Language → Kiswahili, restart | UI is in Kiswahili | |
| I7 | Activity → Export to CSV | CSV opens in a spreadsheet with time/event/user columns | |
| I8 | Settings → Check for updates **off** (default): watch the network (Resource Monitor / `ss -tp`) | PortGuard makes **no** network connections | |
| I9 | Turn update checks on, click **Check now** | Update window opens: "A new version is available" (with what's new and **Download from GitHub**) or "You're up to date". While the repository is private: "No release information found" with **Open releases page**. Never a raw "HTTP Error" | |
| I9b | Disconnect from the internet (Wi-Fi off), click **Check now** | "No internet connection" with **Try again**; after reconnecting, Try again works | |
| I9c | Tick **Check automatically and notify me**, set `last_update_check` to 0 (or wait a day) with an older version installed | Within a minute a tray notification "PortGuard x.y.z is available"; clicking it opens the update window. It is not shown again for the same version | |

## J. Password recovery and restore

| # | Step | Expected | Result |
|---|---|---|---|
| J1 | Settings → Change password (correct current one) | Changed; the new one unlocks | |
| J2 | Settings → Forgot password (administrator) → new password → approve admin prompt | Password reset; "Password reset by admin" appears in Activity | |
| J3 | Settings → Restore original settings (password) | Everything back to pre-PortGuard state; trusted drives cleared | |

## K. Uninstall restores everything

Before installing PortGuard (step A), record the original state:

- Windows (admin cmd): `reg query "HKLM\SYSTEM\CurrentControlSet\Services\USBSTOR" /v Start`,
  the same for `UASPStor`, and `reg query "HKLM\SOFTWARE\Policies\Microsoft\Windows\RemovableStorageDevices"`
- Linux: `ls /etc/modprobe.d /etc/udev/rules.d`, `sha256sum /etc/usbguard/*.conf`,
  `systemctl is-enabled usbguard; systemctl is-active usbguard`

| # | Step | Expected | Result |
|---|---|---|---|
| K1 | Lock (and on Linux trust a drive), then uninstall (Windows: Settings → Apps; Linux: `sudo apt remove portguard` / `sudo dnf remove portguard`) | Uninstall finishes without errors | |
| K2 | Compare with the recorded original state | **Identical**: values, files, checksums and service state | |
| K3 | Data folder | `%ProgramData%\PortGuard` / `/var/lib/portguard` is gone | |
| K4 | Flash drive, keyboard, mouse | All work | |
| K5 | Package upgrade (install the next version over this one while locked) | Stays locked; nothing restored on upgrade | |

## L. Safety

| # | Step | Expected | Result |
|---|---|---|---|
| L1 | Boot Windows To Go / a live-USB Linux installed on a USB disk and try to lock | Refused with "this computer is running from a USB disk" | |
| L2 | Domain-joined or Intune-enrolled Windows PC | Warning about central policy | |
| L3 | Run `portguard-helper unlock` as a normal user from a terminal | Refused: must run as Administrator/root | |
| L4 | Run `portguard-helper allow "0781:5567;reboot"` as admin | Refused: invalid argument | |
