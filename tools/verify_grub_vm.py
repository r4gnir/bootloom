"""Offline GRUB UEFI smoke test. All installer writes target a temporary root.

Boot the fixture's menu and installed assets in an isolated QEMU instance.
This exercises real GRUB, not a distribution's kernel or grub-mkconfig hooks.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from bootloom import config, installer, presets, qemu_preview


def snapshot(root):
    return {path.relative_to(root): (path.stat().st_mode, hashlib.sha256(path.read_bytes()).digest())
            for path in root.rglob("*") if path.is_file()}


def menu(root):
    settings = (root / "etc/default/grub").read_text()
    if installer.BEGIN not in settings:
        return ("set timeout=-1\nmenuentry 'Original Linux' { true; }\n"
                "menuentry 'Recovery' { true; }\n"), []
    theme = '/boot/grub/themes/bootloom'
    if f'GRUB_THEME="{theme}/theme.txt"' not in settings:
        raise RuntimeError("Unexpected fixture theme path")
    folder = root / theme.lstrip("/")
    assets = [f"{p.relative_to(root)}={p}" for p in sorted(folder.rglob("*")) if p.is_file()]
    fonts = [f"loadfont {theme}/{p.name}" for p in sorted(folder.glob("*.pf2"))]
    if not fonts or not (folder / "theme.txt").is_file():
        raise RuntimeError("Missing installed fonts or theme")
    cfg = (qemu_preview.CFG_TEMPLATE.replace("@RES@", "1280x720").replace("@NAME@", "bootloom")
           .replace("@FONTS@", "\n".join(fonts)).replace("@ENTRYSET@", "").replace("@EXTRA@", ""))
    return cfg, assets


def capture(root, dest, stage, wait, navigate=False):
    print(f"Booting {stage}", flush=True)
    cfg, assets = menu(root)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        disk = work / "disk"
        efi = disk / "EFI/BOOT/BOOTX64.EFI"
        efi.parent.mkdir(parents=True)
        script = work / "grub.cfg"
        script.write_text(cfg)
        subprocess.run(["grub-script-check", str(script)], check=True, timeout=10)
        subprocess.run(["grub-mkstandalone", "--locales=", "--themes=", "-O", "x86_64-efi",
                        "-o", str(efi), f"boot/grub/grub.cfg={script}", *assets], check=True, timeout=60)
        # Only expose a synthetic, read-only FAT drive containing our EFI binary.
        cmd = ["qemu-system-x86_64", "-machine", "q35,accel=tcg", "-nic", "none", "-m", "512",
               "-display", "none", "-vga", "std", "-bios", "OVMF.fd", "-monitor", "stdio",
               "-drive", "file=fat:disk,if=virtio,readonly=on,format=raw"]
        commands = "screendump menu.ppm\n"
        with subprocess.Popen(cmd, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) as vm:
            try:
                time.sleep(wait)
                if navigate:
                    vm.stdin.write((commands + "sendkey down\n").encode())
                    vm.stdin.flush()
                    time.sleep(1)
                    commands = "screendump selected.ppm\n"
                vm.communicate(input=(commands + "quit\n").encode(), timeout=10)
                if vm.returncode:
                    raise RuntimeError(f"QEMU exited with {vm.returncode}")
            finally:
                if vm.poll() is None:
                    vm.kill()
        frame = work / "menu.ppm"
        qemu_preview.ppm_to_png(frame, dest / f"{stage}.png")
        if navigate:
            selected = work / "selected.ppm"
            qemu_preview.ppm_to_png(selected, dest / "selected.png")
            if frame.read_bytes() == selected.read_bytes():
                raise RuntimeError("No change after Down. Inspect captures or increase --wait.")
        return frame.read_bytes()


def run(root, dest, wait, distro):
    defaults = root / "etc/default/grub"
    defaults.parent.mkdir(parents=True)
    defaults.write_text("GRUB_DEFAULT=0\nGRUB_TIMEOUT=8\n")
    defaults.chmod(0o640)
    (root / "etc/os-release").write_text(f"ID={distro}\n")
    (root / "boot/grub").mkdir(parents=True)
    (root / "boot/grub/grub.cfg").write_text(menu(root)[0])
    before = snapshot(root)
    original = capture(root, dest, "original", wait)
    opts = dict(root=str(root), bootloader="grub")
    cfg = config.Config(base_dir=root, resolution="1280x720")
    presets.apply_pack(cfg, "neon-arcade")
    installer.install(cfg, opts, ask=False, log=lambda *_: None)
    subprocess.run(["sh", "-n", str(root / "etc/grub.d/41_bootloom")], check=True)
    installed = snapshot(root)
    themed = capture(root, dest, "installed", wait, navigate=True)
    if themed == original or not themed.startswith(b"P6\n1280 720\n"):
        raise RuntimeError("Expected a 1280x720 graphical GRUB menu. Inspect installed.png.")
    presets.apply_pack(cfg, "cut-paper")
    failure = installer.InstallError("Simulated regeneration failure after asset replacement")
    with patch.object(installer, "_regen", side_effect=failure):
        try:
            installer.install(cfg, opts, ask=False, log=lambda *_: None)
        except installer.InstallError as exc:
            if exc is not failure:
                raise
        else:
            raise RuntimeError("Expected failed upgrade")
    if snapshot(root) != installed:
        raise RuntimeError("Failed upgrade changed the installed files or permissions")
    if capture(root, dest, "rollback", wait) != themed:
        raise RuntimeError("Failed upgrade changed the native menu")
    installer.uninstall(opts, log=lambda *_: None)
    after = snapshot(root)
    backup = Path("etc/default/grub.bak-bootloom")
    if after.pop(backup, None) != before[Path("etc/default/grub")] or after != before:
        raise RuntimeError("Removal did not restore the original fixture and its expected backup")
    if capture(root, dest, "restored", wait) != original:
        raise RuntimeError("Restored menu differs from the original")
    print(f"PASS ({distro} fixture). Inspect screenshots in {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distro", choices=["debian", "ubuntu"], default="debian")
    parser.add_argument("--wait", type=int, default=12, help="seconds to wait for each UEFI boot")
    args = parser.parse_args()
    for tool in ("grub-mkstandalone", "grub-mkfont", "grub-script-check", "qemu-system-x86_64"):
        if not shutil.which(tool):
            parser.error(f"{tool} missing. This check needs grub-common, grub-efi-amd64-bin, qemu-system-x86 and OVMF.")
    out = ROOT / "build/inspection"
    out.mkdir(parents=True, exist_ok=True)
    dest = Path(tempfile.mkdtemp(prefix=f"grub-{args.distro}-", dir=out))
    print(f"Captures in {dest}", flush=True)
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "HOME": tmp, "XDG_DATA_HOME": tmp, "XDG_CACHE_HOME": tmp}):
        run(Path(tmp) / "root", dest, args.wait, args.distro)
