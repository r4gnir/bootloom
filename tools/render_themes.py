"""Refresh GRUB gallery covers and palette metadata from the shipped appearances."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from bootloom import build, bundles, colors, preview


def render(folder):
    manifest = folder / "manifest.json"
    meta = bundles.parse_theme_manifest(manifest.read_text(encoding="utf-8"))
    cfg = replace(bundles.grub_theme(folder.name), resolution="1280x720")
    entries = [("Arch Linux", "arch"), ("Ubuntu", "ubuntu"), ("Windows Boot Manager", "windows"),
               ("Advanced options for Ubuntu", "submenu"), ("UEFI Firmware Settings", "efi"),
               ("Restart", "restart")]
    with tempfile.TemporaryDirectory() as tmp:
        res = build.build_grub(cfg, Path(tmp) / "grub", root=tmp, want_rows=True,
                               only_icons={icon for _, icon in entries}, compress_level=1, log=lambda *_: None)
        warnings = [msg for msg in res.warnings if "scaled/cropped" not in msg]
        if warnings:
            raise ValueError(f"{folder.name} {warnings}")
        preview.render_grub(res, cfg, folder / "preview.png", entries=entries)
        pal = res.palettes[0]
        meta["preview_mode"] = pal.mode
        meta["preview_opacity"] = round(pal.alpha * 100)
        meta["swatches"] = dict(panel=colors.hexs(pal.panel), text=colors.hexs(pal.text),
                                dim=colors.hexs(pal.dim), accent=colors.hexs(pal.accent),
                                sel=colors.hexs(pal.sel_fill))
    manifest.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(folder.name, pal.mode, cfg.min_opacity, "->", meta["preview_opacity"], meta["swatches"]["accent"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("themes", nargs="*", help="folder names (defaults to the full collection)")
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    folders = sorted(p.parent for p in bundles.repo_themes_dir().glob("*/appearance.conf"))
    if args.themes:
        folders = [p for p in folders if p.name in args.themes]
        if set(args.themes) - {p.name for p in folders}:
            parser.error("unknown theme")
    if args.jobs == 1:
        for folder in folders:
            render(folder)
    else:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            list(pool.map(render, folders))
