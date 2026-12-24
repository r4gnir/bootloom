"""Render offline GRUB design review sheets in build/inspection using shipped artwork or the procedural fallback."""
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from bootloom import build, bundles, distro, iconpacks, pngio, preview

EXAMPLES = (
    ("editorial", "outline", "stripe", "solid"),
    ("rail", "glass", "pill", "glass"),
    ("dashboard", "brand", "outline", "solid"),
    ("cinematic", "tinted", "underline", "frosted"),
    ("blueprint", "candy", "bracket", "solid"),
    ("showcase", "filled", "gradient", "glass"),
)


def review(dest):
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {
            "HOME": home, "XDG_DATA_HOME": home, "XDG_CACHE_HOME": home}), \
            patch.object(distro, "read_os_release", return_value="ID=ubuntu"):
        start = bundles.initial_design(home)
        w, h, wall = pngio.read_png(build.collect_wallpapers(start)[0])
        sample = Path(home) / "wall.png"
        pngio.write_png(sample, 1280, 720, pngio.resize_cover(w, h, wall, 1280, 720))
        canvas = [bytearray(1280 * 4) for _ in range(1080)]
        for i, (name, style, selection, surface) in enumerate(EXAMPLES):
            cfg = replace(start, wallpaper=str(sample), layout=name, icon_style=style, icon_pack="builtin",
                          selection=selection, resolution="1280x720", progress_style="pill-text", title=name.title(),
                          panel_style=surface, dividers=False, panel_border=0, panel_radius=24 if name != "blueprint" else 0,
                          footer="Enter to boot    E to edit", min_opacity=84)
            built = build.build_grub(cfg, Path(home) / name, want_rows=True, only_icons={c for _, c in preview.SAMPLE},
                                     log=lambda *_: None, compress_level=1)
            path = dest / (name + ".png")
            preview.render(built, cfg, path, compress_level=1)
            w, h, rows = pngio.read_png(path)
            preview._over(canvas, (i % 2)*640, (i // 2)*360, pngio.resize_cover(w, h, rows, 640, 360), 640, 360, 1280, 1080)
            print(name, built.warnings, flush=True)
        pngio.write_png(dest / "menus.png", 1280, 1080, canvas)
        font = built.pf2["main"]
        classes = ("ubuntu", "arch", "debian", "fedora", "linuxmint", "manjaro", "windows", "macos", "submenu", "efi", "restart", "shutdown")
        width, height = 1030, len(iconpacks.LOGO_STYLES)*76 + 20
        canvas = [bytearray(bytes((22, 24, 35, 255))*width) for _ in range(height)]
        for i, (style, (label, _)) in enumerate(iconpacks.LOGO_STYLES.items()):
            y = 10 + i*76
            preview._text(canvas, font, label, 26, y + 44, (236, 239, 247), width, height)
            for j, cls in enumerate(classes):
                tile = Path(home) / "logo.png"
                tile.write_bytes(iconpacks.pack_icon_bytes("builtin", cls, icon_style=style, tile=46))
                w, h, data = pngio.read_png(tile)
                preview._over(canvas, 173 + 70*j, y + 15, data, w, h, width, height)
        pngio.write_png(dest / "logos.png", width, height, canvas)


if __name__ == "__main__":
    review(ROOT / "build/inspection")
