# Changelog

All notable changes to PortGuard are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-03

### Added

- README: step-by-step Windows install pictures from a real Windows 11 install, and a
  troubleshooting section for "Error 4551" (Smart App Control blocking the unsigned
  installer), also linked from the FAQ and Limitations.
- Manual test plan: Smart App Control check (A2b).
- New update window: shows "Checking…", then one clear result: new version available
  (with what's new and a **Download from GitHub** button), up to date, no internet
  connection (with **Try again**), or no public release found (with **Open releases page**).
- Optional automatic update notifications: "Check automatically and notify me when a new
  version is out" checks at most about once a day and shows a tray notification once per
  new version. Off by default, like all network access.

### Fixed

- Settings: the language drop-down is announced as "Language" by screen readers
  (it was announced as "General").
- "Check now" showed a raw "HTTP Error 404: Not Found" when GitHub had no public release
  (for example while the repository is private). It now explains what happened.
- README / test plan: correct `.rpm` file name (`portguard-x.y.z-1.x86_64.rpm`).

## [0.1.0] - 2026-12-03

First public version.

### Added

- Lock / unlock USB mass storage on Windows 10/11 and Linux, with keyboards, mice and other
  devices kept working.
- Windows: Removable Storage Access policy (`Deny_All`) plus disabled `USBSTOR`/`UASPStor`
  drivers. Read-only mode via `Deny_Write`. Warnings for domain-joined and MDM-enrolled PCs.
- Linux: USBGuard backend (storage lock, advanced "block all except keyboards/mice",
  trusted drives), kernel-module blacklist fallback, udev read-only mode, optional
  USBGuard installation.
- Exact restore of original settings on unlock, "Restore original settings" and uninstall.
- Refuses to lock when the operating system runs from a USB disk.
- Privileged helper with a fixed verb list and strict argument validation. UAC (Windows) /
  polkit `org.portguard.manage` (Linux).
- App password (Argon2id), 60-second lockout after 5 wrong attempts, admin recovery.
- PySide6 GUI: status, devices, activity log (CSV export), settings, first-lock explainer,
  startup reconcile, system tray, blocked-device notifications, start at sign-in.
- English and Kiswahili translations.
- Windows installer (Inno Setup), `.deb`, `.rpm` and AppImage, built and released by
  GitHub Actions with SHA-256 checksums.
- Documentation: README, HOW_IT_WORKS, manual test plan, contributing and security policy.

[Unreleased]: https://github.com/wizzyindustry/portguard/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/wizzyindustry/portguard/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/wizzyindustry/portguard/releases/tag/v0.1.0
