#!/usr/bin/env python3
"""Render the GRUB gallery ahead of time. Never publish or edit the checkout."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from bootloom import artwork, build, bundles, github, installer, output, pngio

SIZES = {"720p": (1280, 720), "1080p": (1920, 1080), "1440p": (2560, 1440), "4k": (3840, 2160)}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def notices(slug):
    """Provide the license and source notices for the faces and logos actually used."""
    folder = ROOT / "installer"
    design = json.loads((folder / "themes" / (slug + ".json")).read_text())
    files = set(design["files"])
    if design["icons"]:
        files.update(json.loads((folder / "icons" / (design["icons"] + ".json")).read_text()))
    return sorted({"LICENSE", "artwork/LICENSE", "THIRD_PARTY.md",
                   *(p for p in files if p.endswith(("/LICENSE", "/SOURCE.txt")))})


def render(job):
    destination, slug, size = job
    name = f"{slug}-{size}.tar.gz"
    width, height = SIZES[size]
    github.verify_wallpaper(slug, artwork.image(slug).read_bytes())
    cfg = replace(bundles.grub_theme(slug), resolution=f"{width}x{height}")
    with TemporaryDirectory(dir=destination) as tmp:
        work = Path(tmp)
        theme = work / "theme"
        result = build.build_grub(cfg, theme, root=tmp, release_fonts=True, compress_level=5, log=lambda *_: None)
        warnings = [w for w in result.warnings if "scaled/cropped" not in w]
        if warnings or pngio.png_size(theme / "background.png") != (width, height):
            raise ValueError(f"Check {name}: {warnings}")
        output.inspect_output(theme)
        # A stock GRUB menu needs only this shell snippet. No Python patcher or kernel hook.
        script = installer.grub_d_script(resolution=(width, height), power_entries=False)
        (work / "41_bootloom").write_text(script, encoding="utf-8")
        for file in notices(slug):
            target = work / "notices" / file
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes((ROOT / file).read_bytes())
        tag = github.GRUB_RELEASE.rsplit("/", 1)[1]
        (work / "notices/SOURCES.txt").write_text(
            "Bootloom GRUB theme " + slug + " at " + size + "\n"
            "Fonts subset and renamed for GRUB PF2. Icons resized for this menu.\n"
            "Source, original artwork, icon sources and build instructions:\n"
            f"https://github.com/r4gnir/bootloom/tree/{tag}/iconpacks/sources\n"
            f"https://github.com/r4gnir/bootloom/tree/{tag}/tools\n"
            f"https://github.com/r4gnir/bootloom/tree/{tag}/fonts\n", encoding="utf-8")
        files = sorted(p for p in work.rglob("*") if p.is_file())
        sums = work / "FILES.sha256"
        sums.write_text("".join(f"{digest(p)}  {p.relative_to(work)}\n" for p in files), encoding="utf-8")
        staged = work / name
        with staged.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb",
                                                     compresslevel=3, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as archive:
                for path in [sums, *files]:
                    info = tarfile.TarInfo(path.relative_to(work).as_posix())
                    info.size = path.stat().st_size
                    with path.open("rb") as stream:
                        archive.addfile(info, stream)
        staged.replace(destination / name)
    print(f"Built {name}", flush=True)
    return name


def write_index(destination, names):
    data = "".join(f"{digest(destination / name)}  {name}\n" for name in sorted(names))
    (destination / "SHA256SUMS").write_text(data, encoding="ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build/grub-release")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--sizes", nargs="+", choices=SIZES, default=list(SIZES))
    parser.add_argument("--themes", nargs="+")
    args = parser.parse_args()
    slugs = sorted(p.parent.name for p in bundles.repo_themes_dir().glob("*/appearance.conf"))
    if args.themes and not set(args.themes).issubset(slugs):
        parser.error("Select a built-in GRUB theme")
    args.out.mkdir(exist_ok=True, parents=True)
    jobs = [(args.out, slug, size) for size in dict.fromkeys(args.sizes)
            for slug in dict.fromkeys(args.themes or slugs)]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        names = list(pool.map(render, jobs))
    write_index(args.out, names)


if __name__ == "__main__":
    main()
