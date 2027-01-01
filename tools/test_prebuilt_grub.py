#!/usr/bin/env python3
"""Integration tests for local archives or the public GitHub release with bwrap.

Python only orchestrates the tests. Each curl command runs as namespace root
with a synthetic boot volume. Only --github uses the host network. The GRUB tests
use the real grub-mkconfig and grub-script-check with simulated devices and OS
entries. The alternate grub2 command names use a fixture generator.
"""
import argparse
from typing import NamedTuple, Optional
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
                "tr tar gzip sync dirname basename od flock awk stat ln").split()
DEFAULTS = 'GRUB_DEFAULT=1\nGRUB_TIMEOUT=12\n'
OS_ENTRIES = """menuentry "Arch Linux" --class arch { linux /vmlinuz root=UUID=fixture; }
menuentry "Ubuntu" --class ubuntu { linux /vmlinuz-ubuntu; }
menuentry "Windows Boot Manager" --class windows { chainloader /EFI/boot/bootx64.efi; }
"""
BASE_CFG = "set default=1\nset timeout=12\n" + OS_ENTRIES
GENERATOR = """#!/bin/sh
set -eu
[ "$1" = -o ] || exit 1
. /etc/default/grub
{
  GRUB_DEFAULT="$GRUB_DEFAULT" GRUB_TIMEOUT="$GRUB_TIMEOUT" GRUB_GFXMODE="${GRUB_GFXMODE:-auto}" /etc/grub.d/10_synthetic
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
echo "terminal_output ${GRUB_TERMINAL_OUTPUT:-gfxterm}"
if [ ! -e /etc/no-entries ]; then
    cat <<'BOOT_ENTRIES'
""" + OS_ENTRIES + """BOOT_ENTRIES
fi
"""


class Source(NamedTuple):
    packages: Path
    launcher: Optional[Path] = None
    home: Optional[Path] = None


def stub(path, text):
    path.write_text(text)
    path.chmod(0o755)


def prepare(root, grub="grub"):
    for path in ("etc/default", "etc/grub.d", f"boot/{grub}"):
        (root / path).mkdir(parents=True, exist_ok=True)
    # Prepare read-only resolver and CA mount points before snapshot comparisons.
    for leaf in ("etc/resolv.conf", "etc/ssl/certs/ca-certificates.crt"):
        (root / leaf).parent.mkdir(parents=True, exist_ok=True)
        (root / leaf).touch()
    (root / "etc/default/grub").write_text(DEFAULTS)
    (root / "etc/grub.d/grub-mkconfig_lib").write_text('make_system_path_relative_to_its_root() { echo "$1"; }\n')
    (root / "etc/os-release").write_text("ID=ubuntu\n")
    (root / f"boot/{grub}/grub.cfg").write_text(BASE_CFG)
    stub(root / "generate", GENERATOR)
    stub(root / "probe", PROBE)
    stub(root / "relpath", '#!/bin/sh\necho "$1"\n')
    stub(root / "etc/grub.d/10_synthetic", ENTRIES)


