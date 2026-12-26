#!/usr/bin/env python3
"""Pin the release assets, launcher and gallery examples from a complete local build."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from assemble_grub_installer import ROOT, SIZES, assemble_pinned, package_hashes
from bootloom import github


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, required=True, help="Directory of completed release packages")
    args = parser.parse_args()
    version = github.GRUB_RELEASE.rsplit("/", 1)[1]
    output = ROOT / "build" / version
    slugs = sorted(p.parent.name for p in (ROOT / "themes").glob("*/appearance.conf"))
    names = [f"{slug}-{size}.tar.gz" for slug in slugs for size in SIZES]
    hashes = package_hashes(args.dir, names)
    manifest = "\n".join(hashes) + "\n"
    if manifest != (args.dir / "SHA256SUMS").read_text(encoding="ascii"):
        parser.error("Package digests differ from the full build index. Check the build directory.")
    script = assemble_pinned(github.GRUB_RELEASE, hashes).encode()
    digest = sha256(script).hexdigest()
    previous = github.LAUNCHER_SHA256
    github.LAUNCHER_SHA256 = digest
    command = re.compile(r"^sh -c .+? bootloom ([a-z0-9-]+)( .*)?$", re.M)
    updated = {}
    for name in ("themes/README.md", "docs/CLI.md", "README.md"):
        path = ROOT / name
        doc = path.read_text(encoding="utf-8")
        if name == "themes/README.md" and sorted(m[1] for m in command.finditer(doc)) != slugs:
            parser.error("The gallery must have one command per theme")
        doc = command.sub(lambda m: github.install_command(m[1]) + (m[2] or ""), doc)
        updated[path] = doc.replace(previous, digest)
    studio = ROOT / "src/bootloom/studio.js"
    js = studio.read_text(encoding="utf-8")
    start = js.index("  return ", js.index("function githubThemeCommand("))
    prefix = github.install_command(slugs[0]).removesuffix(slugs[0])
    updated[studio] = js[:start] + "  return " + json.dumps(prefix) + " + item.slug;" + js[js.index("\n", start):]
    module = ROOT / "src/bootloom/github.py"
    updated[module] = module.read_text(encoding="utf-8").replace(previous, digest)
    updated[ROOT / "packaging" / (version + ".sha256")] = manifest
    output.mkdir(exist_ok=True, parents=True)
    (output / "get.sh").write_bytes(script)
    for path, content in updated.items():
        path.write_text(content, encoding="utf-8")
    print(f"{version} · {len(hashes)} archives · get.sh SHA-256 {digest}")
    print("Refresh checkout installer metadata with python3 tools/index_installer.py")


if __name__ == "__main__":
    main()
