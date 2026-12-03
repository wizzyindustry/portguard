# Security policy

PortGuard changes security-relevant system settings and ships a program that runs with
administrator/root rights, so we take reports seriously.

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Report privately through GitHub: open the repository's **Security** tab → **Report a
vulnerability** (GitHub private vulnerability reporting). Include:

- the PortGuard version and your OS (version, distribution),
- what an attacker can do and what access they need first (normal user? physical access?),
- steps to reproduce, or a proof of concept.

You will get an acknowledgement within **7 days**. We aim to release a fix within **30
days** for serious issues, and we will credit you in the release notes unless you prefer
otherwise.

## Supported versions

Only the latest release receives security fixes.

## What counts as a vulnerability

In scope, for example:

- A normal (non-administrator) user can make the privileged helper do something other than
  its fixed verbs, run commands, write arbitrary files, or read `auth.json`.
- Bypassing the PortGuard password or the 5-attempt lockout **without** administrator rights.
- PortGuard failing to restore original settings on unlock/uninstall, or locking out
  keyboards/mice in the default mode.
- Any network access other than the opt-in update check.

Out of scope (documented limitations, see [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md#limits-what-portguard-cannot-do)):

- An administrator/root user undoing the lock. They control the OS by definition.
- Central Group Policy / Intune overriding local settings.
- Booting another OS from USB (BIOS/UEFI setting).
- Malicious hardware spoofing a keyboard (BadUSB) or a trusted drive's serial number.

## Security design in short

- The GUI runs as the normal user. Only `portguard-helper` runs elevated, through UAC or
  polkit (`org.portguard.manage`, `auth_admin`).
- The helper accepts a fixed set of verbs. Every argument must fully match a strict
  regular expression. It never uses a shell.
- Passwords travel over stdin or a one-time HMAC-authenticated named pipe, never in argv.
- Only an Argon2id hash is stored, in a file readable only by administrators/root.
- PortGuard's data folder is owned by Administrators/root and is not writable by users.
