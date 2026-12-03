"""Plain-language, translatable text for codes coming from the backends/helper.

Every string is written as a literal `Q.translate("Messages", "...")` call:
that is the form Qt's lupdate recognises when it collects strings to translate.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QCoreApplication as Q


def state_headline(state: str) -> str:
    return {
        "unlocked": Q.translate("Messages", "USB storage is UNLOCKED"),
        "storage_locked": Q.translate("Messages", "USB storage is LOCKED"),
        "read_only": Q.translate("Messages", "USB storage is READ-ONLY"),
        "all_locked": Q.translate("Messages", "USB devices are LOCKED"),
    }.get(state, state)


def state_explanation(state: str) -> str:
    return {
        "unlocked": Q.translate("Messages", "Flash drives and external disks work normally."),
        "storage_locked": Q.translate(
            "Messages",
            "Flash drives, external disks and phones in storage mode are blocked. Keyboards, "
            "mice, webcams, audio, printers and charging keep working."),
        "read_only": Q.translate(
            "Messages",
            "Files on flash drives and external disks can be opened, but nothing can be "
            "copied onto them."),
        "all_locked": Q.translate(
            "Messages",
            "Only keyboards, mice, hubs and devices that were connected when you locked keep "
            "working. Everything else is blocked."),
    }.get(state, "")


def action_error(action: str, response: dict[str, Any]) -> str:
    """Turn a helper error response into a sentence for a non-technical user."""
    code = response.get("error", "internal")
    verb = {
        "lock": Q.translate("Messages", "lock USB storage"),
        "unlock": Q.translate("Messages", "unlock USB storage"),
        "readonly-on": Q.translate("Messages", "turn on read-only mode"),
        "readonly-off": Q.translate("Messages", "turn off read-only mode"),
        "allow": Q.translate("Messages", "trust this drive"),
        "disallow": Q.translate("Messages", "remove this trusted drive"),
        "restore": Q.translate("Messages", "restore the original settings"),
        "set-password": Q.translate("Messages", "save the password"),
        "reset-password": Q.translate("Messages", "reset the password"),
        "install-usbguard": Q.translate("Messages", "install USBGuard"),
        "status": Q.translate("Messages", "update the saved state"),
    }.get(action, action)
    if code == "permission_denied":
        return Q.translate(
            "Messages",
            "Could not {0} because PortGuard was not given administrator permission. "
            "Click the button again and approve the prompt.").format(verb)
    if code == "auth_failed":
        left = response.get("attempts_left")
        msg = Q.translate("Messages", "Wrong PortGuard password.")
        if isinstance(left, int):
            msg += " " + Q.translate(
                "Messages", "{0} attempts left before a 60-second wait.").format(left)
        return msg
    if code == "locked_out":
        return Q.translate(
            "Messages", "Too many wrong passwords. Please wait {0} seconds and try again."
        ).format(response.get("retry_after", 60))
    if code == "busy":
        return Q.translate(
            "Messages", "A USB drive is still in use. Safely eject all drives, then try again.")
    if code == "unsafe":
        return Q.translate(
            "Messages",
            "PortGuard refused to lock because this computer is running from a USB disk. "
            "Locking would stop the computer from working.")
    if code == "unsupported":
        reason = response.get("reason", "")
        if reason in ("needs_usbguard", "usb_storage_builtin"):
            return Q.translate(
                "Messages", "This needs USBGuard. Open Settings and click \"Install USBGuard\".")
        if reason == "linux_only":
            return Q.translate(
                "Messages", "This feature is only available on Linux in this version.")
        return Q.translate("Messages", "This feature is not available on this computer.")
    if code == "invalid_argument":
        if response.get("reason") == "too_short":
            return Q.translate("Messages", "The password must have at least 6 characters.")
        return Q.translate("Messages", "PortGuard received an invalid request.")
    if code == "no_pkexec":
        return Q.translate(
            "Messages",
            "PortGuard needs \"pkexec\" (polkit) to ask for administrator permission. "
            "Please install the polkit package.")
    return Q.translate("Messages", "Could not {0}. Technical details: {1}").format(
        verb, response.get("message") or code)


def warning_text(code: str) -> str:
    return {
        "domain_joined": Q.translate(
            "Messages",
            "This computer is managed by an organisation (domain). Its central policy may "
            "override PortGuard."),
        "mdm_enrolled": Q.translate(
            "Messages",
            "This computer is enrolled in device management (e.g. Intune). Central policy "
            "may override PortGuard."),
        "preexisting_policy": Q.translate(
            "Messages",
            "A USB storage block was already set before PortGuard (for example by IT). "
            "PortGuard keeps that original setting when unlocking."),
        "replug_required": Q.translate(
            "Messages",
            "Unplug and reconnect any USB drive for the change to take effect. In rare cases "
            "a restart is needed."),
        "drives_in_use": Q.translate(
            "Messages",
            "A USB drive is still in use, so it keeps working until it is removed. Safely "
            "eject it and click Lock again."),
        "partial": Q.translate(
            "Messages", "The lock is only partly applied. Click Lock again to repair it."),
        "usbguard_ipc_acl": Q.translate(
            "Messages",
            "USBGuard has extra access rules in /etc/usbguard/IPCAccessControl.d that may "
            "let other users change the policy."),
        "state_unreadable": Q.translate(
            "Messages", "PortGuard's saved settings file could not be read."),
        "read_only_best_effort": Q.translate(
            "Messages",
            "Read-only mode on Linux is best effort. Some programs may still be able to "
            "write."),
    }.get(code, code)


def mechanism_text(name: str, fallback: str) -> str:
    return {
        "registry.deny_all": Q.translate("Messages", "Removable storage policy: deny all access"),
        "service.usbstor": Q.translate("Messages", "USB storage driver (USBSTOR) disabled"),
        "service.uaspstor": Q.translate(
            "Messages", "USB Attached SCSI driver (UASPStor) disabled"),
        "registry.deny_write": Q.translate("Messages", "Removable disks policy: deny writing"),
        "usbguard.rules": Q.translate("Messages", "USBGuard rules written by PortGuard"),
        "usbguard.service": Q.translate("Messages", "USBGuard service running"),
        "modprobe.blacklist": Q.translate("Messages", "USB storage kernel modules blocked"),
        "kernel.usb_storage_unloaded": Q.translate(
            "Messages", "USB storage kernel module not loaded"),
        "udev.readonly": Q.translate("Messages", "udev rule making USB disks read-only"),
    }.get(name, fallback)


def category_text(cat: str) -> str:
    return {
        "storage": Q.translate("Messages", "Storage"),
        "phone": Q.translate("Messages", "Phone"),
        "input": Q.translate("Messages", "Keyboard / mouse"),
        "hub": Q.translate("Messages", "Hub"),
        "audio": Q.translate("Messages", "Audio"),
        "camera": Q.translate("Messages", "Camera"),
        "printer": Q.translate("Messages", "Printer"),
        "network": Q.translate("Messages", "Network"),
        "bluetooth": Q.translate("Messages", "Bluetooth"),
        "serial": Q.translate("Messages", "Serial port"),
        "other": Q.translate("Messages", "Other"),
    }.get(cat, cat)


def event_text(event: str) -> str:
    return {
        "lock": Q.translate("Messages", "Locked"),
        "unlock": Q.translate("Messages", "Unlocked"),
        "readonly_on": Q.translate("Messages", "Read-only mode on"),
        "readonly_off": Q.translate("Messages", "Read-only mode off"),
        "allow": Q.translate("Messages", "Drive trusted"),
        "disallow": Q.translate("Messages", "Drive no longer trusted"),
        "restore": Q.translate("Messages", "Original settings restored"),
        "auth_failed": Q.translate("Messages", "Wrong password"),
        "auth_lockout": Q.translate("Messages", "Locked out after wrong passwords"),
        "password_set": Q.translate("Messages", "Password set"),
        "password_reset": Q.translate("Messages", "Password reset by admin"),
        "blocked_device": Q.translate("Messages", "Blocked device plugged in"),
        "error": Q.translate("Messages", "Error"),
        "accept": Q.translate("Messages", "Current state accepted"),
        "install_usbguard": Q.translate("Messages", "USBGuard installed"),
    }.get(event, event)
