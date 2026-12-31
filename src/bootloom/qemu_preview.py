"""Boot real GRUB2 in QEMU (BIOS) against a built theme directory and capture a PNG screenshot."""
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import zlib

CFG_TEMPLATE = r'''
set timeout=-1
set default=0
insmod all_video
insmod gfxterm
insmod png
insmod jpeg
insmod gfxmenu
set gfxmode=@RES@
set gfxpayload=keep
loadfont unicode
terminal_output gfxterm
@FONTS@
set theme=/boot/grub/themes/@NAME@/theme.txt
export theme
menuentry "Ubuntu" --class ubuntu --class gnu-linux --class gnu --class os {
    @ENTRYSET@
    echo "Loading Linux 6.8.0-45-generic ..."
    echo "Loading initial ramdisk ..."
    sleep 20
}
submenu "Advanced options for Ubuntu" --class submenu --class ubuntu --class gnu-linux --class gnu --class os {
    menuentry "Ubuntu, with Linux 6.8.0" --class ubuntu { true }
}
menuentry "Memory test (memtest86+x64.efi)" --class memtest86 --class gnu --class tool { true }
menuentry "Memory test (memtest86+x64.efi, serial console)" --class memtest86 --class gnu --class tool { true }
menuentry "Windows Boot Manager (on /dev/nvme0n1p1)" --class windows --class os { true }
menuentry "UEFI Firmware Settings" --class efi { true }
@EXTRA@
'''


class QemuPreviewError(Exception):
    pass


def missing_tools():
    """Return missing tool names needed for QEMU GRUB preview."""
    missing = []
    if not (shutil.which("grub-mkrescue") or shutil.which("grub2-mkrescue")):
        missing.append("grub-mkrescue")
    for tool in ("qemu-system-x86_64", "xorriso", "mcopy"):
        if not shutil.which(tool):
            missing.append(tool)
    return missing


def available():
    return not missing_tools()


def ppm_to_png(ppm, png):
    d = Path(ppm).read_bytes()
    parts = d.split(b"\n", 3)
    w, h = map(int, parts[1].split())
    px = parts[3]
    raw = b"".join(b"\x00" + px[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def ch(t, b):
        return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b) & 0xFFFFFFFF)

    Path(png).write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + ch(b"IDAT", zlib.compress(raw, 6))
        + ch(b"IEND", b"")
    )


class _QemuMonitor:
    def __init__(self, path):
        for _ in range(100):
            try:
                self.s = socket.socket(socket.AF_UNIX)
                self.s.connect(path)
                break
            except OSError:
                self.s.close()
                time.sleep(0.1)
        else:
            raise QemuPreviewError("timed out connecting to QEMU monitor socket")
        self.s.settimeout(5)
        self._drain()

    def _drain(self):
        # Wait for command completion, not five seconds of socket inactivity.
        tail = b""
        try:
            while not tail.endswith(b"(qemu) "):
                data = self.s.recv(65536)
                if not data:
                    raise QemuPreviewError("QEMU monitor closed during preview")
                tail = (tail + data)[-16:]
        except OSError as exc:
            raise QemuPreviewError("QEMU monitor did not respond") from exc

    def cmd(self, c):
        self.s.sendall(c.encode() + b"\n")
        self._drain()


def _wait_for_frame(monitor, frame, resolution, timeout=25):
    """Wait through BIOS text, blank video mode changes and partial redraws."""
    deadline = time.monotonic() + timeout
    previous = None
    while True:
        frame.unlink(missing_ok=True)
        monitor.cmd(f"screendump {frame}")
        # QEMU writes a binary PPM with one line each for magic, size and range.
        parts = frame.read_bytes().split(b"\n", 3) if frame.is_file() else []
        if len(parts) == 4 and parts[0] == b"P6" and parts[2] == b"255":
            size = parts[1].split()
            pixels = parts[3]
            if (len(size) == 2 and all(n.isdigit() for n in size)
                    and (not resolution or b"x".join(size).decode() == resolution)
                    and len(pixels) == 3 * int(size[0]) * int(size[1]) and pixels
                    and pixels.count(pixels[:3]) * 3 != len(pixels)):
                if previous == pixels:
                    return
                previous = pixels
            else:
                previous = None
        else:
            previous = None
        if time.monotonic() >= deadline:
            raise QemuPreviewError("No stable GRUB image at the requested resolution. "
                                   "Check the video mode and BIOS GRUB modules (grub-pc-bin).")
        time.sleep(0.6)


