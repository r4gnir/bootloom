#!/usr/bin/env python3
"""Integration tests for local archives or the public GitHub release with bwrap.

Python only orchestrates the tests. Each curl command runs as namespace root
with a synthetic boot volume. Only --github uses the host network. The GRUB tests
use the real grub-mkconfig and grub-script-check with simulated devices and OS
entries. The alternate grub2 command names use a fixture generator.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile

from assemble_grub_installer import ROOT, SIZES, assemble
from bootloom import artwork, github, pngio

SYSTEM_TOOLS = ("sh curl id mktemp sha256sum cmp cp chmod mkdir mv rm grep sed sort find cat "
                "tr tar gzip sync dirname basename od").split()
DEFAULTS = 'GRUB_DEFAULT=1\nGRUB_TIMEOUT=12\n'
BASE_CFG = 'menuentry "Linux" --class linux { true; }\n'
GENERATOR = """#!/bin/sh
set -eu
[ "$1" = -o ] || exit 1
if [ -e /etc/fail-generation ]; then exit 2; fi
if [ -e /etc/bad-syntax ]; then echo 'if then' > "$2"; exit 0; fi
. /etc/default/grub
{
  echo "set default=$GRUB_DEFAULT"
  echo "set timeout=$GRUB_TIMEOUT"
  if [ ! -e /etc/no-entries ]; then
    echo 'menuentry "Arch Linux" --class arch { true; }'
    echo 'menuentry "Ubuntu" --class ubuntu { true; }'
    echo 'menuentry "Windows Boot Manager" --class windows { true; }'
  fi
  if [ -x /etc/grub.d/41_bootloom ]; then
    pkgdatadir=/etc/grub.d GRUB_THEME="$GRUB_THEME" /etc/grub.d/41_bootloom
  fi
} > "$2"
"""


PROBE = """#!/bin/sh
case "$*" in
    *--target=device*) echo /dev/fixture ;;
    *--target=fs_uuid*) echo 1234-5678 ;;
    *--target=fs*) echo ext2 ;;
esac
"""
ENTRIES = """#!/bin/sh
set -eu
if [ -e /etc/fail-generation ]; then exit 2; fi
if [ -e /etc/bad-syntax ]; then echo 'if then'; exit 0; fi
echo "set default=$GRUB_DEFAULT"
echo "set timeout=$GRUB_TIMEOUT"
echo "set gfxmode=${GRUB_GFXMODE:-auto}"
echo 'insmod all_video'
echo 'insmod gfxterm'
echo 'terminal_output gfxterm'
if [ ! -e /etc/no-entries ]; then
    echo 'menuentry "Arch Linux" --class arch { true; }'
    echo 'menuentry "Ubuntu" --class ubuntu { true; }'
    echo 'menuentry "Windows Boot Manager" --class windows { true; }'
