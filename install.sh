#!/bin/sh
# Thin wrapper so `./install.sh` keeps working. All logic lives in the Python package.
# Examples:  ./install.sh                 (asks questions, then installs)
#            ./install.sh --dry-run       (shows every change, modifies nothing)
#            ./install.sh --wallpaper ~/Pictures/new.png
here="$(cd "$(dirname "$0")" && pwd)"
command -v python3 >/dev/null 2>&1 || { echo "python3 is required (install it with your package manager)"; exit 1; }
cd "$here" && exec python3 "$here/bootloom" install "$@"
