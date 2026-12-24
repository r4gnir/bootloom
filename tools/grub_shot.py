#!/usr/bin/env python3
"""Boot a REAL GRUB (BIOS, in QEMU) with a theme and save a screenshot as PNG.

Dev/test tool only. Needs: grub-common grub-pc-bin xorriso mtools qemu-system-x86.

  grub_shot.py THEME_DIR OUT.png [--res 1920x1080] [--keys down,down] [--after-enter SECS]
                [--entries ubuntu,windows,...] [--wait 6] [--name bootloom]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from bootloom.qemu_preview import QemuPreviewError, render_qemu_shot  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("theme_dir")
    ap.add_argument("out")
    ap.add_argument("--res", default="1920x1080")
    ap.add_argument("--keys", default="")
    ap.add_argument("--after-enter", type=float, default=0, help="press Enter, wait N s, then shoot")
    ap.add_argument("--wait", type=float, default=7)
    ap.add_argument("--name", default="bootloom")
    ap.add_argument("--extra", default="", help="extra grub.cfg text (e.g. Restart/Shutdown entries)")
    ap.add_argument("--no-font-load", action="store_true", help="skip the explicit loadfont lines")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--no-console-bg", action="store_true", help="do not emit background_image (reproduces the black box)")
    a = ap.parse_args()
    try:
        render_qemu_shot(
            a.theme_dir, a.out, res=a.res, keys=a.keys, after_enter=a.after_enter,
            wait=a.wait, name=a.name, extra=a.extra, no_font_load=a.no_font_load,
            no_console_bg=a.no_console_bg, keep=a.keep,
        )
    except QemuPreviewError as e:
        sys.exit(str(e))
    print("saved", a.out)


if __name__ == "__main__":
    main()