def render_qemu_shot(theme_dir, out_png, res="1920x1080", keys="", after_enter=0.0,
                     wait=7.0, name="bootloom", extra="", no_font_load=False,
                     no_console_bg=False, keep=False):
    mkrescue = shutil.which("grub-mkrescue") or shutil.which("grub2-mkrescue")
    if not mkrescue:
        raise QemuPreviewError("grub-mkrescue or grub2-mkrescue not found (install grub-common/grub-pc-bin or grub2-tools, xorriso, mtools)")
    if not shutil.which("xorriso"):
        raise QemuPreviewError("xorriso not found (needed by grub-mkrescue; install xorriso and mtools)")
    if not shutil.which("mcopy"):
        raise QemuPreviewError("mcopy not found (install mtools)")
    if not shutil.which("qemu-system-x86_64"):
        raise QemuPreviewError("qemu-system-x86_64 not found (install qemu-system-x86)")

    tmp = Path(tempfile.mkdtemp(prefix="gshot_"))
    root = tmp / "iso"
    tdir = root / "boot/grub/themes" / name
    tdir.parent.mkdir(parents=True)
    shutil.copytree(theme_dir, tdir)

    fonts_cfg = "" if no_font_load else "".join(
        f"loadfont /boot/grub/themes/{name}/{p.name}\n" for p in sorted(tdir.glob("*.pf2"))
    )
    entry_set = ""
    if not no_console_bg:
        bgf = "background.png" if (tdir / "background.png").exists() else "background.jpg"
        cf = tdir / "console"
        cc = cf.read_text().strip() if cf.exists() else ""
        if cc:
            entry_set = f"set color_normal={cc}/black"
        fonts_cfg += f"insmod png\ninsmod jpeg\nbackground_image -m stretch /boot/grub/themes/{name}/{bgf}\n"

    extra_cfg = extra or (
        'menuentry "Restart" --class restart --class tool { reboot }\n'
        'menuentry "Shutdown" --class shutdown --class tool { halt }'
    )
    (root / "boot/grub").mkdir(parents=True, exist_ok=True)
    (root / "boot/grub/grub.cfg").write_text(
        CFG_TEMPLATE.replace("@RES@", res)
        .replace("@NAME@", name)
        .replace("@ENTRYSET@", entry_set)
        .replace("@FONTS@", fonts_cfg)
        .replace("@EXTRA@", extra_cfg),
        encoding="utf-8",
    )
    iso = tmp / "t.iso"
    r = subprocess.run([mkrescue, "-o", str(iso), str(root)], capture_output=True, text=True)
    if r.returncode:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)
        raise QemuPreviewError("grub-mkrescue failed:\n" + r.stderr[-800:])

    sock = tmp / "mon.sock"
    q = subprocess.Popen(
        ["qemu-system-x86_64", "-m", "512", "-cdrom", str(iso), "-boot", "d", "-vga", "std",
         "-display", "none", "-nic", "none", "-monitor", f"unix:{sock},server,nowait", "-no-reboot"],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    m = None
    try:
        m = _QemuMonitor(str(sock))
        time.sleep(wait)
        frame = tmp / "s.ppm"
        _wait_for_frame(m, frame, res)
        for k in filter(None, keys.split(",")):
            m.cmd(f"sendkey {k}")
            time.sleep(0.5)
        if after_enter:
            m.cmd("sendkey ret")
            time.sleep(after_enter)
        if keys or after_enter:
            _wait_for_frame(m, frame, None if after_enter else res)
        ppm_to_png(frame, out_png)
    finally:
        if m is not None:
            m.s.close()
        q.terminate()
        try:
            q.wait(5)
        except Exception:
            q.kill()
            q.wait()
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            print("kept", tmp)
    return Path(out_png)
