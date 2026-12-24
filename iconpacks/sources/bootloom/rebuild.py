"""Rebuild the replacement sets into a new output directory in an offline guest.

The only external renderer is the distribution's optional rsvg-convert. No
upstream build scripts are loaded. Runtime users already have the PNGs.
"""
import argparse
import base64
import csv
from functools import lru_cache
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from bootloom import pngio

PACKS = ROOT / "iconpacks"
SRC = PACKS / "sources"
ART = SRC / "bootloom"
# Names are compatibility keys. The original sets are never used as inputs.
DESIGNS = {
    "papirus":        ("Papirus Select", 128, "Full-color Papirus artwork with complementary system icons"),
    "refind-nord":    ("Polar Night", 128, "Ice-blue rings and pale aurora symbols on midnight disks"),
    "refind-dracula": ("Afterglow", 128, "Orchid, coral and lilac symbols on deep violet enamel"),
    "refind-minimal": ("Graphite", 128, "Dark ink silhouettes for light backgrounds"),
    "refind-gruvbox": ("Ochre", 128, "Warm screen-printed badges in muted earth tones"),
    "refind2k":       ("Signal", 144, "Large, flat silhouettes in individual system colors"),
    "marathon-bold":  ("Vector Rush", 128, "Canted racing shields with white marks and color accents"),
    "liquid-glass":   ("Prism", 128, "Luminous polished tiles with layered glass highlights"),
    "minegrub":       ("Bitshift", 96, "Stepped pixel-art cabinets and two-tone backlit symbols"),
}
VECTORS = dict(pair.split(":") for pair in """
aosc:aosc crystal:crystal hyperbola:hyperbola lxle:lxle xerolinux:xerolinux mandriva:mandriva
alma:almalinux alpine:alpine arch:archlinux archcraft:archcraft archlabs:archlabs
arcolinux:arcolinux artix:artix cachyos:cachyos centos:centos debian:debian deepin:deepin
devuan:devuan elementary:elementary endeavouros:endeavour fedora:fedora freebsd:freebsd
garuda:garuda gentoo:gentoo guix:gnu-guix kali:kali-linux kubuntu:kubuntu-inverse linux:tux
linuxmint:linuxmint macos:apple mageia:mageia manjaro:manjaro mx-linux:mxlinux neon:kde-neon
nixos:nixos nobara:nobara openbsd:openbsd opensuse:opensuse parrot:parrot pop:pop-os
puppy:puppy qubes:qubesos raspbian:raspberry-pi rhel:redhat rocky:rocky-linux sabayon:sabayon
slackware:slackware tails:tails ubuntu:ubuntu void:void zorin:zorin gnome-os:gnome
ubuntu-budgie:budgie ubuntu-gnome:gnome ubuntu-mate:mate lubuntu:lxde xubuntu:xfce
vanillaos:vanilla ubuntu-studio:kde-plasma budgie:budgie mate:mate cinnamon:cinnamon
""".split())
ALIASES = {}
for group in """
windows win win8 windows10 windows11 windows7
alpine alpinelinux
arch archlinux
alt-linux altlinux
arcolinux arco
antergos antergos_thin
bazzite buzzite
bodhi bodhi-linux
centos cent
chromeos chrome
linux gnu-linux kernel lfs
linuxmint mint linux-mint
macos macosx mac mac_alt
manjaro manjaro.i686 manjaro.x86_64 manjarolinux
mx-linux mxlinux mx
opensuse suse
pop pop-os popos
puppy puppy-linux
rhel redhat
slackware slackware-svgrepo-com
steamos steam
ubuntu-mate ubuntumate
ubuntu-gnome ubuntugnome
vanillaos vanilla-os
restart func_reset
shutdown func_shutdown
efi uefi func_firmware
recovery recover systemrescuecd tool_apple_rescue tool_windows_rescue tool_rescue
disk vol_internal tool_part gpart
network vol_net tool_netboot netbootxyz
memtest tool_memtest hwtest
help func_about
find find.efi find.none
cancel func_exit
gear hardware func_csr_rotate brunch-settings
unknown unset
refind refit
openfyde fydeos
tool_mok_tool tool_fwupdate driver
opencore oc
phoenixos phoenix
""".strip().splitlines():
    canonical, *variants = group.split()
    ALIASES.update(dict.fromkeys(variants, canonical))
GLYPHS = {}
for line in (ART / "glyphs.txt").read_text(encoding="utf-8").splitlines():
    if line and not line.startswith("#"):
        name, width, path = line.split(" ", 2)
        GLYPHS[name] = width, path

