#!/usr/bin/env python3
"""Assemble a GRUB release or local launcher with embedded package checksums."""
import argparse
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_grub_release import SIZES, digest
from bootloom.github import GRUB_RELEASE


def assemble(directory, source_url, names):
    return assemble_pinned(source_url, package_hashes(directory, names))


def package_hashes(directory, names):
    checksums = []
    for name in sorted(names):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*-(?:720p|1080p|1440p|4k)\.tar\.gz", name):
            raise ValueError(f"Unexpected package name: {name}")
        checksums.append(f"{digest(directory / name)}  {name}")
    return checksums


def assemble_pinned(source_url, checksums):
    if not re.fullmatch(r"(?:https://|http://127\.0\.0\.1:\d+/|file:///)[a-zA-Z0-9_.~%:/-]+", source_url):
        raise ValueError("Use an HTTPS URL, localhost test server or local package directory")
    if not checksums:
        raise ValueError("No packages to distribute")
    for line in checksums:
        if not re.fullmatch(r"[0-9a-f]{64}  [a-z0-9][a-z0-9-]*-(?:720p|1080p|1440p|4k)\.tar\.gz", line):
            raise ValueError(f"Unexpected package checksum: {line}")
    launcher = (ROOT / "packaging/get.sh.in").read_text(encoding="utf-8")
    body = (ROOT / "packaging/apply-grub.sh").read_text(encoding="utf-8")
    modes = []
    auto = []
    for key, (width, height) in SIZES.items():
        extra = "2k|" if key == "1440p" else ""
        mode = f"{width}x{height}"
        modes.append(f"            {extra}{key}|{mode}) size={key}; mode={mode} ;;")
        auto.insert(0, f' [ "$w" -ge {width} ] && [ "$h" -ge {height} ]; then echo {key}')
    choose = "\n".join("        " + ("elif" if n else "if") + test for n, test in enumerate(auto))
    for part in ("guard", "recovery"):
        code = (ROOT / f"packaging/{part}.sh").read_text(encoding="utf-8")
        body = body.replace(f"@{part.upper()}@", code.rstrip())
    return (launcher.replace("@AUTOSIZE@", choose).replace("@MODES@", "\n".join(modes))
            .replace("@CHECKSUMS@", "\n".join(checksums))
            .replace("@SOURCE_URL@", source_url.rstrip("/")).replace("@APPLY@", body.rstrip()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=ROOT / "build/grub-release")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--base-url", help="Defaults to a file:// URL for this directory")
    source.add_argument("--github", action="store_const", const=GRUB_RELEASE, dest="base_url",
                        help="Embed the GitHub release URL used by the gallery")
    parser.add_argument("--output", type=Path, help="Defaults to get.sh in the package directory")
    parser.add_argument("--sizes", nargs="+", choices=SIZES, default=list(SIZES))
    args = parser.parse_args()
    slugs = sorted(p.parent.name for p in (ROOT / "themes").glob("*/appearance.conf"))
    names = [f"{slug}-{size}.tar.gz" for slug in slugs for size in dict.fromkeys(args.sizes)]
    script = assemble(args.dir, args.base_url or args.dir.resolve().as_uri(), names)
    target = args.output or args.dir / "get.sh"
    target.write_text(script, encoding="utf-8")
    target.chmod(0o755)
    print(f"{target}: {len(names)} packages pinned")


if __name__ == "__main__":
    main()
