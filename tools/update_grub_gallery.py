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
    setup = (ROOT / "packaging/setup-grub.sh").read_bytes()
    if (sha256(setup).hexdigest() != github.SETUP_SHA256 or
            f"digest={digest}\n".encode() not in setup or
            f"url={github.GRUB_RELEASE}/get.sh\n".encode() not in setup):
        parser.error(f"Pin the setup source for {version} and the new get.sh digest {digest} first.")
    previous = github.LAUNCHER_SHA256
    github.LAUNCHER_SHA256 = digest
    command = re.compile(r"^sh -c .+? bootloom ([a-z0-9-]+)( .*)?$", re.M)
    updated = {}
    for name in ("themes/README.md", "docs/CLI.md", "README.md"):
        path = ROOT / name
        doc = path.read_text(encoding="utf-8")
        if name == "themes/README.md":
            if [m[1] for m in command.finditer(doc)] != slugs:
                parser.error("The gallery must have one direct command per theme in catalog order")
            doc, count = re.subn(r"^sh -c .+? bootloom-setup$", lambda _: github.setup_command(), doc, flags=re.M)
            if count != 1:
                parser.error("The gallery must have one setup command")
            if [s for s in doc.splitlines() if s.startswith("bootloom-grub ")] != [github.shortcut(s) for s in slugs]:
                parser.error("Check the short commands under the theme previews")
        doc = command.sub(lambda m: github.install_command(m[1]) + (m[2] or ""), doc)
        updated[path] = doc.replace(previous, digest)
    studio = ROOT / "src/bootloom/studio.js"
    js = studio.read_text(encoding="utf-8")
    js, count = re.subn(r"^const GRUB_SETUP = .*;$",
                        lambda _: "const GRUB_SETUP = " + json.dumps(github.setup_command()) + ";", js, flags=re.M)
    if count != 1:
        parser.error("Studio must have one setup command")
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