TINTS = dict(pair.split(":") for pair in """
arch:32b9ff ubuntu:ff672e fedora:5794ff debian:ff3167 windows:45c8ff
linuxmint:88d24a linux:ffcb37 manjaro:2ed79b opensuse:76d65c android:a1d654
macos:cfdbef nixos:87baff pop:57d8df cachyos:37e6ce gentoo:b7a5ff
endeavouros:b998ff garuda:fc5e9c elementary:69bdf8 solus:71afee steamos:65caff
rhel:ff5050 restart:f5ac40 shutdown:ff535d efi:a0b3d9 recovery:42d8b6
submenu:bec9de memtest:6fd6d2 tool_shell:b7eb97 zorin:6abaff
""".split())


def svg(body, size=128, view=128):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{size}" height="{size}" viewBox="0 0 {view} {view}">{body}</svg>').encode()


def raster(data, size):
    return subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "--keep-aspect-ratio"],
                          check=True, input=data, stdout=subprocess.PIPE, timeout=15).stdout


def decode(data):
    with tempfile.NamedTemporaryFile() as f:
        f.write(data)
        f.flush()
        return pngio.read_png(f.name)


def canonical_name(stem):
    key = stem.lower().removeprefix("os_").removesuffix("_2").removesuffix("_alt")
    key = key.removesuffix("-large")
    return ALIASES.get(key, key)


@lru_cache(maxsize=None)
def symbol(key, pixel):
    """Crop the alpha silhouette. Use an integer grid for the arcade pack."""
    shape = {"windows": "panes", "openbsd": "puffer"}.get(key, key) if pixel else key
    if shape in GLYPHS:
        width, path = GLYPHS[shape]
        paint = ('fill="white" fill-rule="evenodd"' if width == "F" else
                 f'fill="none" stroke="white" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"')
        data = svg(f'<path d="{path}" {paint}/>', view=64)
    else:
        data = (SRC / "font-logos" / (VECTORS[key] + ".svg")).read_bytes()
    w, h, rows = decode(raster(data, 144))
    bounds = [(i, w - len(a.lstrip(b"\0")), len(a.rstrip(b"\0")))
              for i, row in enumerate(rows) if (a := row[3::4]).strip(b"\0")]
    if not bounds:
        raise ValueError(f"Empty symbol {key}")
    left, right = min(b[1] for b in bounds), max(b[2] for b in bounds)
    top, bottom = bounds[0][0], bounds[-1][0] + 1
    cropped = [row[4 * left:4 * right] for row in rows[top:bottom]]
    # Keep fine strokes legible when GRUB fits the mark into a 24px row.
    if key in ("debian", "linux") or (key == "openbsd" and not pixel):
        alpha = [row[3::4] for row in cropped]
        radius = 2 if key == "debian" or pixel else 1
        for y, row in enumerate(cropped):
            lines = alpha[max(0, y-radius):y+radius+1]
            for x in range(right-left):
                row[4*x+3] = max(max(line[max(0, x-radius):x+radius+1]) for line in lines)
    for row in cropped:
        for channel in range(3):
            row[channel::4] = bytes([255]) * (right - left)
    if pixel:
        grid = pngio.resize_rgba_contain(right-left, bottom-top, cropped, 18, 18)
        rows = []
        for row in grid:
            line = b"".join((b"\xff\xff\xff\xff" if a > 96 else bytes(4)) * 4 for a in row[3::4])
            rows.extend([line] * 4)
        w = h = 72
    else:
        w = h = 128
        rows = pngio.resize_rgba_contain(right-left, bottom-top, cropped, w, h)
    out = io.BytesIO()
    pngio.encode_png(out, w, h, rows)
    return base64.b64encode(out.getvalue()).decode("ascii")


def gradient(name, *colors, diagonal=False):
    stops = "".join(f'<stop offset="{i/(len(colors)-1):.3f}" stop-color="#{c}"/>'
                    for i, c in enumerate(colors))
    return f'<linearGradient id="{name}" x2="{int(diagonal)}" y2="1">{stops}</linearGradient>'