def execute(root, source, *options, error=None, grub="grub", omit=None, uid="0", confirm=False, setup=False):
    packages, launcher, home = source
    args = ["bwrap", "--unshare-all", "--new-session", "--die-with-parent", "--uid", uid, "--gid", uid,
            "--clearenv", "--setenv", "PATH", "/usr/sbin:/usr/bin:/bin", "--proc", "/proc", "--dev", "/dev",
            "--tmpfs", "/tmp", "--dir", "/usr/bin", "--dir", "/usr/sbin", "--symlink", "usr/bin", "/bin",
            "--bind", str(root / "etc"), "/etc", "--bind", str(root / "boot"), "/boot"]
    if launcher is None:
        # The only persistent input to the short command is the result of public setup.
        if home is not None:
            args.extend(["--bind" if setup else "--ro-bind", str(home), "/home/test",
                         "--setenv", "HOME", "/home/test"])
            if not setup:
                args.extend(["--setenv", "PATH", "/home/test/.local/bin:/usr/sbin:/usr/bin:/bin"])
        if setup or home is None or options[0] not in ("doctor", "list", "uninstall", "recover", "confirm"):
            args.append("--share-net")
            for path in ("/etc/resolv.conf", "/etc/ssl/certs/ca-certificates.crt"):
                args.extend(["--ro-bind", str(Path(path).resolve()), path])
        start = ""
    else:
        args.extend(["--dir", "/www", "--ro-bind", str(launcher), "/www/get.sh",
                     "--ro-bind", str(packages), "/www/packages",
                     "--ro-bind", shutil.which("busybox"), "/usr/bin/busybox"])
        start = "busybox httpd -p 127.0.0.1:8080 -h /www"
    if (root / "sys").is_dir():
        args.extend(["--ro-bind", str(root / "sys"), "/sys"])
    if (root / "boot-id").is_file():
        args.extend(["--ro-bind", str(root / "boot-id"), "/proc/sys/kernel/random/boot_id"])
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
    if setup:
        command = github.setup_command()
    elif launcher is None:
        command = github.shortcut(options[0]) if home is not None else github.install_command(options[0])
        if options[1:]:
            command += " " + shlex.join(options[1:])
    else:
        command = f"sh /www/get.sh {shlex.join(options)}"
    pipeline = command
    if confirm:
        # Give the unmodified gallery command a disposable controlling terminal.
        args.extend(["--ro-bind", shutil.which("script"), "/usr/bin/script"])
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


def exercise_setup(scratch, source, slugs):
    """Set up once as a non-root user with a blank home, then verify offline reuse."""
    case = scratch / "setup"
    prepare(case)
    before = snapshot(case)
    source.home.mkdir(mode=0o700)
    status = execute(case, source, uid="1000", setup=True)
    assert "No boot files changed" in status and "export PATH" in status
    assert before == snapshot(case)
    assert execute(case, source, "list", uid="1000").splitlines() == slugs
    cached = source.home / ".local/lib/bootloom-grub" / (github.GRUB_RELEASE.rsplit("/", 1)[1] + ".sh")
    verified = cached.read_bytes()
    assert hashlib.sha256(verified).hexdigest() == github.LAUNCHER_SHA256
    cached.write_bytes(b"exit 0\n")
    execute(case, source, "list", uid="1000", error="Installer checksum mismatch")
    cached.write_bytes(verified)
    print("PASS verified non-root setup, PATH guidance, offline list and tamper rejection")


def run_one(args):
    scratch, source, slug, size = args
    launcher = source.launcher
    case = scratch / (slug + "-" + size)
    prepare(case)
    if launcher is None:
        display = case / "sys/class/graphics/fb0/virtual_size"
        display.parent.mkdir(parents=True)
        display.write_text("%d,%d" % SIZES[size])
        message = execute(case, source, slug, confirm=True)
        assert "Continue?" in message
    else:
        message = execute(case, source, slug, "--resolution", size, "--yes")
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
    assert "Verified " + slug in execute(case, source, "doctor")
    assert (case / "etc/bootloom/gallery-backup/data/grub.cfg").read_text() == BASE_CFG
    assert "Restart" not in menu and "Shutdown" not in menu
    print(f"PASS {slug} {size}", flush=True)
    return hashlib.sha256((target / "background.png").read_bytes()).hexdigest()


