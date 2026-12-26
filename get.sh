#!/bin/sh
# Legacy Python installer for existing setups. New installs use the release URL in themes/README.md.
# Keep the call last so an incomplete script cannot start an installation.
bootloom_start() {
    if ! command -v python3 >/dev/null 2>&1 || ! python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 9))'; then
        echo "Bootloom: Python 3.9 or newer is required. The python3 command is missing, too old or cannot run." >&2
        echo "Install or upgrade Python and check python3 --version before retrying." >&2
        echo "Debian/Ubuntu: sudo apt install python3" >&2
        echo "Arch: sudo pacman -S python" >&2
        echo "Fedora: sudo dnf install python3" >&2
        return 1
    fi
    if ! command -v curl >/dev/null 2>&1; then
        echo "Bootloom: curl is missing. Install curl with your distribution's package manager and retry." >&2
        return 1
    fi
    if ! program=$(curl -fsS --connect-timeout 15 --max-time 60 --retry 2 https://raw.githubusercontent.com/r4gnir/bootloom/main/get.py) ||
       [ -z "$program" ]; then
        echo "Bootloom: could not download the installer. Check your connection and access to raw.githubusercontent.com, then retry." >&2
        return 1
    fi
    printf '%s\n' "$program" | python3 -I - "$@"
}

bootloom_start "$@"