def artwork(pack, key):
    ix = zlib.crc32(key.encode())
    hue = TINTS.get(key, ("40c8ce", "f28368", "a6d264", "6a9dfc", "db83df", "ffb555")[ix % 6])
    if key in ("selection-big", "selection-small"):
        return '<rect x="4" y="4" width="120" height="120" rx="24" fill="#729ce8" fill-opacity=".24" stroke="#bddefa" stroke-width="4"/>'
    size, bg, front, bottom, lift = 76, "", "ffffff", "ffffff", 0
    if pack == "refind-minimal":
        size, front, bottom = 108, "323a4c", "111826"
    elif pack in ("refind2k", "papirus"):
        size, front, bottom = 110, hue, hue
    elif pack == "refind-nord":
        front = "f4fbff"
        bottom = ("88c0d0", "81a1c1", "a3be8c", "b7c5eb", "8fbcbb")[ix % 5]
        bg = (gradient("ice", "455773", "233047", "182338", diagonal=True)
              + f'<circle cx="64" cy="64" r="60" fill="url(#ice)" stroke="#{bottom}" stroke-width="4"/>'
                '<circle cx="64" cy="64" r="51" stroke="#bdedff" stroke-opacity=".20" stroke-width="2" fill="none"/>')
    elif pack == "refind-dracula":
        front, bottom = (("ffe197", "ff5988"), ("ffb5ed", "ba71ff"), ("85fff8", "7586ff"),
                         ("ffc4e6", "fa4fbb"), ("e7ffb9", "45edc2"))[ix % 5]
        size = 79
        bg = (gradient("dusk", "48336d", "261c43", "18122f", diagonal=True)
              + gradient("rim", front, "554175", bottom, diagonal=True)
              + '<rect x="5" y="5" width="118" height="118" rx="36" fill="url(#dusk)" stroke="url(#rim)" stroke-width="5"/>')
    elif pack == "refind-gruvbox":
        size = 68
        front = bottom = ("fabd2f", "fe8019", "b8bb26", "83a598", "fb7460", "8ec07c")[ix % 6]
        bg = (f'<rect x="14" y="14" width="100" height="100" rx="21" transform="rotate(45 64 64)" fill="#282523" stroke="#{front}" stroke-width="6"/>'
              '<path fill="#ebdbb2" d="M60 12h8v5h-8zM60 111h8v5h-8z"/>')
    elif pack == "marathon-bold":
        size = 67
        bg = (f'<path d="M35 4H121L107 100L84 124H6L18 24Z" fill="#{hue}"/>'
              '<path d="M38 13H112L101 94L80 115H16L26 26Z" fill="#111928"/>'
              f'<path d="M7 99L37 69L25 101L5 121ZM121 27L93 57L104 27L124 7Z" fill="#{hue}"/>')
    elif pack == "liquid-glass":
        size, lift = 76, 2
        bg = (gradient("lens", "ecffff", hue, "2c457b", "0e2245", diagonal=True)
              + gradient("rim", "ffffff", hue, "d6ffff", diagonal=True)
              + '<rect x="5" y="5" width="118" height="118" rx="35" fill="url(#lens)" stroke="url(#rim)" stroke-width="4"/>'
                '<rect x="12" y="12" width="104" height="104" rx="28" fill="#101839" fill-opacity=".33" stroke="white" stroke-opacity=".35" stroke-width="2"/>'
                '<path fill="white" opacity=".26" d="M9 67V41Q9 9 41 9H87Q110 9 117 31Q75 69 9 67Z"/>'
                '<path fill="none" stroke="white" stroke-width="4" stroke-linecap="round" opacity=".8" d="M19 37Q22 20 40 18"/>')
    elif pack == "minegrub":
        size = 96
        front, bottom = ("fff590", "f87542") if ix % 2 else ("a9fff3", "24bad4")
        bg = ('<path fill="#0b1025" d="M16 0H112V8H120V16H128V112H120V120H112V128H16V120H8V112H0V16H8V8H16Z"/>'
              f'<path fill="#{bottom}" d="M16 0H112V8H16ZM8 8H16V16H8ZM0 16H8V96H0ZM24 120H112V128H24ZM120 40H128V112H120ZM112 112H120V120H112Z"/>')
    else:
        raise ValueError(pack)
    pos = (128-size)//2
    mask = (f'<mask id="logo" maskUnits="userSpaceOnUse" x="0" y="0" width="128" height="128">'
            f'<image x="{pos}" y="{pos-lift}" width="{size}" height="{size}" '
            f'xlink:href="data:image/png;base64,{symbol(key, pack == "minegrub")}"/></mask>')
    shadow = ('<rect width="128" height="128" fill="#030628" opacity=".42" mask="url(#logo)" transform="translate(0 3)"/>'
              if bg else "")
    return (bg + mask + shadow + gradient("ink", front, bottom)
            + '<rect width="128" height="128" fill="url(#ink)" mask="url(#logo)"/>')

def render(pack, name, size):
    key = canonical_name(name)
    if pack == "papirus":
        for stem in (name.lower(), key, {"macos": "mac", "linuxmint": "linux-mint", "arch": "archlinux"}.get(key, key)):
            src = SRC / "papirus" / ("distributor-logo-" + stem + ".svg")
            if src.is_file():
                return raster(src.read_bytes(), size)
    return raster(svg(artwork(pack, key)), size)