def exercise_safeguards(scratch, packages, launcher, size):
    """Run through switch, failed regeneration, rollback, tampering, and removal."""
    source = Source(packages, launcher)
    case = scratch / "safety"
    prepare(case)
    mode = case / "sys/class/graphics/fb0/virtual_size"
    mode.parent.mkdir(parents=True)
    mode.write_text("%d,%d" % SIZES[size])
    theme = case / "boot/grub/themes/bootloom/theme.txt"
    defaults = case / "etc/default/grub"

    def run(*args, **kwargs):
        return execute(case, source, *args, **kwargs)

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
    for tool in ("sha256sum", "curl", "flock", "awk"):
        run("aphelion", "--yes", omit=tool, error=f"Missing {tool}")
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
    execute(case, Source(corrupt, launcher), "aphelion", "--yes", error="Checksum mismatch")
    broken.unlink()
    execute(case, Source(corrupt, launcher), "aphelion", "--yes", error="Cannot download")
    assert snapshot(case) == original

    prior = case / "etc/bootloom/install.json"
    prior.parent.mkdir(mode=0o700)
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
    execute(second, source, "root", "--resolution", size, "--yes", grub="grub2")
    execute(second, source, "doctor", grub="grub2")
    execute(second, source, "uninstall", "--yes", grub="grub2")
    assert (second / "etc/default/grub").read_text() == DEFAULTS
    print("PASS grub2 command names and /boot/grub2")


