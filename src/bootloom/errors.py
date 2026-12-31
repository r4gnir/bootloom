"""Unified error classification and actionable hints for CLI, Studio, and get.py."""
import errno
import subprocess


def describe_error(exc, *, field=None):
    """Return (message, hint, http_status, field_name) for any handled exception."""
    err_field = field if field is not None else getattr(exc, "field", None)
    status = 400
    hint = ""
    msg = str(exc) or type(exc).__name__

    if isinstance(exc, PermissionError):
        status = 403
        msg = str(exc) or "Permission denied."
        hint = "Check directory/file permissions, or run the terminal command with sudo."
    elif isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, errno.EDQUOT):
        status = 507
        hint = "Check free disk space in /tmp, your checkout, and /boot before retrying."
    elif isinstance(exc, OSError) and exc.errno == errno.EROFS:
        status = 400
        hint = "The target filesystem is mounted read-only. Check mount options and filesystem health."
    elif isinstance(exc, OSError) and exc.errno == errno.EADDRINUSE:
        status = 409
        hint = "That port is already in use. Omit --port to pick a free port automatically, or choose another port."
    elif isinstance(exc, FileNotFoundError):
        status = 404
        if exc.filename and "/" not in str(exc.filename):
            hint = f"Install missing command '{exc.filename}' with your distribution's package manager and check PATH."
        else:
            hint = "Check that the file path exists, or run `./bootloom init --defaults` to create theme.conf."
    elif isinstance(exc, UnicodeDecodeError):
        status = 400
        msg = f"Non-UTF-8 text encountered: {exc}"
        hint = "Save the configuration file as UTF-8 (remove stray binary or legacy-encoding bytes) and retry."
    elif isinstance(exc, subprocess.CalledProcessError):
        status = 500
        cmd = exc.cmd if isinstance(exc.cmd, (list, tuple)) else [str(exc.cmd)]
        head = cmd[0] if cmd else ""
        if list(cmd[:2]) == ["sudo", "-v"]:
            msg = "sudo authentication failed."
            hint = "Verify your account can run sudo (`sudo -v`) and retry."
        elif "mkfont" in head:
            hint = "Install GRUB font tools (Debian/Ubuntu: grub-common, Arch: grub freetype2, Fedora: grub2-tools)."
        elif "script-check" in head:
            hint = "Fix the reported GRUB syntax error in /etc/default/grub or /etc/grub.d before retrying."
        elif "mkconfig" in head:
            hint = "Check the GRUB generator error above and verify /boot is mounted before retrying."
        else:
            hint = "Inspect the command output above before retrying."
    elif isinstance(exc, EOFError):
        status = 400
        msg = "Input ended before confirmation."
        hint = "Run the command in an interactive terminal or append --dry-run (or --yes where appropriate)."
    elif type(exc).__name__ == "GrubConflict":
        status = 409
        hint = "Resolve the conflicting GRUB integration described above, then re-run Review or dry-run."
    elif type(exc).__name__ == "InstallError":
        status = 400
        if "Pending" in msg or "Rollback incomplete" in msg:
            hint = "Stop before rebooting. Run `./bootloom doctor` and see docs/BOOTLOADERS.md."
        elif "sudo" in msg.lower() or "protected" in msg.lower():
            hint = "Run the terminal command with sudo to inspect protected boot files."
        else:
            hint = "Check your bootloader setup (`./bootloom detect` and `./bootloom doctor`) before rebooting."
    elif type(exc).__name__ == "ConfigError":
        status = 400
        if err_field == "title":
            hint = "Use up to 14 characters: letters (A-Z, a-z), digits (0-9), spaces, and - _ . :"
        else:
            hint = "Fix the highlighted setting in theme.conf or Studio and retry."
    elif type(exc).__name__ in ("WallpaperError", "IconPackError", "BundleError"):
        status = 400
        if "rate limit" in msg.lower():
            hint = "GitHub is rate limiting requests. Wait a few minutes and retry."
    elif type(exc).__name__ == "UnsupportedBootloaderError":
        status = 400
        hint = "Run `./bootloom detect` to see which bootloader is active. Unsupported loaders are left untouched."

    return msg, hint, status, err_field