def sheet(out, rows):
    # Labels are only for review and aren't part of the distributed art.
    width = 1460
    parts = ['<rect width="100%" height="100%" fill="#121521"/>']
    for index, (pack, sample) in enumerate(rows):
        y = index * 100 + 28
        light = pack == "refind-minimal"
        parts.append(f'<rect y="{y-8}" width="1460" height="94" fill="{"#eef2f9" if light else "#202635"}"/>')
        parts.append(f'<text x="20" y="{y+44}" fill="{"#202635" if light else "white"}" font-size="18" font-family="DejaVu Sans">{DESIGNS[pack][0]}</text>')
        x = 192
        for size, names in ((64, sample), (36, sample[:7]), (24, sample[:7])):
            for name in names:
                data = base64.b64encode((out / pack / (name + ".png")).read_bytes()).decode("ascii")
                parts.append(f'<image x="{x}" y="{y+(76-size)//2}" width="{size}" height="{size}" xlink:href="data:image/png;base64,{data}"/>')
                x += size + 9
            x += 16
    height = len(rows)*100+34
    xml = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}">'
           + "".join(parts) + "</svg>")
    with (out.parent / "menu.png").open("xb") as f:
        f.write(raster(xml.encode(), width))


def review_all(out, slots):
    columns = 30
    width = columns * 44
    canvas = []
    for pack, names in slots.items():
        bg = b"\xee\xf2\xf9\xff" if pack == "refind-minimal" else b"\x20\x26\x35\xff"
        canvas.extend([bytearray(b"\x10\x16\x21\xff" * width) for _ in range(12)])
        y0 = len(canvas)
        canvas.extend(bytearray(bg * width) for _ in range(44*((len(names)+columns-1)//columns)))
        for i, name in enumerate(names):
            w, h, rows = pngio.read_png(out / pack / (name+".png"))
            rows = pngio.resize_rgba_contain(w, h, rows, 36, 36)
            for y, row in enumerate(rows):
                line = canvas[y0+44*(i//columns)+4+y]
                for x in range(36):
                    a = row[x*4+3]
                    off = 4*(44*(i%columns)+4+x)
                    for c in range(3):
                        line[off+c] = (row[4*x+c]*a + bg[c]*(255-a) + 127)//255
    pngio.write_png(out.parent / "catalog.png", width, len(canvas), canvas)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="new directory inside a disposable VM")
    args = parser.parse_args()
    if not shutil.which("rsvg-convert"):
        parser.error("Icon maintenance requires rsvg-convert (Debian: librsvg2-bin).")
    out = args.out
    out.mkdir(parents=True)
    samples = []
    with (ART / "slots.tsv").open(encoding="utf-8") as f:
        slots = {k: value.split() for k, value in csv.reader(f, delimiter="\t")}
    with (PACKS / "MANIFEST.tsv").open(encoding="utf-8", newline="") as f:
        manifest = list(csv.DictReader(f, delimiter="\t"))
    for row in manifest:
        pack = row["key"]
        if pack not in DESIGNS:
            continue
        label, size, note = DESIGNS[pack]
        dest = out / pack
        dest.mkdir()
        digests, total = [], 0
        # The manifest hashes full filenames. A hyphen sorts before the
        # extension dot, so ubuntu-budgie.png precedes ubuntu.png.
        for name in sorted(slots[pack], key=lambda stem: stem + ".png"):
            data = render(pack, name, size)
            file = dest / (name + ".png")
            with file.open("xb") as f:
                f.write(data)
            if pngio.png_size(file) != (size, size):
                raise ValueError(f"Unexpected dimensions for {name}")
            total += len(data)
            digests.append(f"{file.name}:{hashlib.sha256(data).hexdigest()}:{len(data)}")
        license_id = "GPL-3.0" if pack == "papirus" else "MIT AND Unlicense"
        origin = "PapirusDevelopmentTeam/papirus-icon-theme" if pack == "papirus" else "Lukas-W/font-logos"
        row.update(label=label, icon_count=str(len(digests)), native_px=f"{size}x{size}", bytes=str(total),
                   tree_sha256=hashlib.sha256("\n".join(digests).encode()).hexdigest(), notes=note,
                   source_repo=origin, license_spdx=license_id, asset_terms=license_id)
        print(pack, len(digests), total, flush=True)
        names = "arch ubuntu fedora debian windows linux macos nixos shutdown".split()
        samples.append((pack, [("func_shutdown" if name == "shutdown" else "os_" + name)
                               if pack.startswith("refind") else name for name in names]))
    with (out / "MANIFEST.tsv").open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(manifest[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(manifest)
    sheet(out, samples)
    review_all(out, slots)


if __name__ == "__main__":
    main()