def exercise_review_cases(scratch, source, size):
    """Regression cases from PR #1. All fixtures have isolated boot volumes."""
    def new(name):
        root = scratch / name
        prepare(root)
        display = root / "sys/class/graphics/fb0/virtual_size"
        display.parent.mkdir(parents=True)
        display.write_text("%d,%d" % SIZES[size])
        return root

    case = new("review")

    def run(*args, **kwargs):
        return execute(case, source, *args, **kwargs)

    cfg = case / "boot/grub/grub.cfg"
    settings = case / "etc/default/grub"
    loader = case / "boot/limine.conf"
    loader.touch()
    run("aphelion", "--yes", error="Ambiguous bootloader")
    loader.unlink()
    active = case / "sys/firmware/efi/efivars"
    active.mkdir(parents=True)
    (active / "BootCurrent-test").write_bytes(bytes(4) + bytes([10, 0]))
    target = active / "Boot000A-test"
    target.write_bytes(bytes(8) + r"\EFI\OC\OpenCore.efi".encode("utf-16le"))
    run("aphelion", "--yes", error="different EFI bootloader")
    target.write_bytes(bytes(8) + "grubx64.efi".encode("utf-16le"))
    fstab = case / "etc/fstab"
    fstab.write_text("/dev/fixture /boot/grub ext4 defaults 0 0\n")
    run("aphelion", "--yes", error="Missing mount")
    fstab.unlink()

    (case / "etc/no-entries").touch()
    early = case / "etc/grub.d/11_linux"
    late = case / "etc/grub.d/50_custom"
    for entry, reason in [
        ('menuentry "UEFI Firmware Settings" { fwsetup; }', "No boot entries"),
        ('menuentry "Memory test" { linux16 /memtest; }', "No boot entries"),
        ("blscfg", "No usable BLS"),
        ('menuentry "Linux" { linux /new; }', "Boot entries, default"),
    ]:
        stub(early, f"#!/bin/sh\necho '{entry}'\n")
        before = snapshot(case)
        assert "reverting" in run("aphelion", "--yes", error=reason)
        assert snapshot(case) == before

    first = 'menuentry "Linux" { linux /vmlinuz; }'
    second = 'menuentry "Custom OS" { linux /vmlinuz-alt; }'
    stub(early, f"#!/bin/sh\necho '{first}'\n")
    stub(late, f"#!/bin/sh\necho '{second}'\n")
    cfg.write_text(f"set default=1\nset timeout=12\nterminal_output serial\n{first}\n{second}\n")
    settings.write_text(DEFAULTS + 'GRUB_TERMINAL="serial"\n')
    before = snapshot(case)
    plan = run("aphelion", "--dry-run")
    assert "gallery-backup" in plan and "grub-mkconfig -o" in plan
    run("aphelion", "--yes")
    assert "terminal_output serial gfxterm" in cfg.read_text()
    assert [l for l in cfg.read_text().splitlines() if l.startswith("menuentry ")] == [first, second]
    print("PASS ambiguous loader, missing mount, firmware-only, memory test, BLS, late default and serial console")

    control = case / "etc/bootloom"
    backup = control / "gallery-backup"
    state = control / "gallery"
    good = cfg.read_text()
    cfg.write_text(good.replace(first, 'menuentry "UEFI Firmware Settings" { fwsetup; }').replace(second, ""))
    run("doctor", error="No boot entries")
    cfg.write_text(good)
    run("confirm", "--yes", error="successful reboot")
    for file in (state / "original", backup / "data/grub.cfg"):
        prior = file.read_bytes()
        file.write_bytes(prior + b"# changed\n")
        for action in ("doctor", "uninstall", "lunar-lounge"):
            run(action, "--yes", error="backup changed" if file.name == "original" else "checksum mismatch")
        file.write_bytes(prior)
    run("lunar-lounge", "--yes")
    run("doctor")
    installed = snapshot(case)
    run("recover", "--dry-run")
    assert installed == snapshot(case)
    cfg.unlink()
    run("recover", "--yes")
    assert before == snapshot(case), "did not restore original menu and defaults exactly"

    # Simulate a new Linux boot and explicit confirmation, then switch again.
    run("aphelion", "--yes")
    (case / "boot-id").write_text("second-boot\n")
    run("confirm", "--yes")
    assert not backup.exists()
    known_good = snapshot(case)
    run("lunar-lounge", "--yes")
    backup.rename(control / "gallery-pending")
    run("doctor", error="interrupted change")
    run("recover", "--yes")
    assert known_good == snapshot(case)
    run("doctor")
    print("PASS backup corruption, persistent snapshot, exact recovery, reboot gate and interrupted switch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=ROOT / "build/grub-release")
    parser.add_argument("--sizes", nargs="+", choices=SIZES, default=list(SIZES))
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--github", action="store_true",
                        help="Install via the public gallery URL and auto-detect simulated displays")
    parser.add_argument("--direct", action="store_true", help="Test the expandable one-off curl commands with --github")
    parser.add_argument("--keep", type=Path)
    args = parser.parse_args()
    if args.direct and not args.github:
        parser.error("--direct requires --github")
    packages = args.dir.resolve()
    slugs = sorted(p.parent.name for p in (ROOT / "themes").glob("*/appearance.conf"))
    names = [f"{slug}-{size}.tar.gz" for size in args.sizes for slug in slugs]
    with tempfile.TemporaryDirectory() as tmp:
        scratch = args.keep.resolve() if args.keep else Path(tmp)
        if args.keep:
            scratch.mkdir(parents=True)
        if args.github:
            gallery = (ROOT / "themes/README.md").read_text(encoding="utf-8")
            commands = [line for line in gallery.splitlines() if line.startswith(("sh -c ", "bootloom-grub "))]
            expected = [github.setup_command()]
            for slug in slugs:
                expected.extend([github.shortcut(slug), github.install_command(slug)])
            assert commands == expected, "The gallery commands differ from the installer"
            print(f"Testing {github.GRUB_RELEASE} with automatic display detection and terminal confirmation")
            source = Source(packages, home=None if args.direct else scratch / "home")
            if source.home is not None:
                exercise_setup(scratch, source, slugs)
                exercise_review_cases(scratch, source, args.sizes[0])
            else:
                print("Testing the one-off curl commands without a local launcher")
        else:
            launcher = scratch / "get.sh"
            launcher.write_text(assemble(packages, "http://127.0.0.1:8080/packages", names))
            exercise_safeguards(scratch, packages, launcher, args.sizes[0])
            source = Source(packages, launcher)
            exercise_review_cases(scratch, source, args.sizes[0])
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            hashes = list(pool.map(run_one, ((scratch, source, slug, size)
                                             for size in args.sizes for slug in slugs)))
        assert len(set(hashes)) == len(names)
        print(f"Verified {len(hashes)} distinct builds")


if __name__ == "__main__":
    main()