fi
"""


def stub(path, text):
    path.write_text(text)
    path.chmod(0o755)


def prepare(root, grub="grub"):
    for path in ("etc/default", "etc/grub.d", f"boot/{grub}"):
        (root / path).mkdir(parents=True, exist_ok=True)
    (root / "etc/default/grub").write_text(DEFAULTS)
    (root / "etc/grub.d/grub-mkconfig_lib").write_text('make_system_path_relative_to_its_root() { echo "$1"; }\n')
    (root / "etc/os-release").write_text("ID=ubuntu\n")
    (root / f"boot/{grub}/grub.cfg").write_text(BASE_CFG)
    stub(root / "generate", GENERATOR)
    stub(root / "probe", PROBE)
    stub(root / "relpath", '#!/bin/sh\necho "$1"\n')
    stub(root / "etc/grub.d/10_synthetic", ENTRIES)


def execute(root, packages, launcher, *options, error=None, grub="grub", omit=None, uid="0", confirm=False):
    args = ["bwrap", "--unshare-all", "--new-session", "--die-with-parent", "--uid", uid, "--gid", uid,
            "--clearenv", "--setenv", "PATH", "/usr/sbin:/usr/bin:/bin", "--proc", "/proc", "--dev", "/dev",
            "--tmpfs", "/tmp", "--dir", "/usr/bin", "--dir", "/usr/sbin", "--symlink", "usr/bin", "/bin",
            "--bind", str(root / "etc"), "/etc", "--bind", str(root / "boot"), "/boot"]
    if launcher is None:
        # Mount neither a local launcher nor any package, login or user directory.
        args.append("--share-net")
        for path in ("/etc/resolv.conf", "/etc/ssl/certs/ca-certificates.crt"):
            args.extend(["--ro-bind", str(Path(path).resolve()), path])
        start = ""
        url = github.GRUB_RELEASE + "/get.sh"
    else:
        args.extend(["--dir", "/www", "--ro-bind", str(launcher), "/www/get.sh",
                     "--ro-bind", str(packages), "/www/packages",
                     "--ro-bind", shutil.which("busybox"), "/usr/bin/busybox"])
        start = "busybox httpd -p 127.0.0.1:8080 -h /www"
        url = "http://127.0.0.1:8080/get.sh"
    if (root / "sys").is_dir():
        args.extend(["--ro-bind", str(root / "sys"), "/sys"])
    for lib in ("/usr/lib", "/usr/lib64", "/lib", "/lib64"):
        if Path(lib).exists():
            args.extend(["--ro-bind", str(Path(lib).resolve()), lib])
    for tool in SYSTEM_TOOLS:
        if tool == omit:
            continue
        args.extend(["--ro-bind", str(Path(shutil.which(tool)).resolve()), "/usr/bin/" + tool])
    if omit != "grub-script-check":
        validator = shutil.which("grub-script-check") or shutil.which("grub2-script-check")
        args.extend(["--ro-bind", validator, f"/usr/bin/{grub}-script-check"])
    if omit != "grub-mkconfig":
        if grub == "grub":
            args.extend(["--ro-bind", shutil.which("grub-mkconfig"), "/usr/sbin/grub-mkconfig",
                         "--ro-bind", "/usr/share/grub/grub-mkconfig_lib", "/usr/share/grub/grub-mkconfig_lib",
                         "--ro-bind", str(root / "probe"), "/usr/sbin/grub-probe",
                         "--ro-bind", str(root / "relpath"), "/usr/bin/grub-mkrelpath"])
        else:
            args.extend(["--ro-bind", str(root / "generate"), "/usr/sbin/grub2-mkconfig"])
    pipeline = f'curl -fsSL {url} | sh -s -- "$@"'
    if confirm:
        # Give the unmodified gallery command a disposable controlling terminal.
        args.extend(["--ro-bind", shutil.which("script"), "/usr/bin/script"])
        command = f"curl -fsSL {url} | sh -s -- {shlex.join(options)}"
        pipeline = f"printf 'y\\n' | script -q -e -c {shlex.quote(command)} /dev/null"
    args.extend(["--", "/bin/sh", "-ec", f"""
        for cmd in python python3 git gh grub-mkfont grub2-mkfont; do
            if command -v "$cmd"; then exit 77; fi
        done
        {start}
        {pipeline}
    """, "fixture", *options])
    result = subprocess.run(args, capture_output=True, text=True, timeout=240, stdin=subprocess.DEVNULL)
    message = result.stdout + result.stderr
    if error:
        if result.returncode == 0 or error not in message:
            raise AssertionError(f"Expected {error!r} from {options}: {message}")
    elif result.returncode or not message.strip():
        raise AssertionError(f"{options} failed ({result.returncode}): {message}")
    return message


def snapshot(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for parent in ("etc", "boot") for p in (root / parent).rglob("*") if p.is_file()}


def run_one(args):
    scratch, packages, launcher, slug, size = args
    case = scratch / (slug + "-" + size)
    prepare(case)
    if launcher is None:
        display = case / "sys/class/graphics/fb0/virtual_size"
        display.parent.mkdir(parents=True)
        display.write_text("%d,%d" % SIZES[size])
        message = execute(case, packages, launcher, slug, confirm=True)
        assert "Continue?" in message
    else:
        message = execute(case, packages, launcher, slug, "--resolution", size, "--yes")
    assert "install complete" in message and f"Verified {slug}-{size}.tar.gz" in message
    target = case / "boot/grub/themes/bootloom"
    assert pngio.png_size(target / "background.png") == SIZES[size]
    if size == "4k":
        assert (target / "background.png").read_bytes() == artwork.image(slug).read_bytes()
    assert 'layout: ' in (target / "theme.txt").read_text()
    assert (case / "etc/default/grub").read_text().startswith(DEFAULTS)
    menu = (case / "boot/grub/grub.cfg").read_text()
    assert "grub-mkconfig" in menu and "set default=1" in menu and "set timeout=12" in menu
    assert all(f"/themes/bootloom/{face}.pf2" in menu for face in ("main", "small", "title"))
    assert "Verified " + slug in execute(case, packages, launcher, "doctor")
    print(f"PASS {slug} {size}", flush=True)
    return hashlib.sha256((target / "background.png").read_bytes()).hexdigest()


def exercise_safeguards(scratch, packages, launcher, size):
    """Run through switch, failed regeneration, rollback, tampering, and removal."""
    case = scratch / "safety"
    prepare(case)
    mode = case / "sys/class/graphics/fb0/virtual_size"
    mode.parent.mkdir(parents=True)
    mode.write_text("%d,%d" % SIZES[size])
    theme = case / "boot/grub/themes/bootloom/theme.txt"
    defaults = case / "etc/default/grub"

    def run(*args, **kwargs):
        return execute(case, packages, launcher, *args, **kwargs)

    original = snapshot(case)
    assert "Dry run complete" in run("aphelion", "--dry-run")
    assert "Dry run complete" in run("aphelion", "--dry-run", uid="1000")
    run("aphelion", "--yes", uid="1000", error="Missing sudo")
    run("../bad", error="Invalid theme")
    run("aphelion", "--root", "/", error="Unknown option")
    run("not-in-gallery", error="No package")
    run("aphelion", "--resolution", "123x456", error="Unsupported resolution")
    run("aphelion", "--yes", omit="grub-mkconfig", error="Missing grub-mkconfig")
    run("aphelion", "--yes", omit="grub-script-check", error="Missing grub-script-check")
    run("aphelion", "--yes", omit="sha256sum", error="Missing sha256sum")
    run("aphelion", error="Confirmation needs a terminal")
    variables = case / "sys/firmware/efi/efivars"
    variables.mkdir(parents=True)
    (variables / "BootCurrent-test").write_bytes(bytes(4) + b"\x0a\x00")
    active = variables / "Boot000A-test"
    active.write_bytes(bytes(8) + "systemd-bootx64.efi".encode("utf-16le"))
    run("aphelion", "--yes", error="different EFI bootloader")
    active.write_bytes(bytes(8) + "grubx64.efi".encode("utf-16le"))
    assert snapshot(case) == original
    corrupt = scratch / "corrupt"
    corrupt.mkdir()
    broken = corrupt / ("aphelion-" + size + ".tar.gz")
    broken.write_bytes(b"corrupt")
    execute(case, corrupt, launcher, "aphelion", "--yes", error="Checksum mismatch")
    broken.unlink()
    execute(case, corrupt, launcher, "aphelion", "--yes", error="Cannot download")
    assert snapshot(case) == original

    prior = case / "etc/bootloom/install.json"
    prior.parent.mkdir()
    prior.write_text("{}")
    run("aphelion", "--yes", error="original installer")
    prior.unlink()
    extra = case / "boot/grub2/grub.cfg"
    extra.parent.mkdir()
    extra.write_text(BASE_CFG)
    run("aphelion", "--yes", error="both GRUB configurations")
    extra.unlink()
    theme.parent.parent.mkdir()
    theme.parent.symlink_to(case / "etc")
    run("aphelion", "--yes", error="symbolic link")
    theme.parent.unlink()

    assert f"aphelion-{size}.tar.gz" in run("aphelion", confirm=True)
    run("doctor")
    run("uninstall", "--dry-run", uid="1000", error="Missing sudo")
    installed = snapshot(case)
    for flag, error in [("fail-generation", "menu generation failed"),
                        ("bad-syntax", "menu generation failed"), ("no-entries", "No boot entries")]:
        marker = case / "etc" / flag
        marker.touch()
        result = run("lunar-lounge", "--yes", error=error)
        assert "reverting" in result
        marker.unlink()
        assert snapshot(case) == installed, f"Did not restore system after {flag}"
        run("doctor")
    defaults.write_text(defaults.read_text() + "# my edit\n")
    run("uninstall", "--yes", error="was edited")
    defaults.write_text((case / "etc/bootloom/gallery/current").read_text())
    data = theme.read_bytes()
    theme.write_bytes(data + b"# my edit\n")
    run("lunar-lounge", "--yes", error="files changed")
    theme.write_bytes(data)
    assert "install complete" in run("lunar-lounge", "--yes")
    assert "Verified lunar-lounge" in run("doctor")
    previous = snapshot(case)
    run("uninstall", "--dry-run")
    assert snapshot(case) == previous
    run("uninstall", "--yes")
    assert defaults.read_text() == DEFAULTS
    assert not theme.parent.exists() and not (case / "etc/grub.d/41_bootloom").exists()
    assert "bootloom" not in (case / "boot/grub/grub.cfg").read_text()
    assert not (case / "etc/bootloom/gallery").exists()
    print("PASS dependency checks, dry runs, automatic sizing, tampering, rollback, switch and removal")

    second = scratch / "grub2"
    prepare(second, "grub2")
    execute(second, packages, launcher, "root", "--resolution", size, "--yes", grub="grub2")
    execute(second, packages, launcher, "doctor", grub="grub2")
    execute(second, packages, launcher, "uninstall", "--yes", grub="grub2")
    assert (second / "etc/default/grub").read_text() == DEFAULTS
    print("PASS grub2 command names and /boot/grub2")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=ROOT / "build/grub-release")
    parser.add_argument("--sizes", nargs="+", choices=SIZES, default=list(SIZES))
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--github", action="store_true",
                        help="Install via the public gallery URL and auto-detect simulated displays")
    parser.add_argument("--keep", type=Path)
    args = parser.parse_args()
    packages = args.dir.resolve()
    slugs = sorted(p.parent.name for p in (ROOT / "themes").glob("*/appearance.conf"))
    names = [f"{slug}-{size}.tar.gz" for size in args.sizes for slug in slugs]
    with tempfile.TemporaryDirectory() as tmp:
        scratch = args.keep.resolve() if args.keep else Path(tmp)
        if args.keep:
            scratch.mkdir(parents=True)
        if args.github:
            gallery = (ROOT / "themes/README.md").read_text(encoding="utf-8")
            commands = [line for line in gallery.splitlines() if line.startswith("curl ")]
            assert sorted(commands) == sorted(github.install_command(slug) for slug in slugs)
            launcher = None
            print(f"Testing {github.GRUB_RELEASE} with automatic display detection and terminal confirmation")
        else:
            launcher = scratch / "get.sh"
            launcher.write_text(assemble(packages, "http://127.0.0.1:8080/packages", names))
            exercise_safeguards(scratch, packages, launcher, args.sizes[0])
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            hashes = list(pool.map(run_one, ((scratch, packages, launcher, slug, size)
                                             for size in args.sizes for slug in slugs)))
        assert len(set(hashes)) == len(names)
        print(f"Verified {len(hashes)} distinct builds")


if __name__ == "__main__":
    main()
