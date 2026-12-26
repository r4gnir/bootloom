#!/usr/bin/env python3
"""Build checksum lists for the files each public GRUB install needs."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from bootloom import artwork, bundles, fonts, iconpacks, icons


def checksums(paths):
    result = {}
    for path in sorted(set(paths)):
        if path.resolve() != path:
            raise ValueError(f"Unexpected link: {path}")
        result[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def with_notices(paths):
    for folder in {p.parent for p in paths}:
        paths.update([folder / "LICENSE", folder / "SOURCE.txt"])
    return checksums(paths)


def icon_files(pack):
    """Use the renderer's exact logo choices, including cross-pack fallbacks."""
    stems = iconpacks._pack_stem_map(iconpacks.REPO_ICONPACKS_DIR / pack)
    paths = set(stems.values())
    for name in icons.menu_icon_names(stems):
        match = iconpacks.logo_for(stems, name)
        if match:
            paths.add(match)
    return with_notices(paths)


def theme_files(slug):
    cfg = bundles.grub_theme(slug)
    folder = ROOT / "themes" / slug
    title = cfg.title_font or cfg.font
    faces = {fonts.face_path(cfg.font), fonts.face_path(title, bold=True) or fonts.face_path(title)}
    files = with_notices(faces)
    files.update(checksums([folder / "manifest.json", folder / "appearance.conf", artwork.image(slug)]))
    pack = None
    if cfg.icon_style != "none" or cfg.layout == "split":
        pack = iconpacks.style_pack(cfg.icon_pack, cfg.icon_style)
    return {"files": files, "icons": pack}


def indexes():
    runtime = [ROOT / name for name in ("helpers/bootloom-patch", "LICENSE", "THIRD_PARTY.md",
                                       "artwork/MANIFEST.tsv", "artwork/LICENSE",
                                       "fonts/MANIFEST.tsv", "iconpacks/MANIFEST.tsv")]
    excluded = {"__main__.py", "preview.py", "qemu_preview.py", "studio.py"}
    runtime.extend(p for p in (ROOT / "src/bootloom").rglob("*.py") if p.name not in excluded)
    yield "runtime.json", checksums(runtime)
    packs = set()
    for manifest in sorted((ROOT / "themes").glob("*/manifest.json")):
        slug = manifest.parent.name
        theme = theme_files(slug)
        yield f"themes/{slug}.json", theme
        if theme["icons"]:
            packs.add(theme["icons"])
    for pack in sorted(packs):
        yield f"icons/{pack}.json", icon_files(pack)


if __name__ == "__main__":
    for name, index in indexes():
        target = ROOT / "installer" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(index, sort_keys=True, indent=2) + "\n", encoding="utf-8")
