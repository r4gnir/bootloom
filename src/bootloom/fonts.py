"""Bundled fonts -> GRUB .pf2, plus a small PF2 reader.

The reader is used to (a) learn the exact font NAME the theme must reference,
(b) verify that the glyphs we need exist, (c) measure text and (d) render the
offline preview with the very same bitmaps GRUB will draw.
"""
import csv
import shutil
import struct
import subprocess
from pathlib import Path

from . import cp437, pngio

ROOT = Path(__file__).resolve().parent.parent.parent
FONTS_DIR = ROOT / "fonts"
DEFAULT_FONT = "dejavu-sans"
CHARSET = "0x20-0x7e,0xa0-0x24f,0x2010-0x2027,0x2190-0x2193"
MKFONT_NAMES = ("grub-mkfont", "grub2-mkfont")


class FontError(Exception):
    pass


def find_mkfont():
    for n in MKFONT_NAMES:
        p = shutil.which(n)
        if p:
            return p
    return None


def bundled():
    """key -> dict(family, license, dir) from fonts/MANIFEST.tsv."""
    out = {}
    mf = FONTS_DIR / "MANIFEST.tsv"
    if not mf.is_file():
        return out
    with open(mf, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            d = FONTS_DIR / r["key"]
            if d.is_dir():
                out[r["key"]] = dict(family=r["fontconfig_family"], license=r["license_spdx"],
                                     ext=r["ext"], dir=d)
    return out


def face_path(key, bold=False):
    reg = bundled().get(key)
    if not reg:
        return None
    for ext in (reg["ext"], "ttf", "otf"):
        p = reg["dir"] / f"{'Bold' if bold else 'Regular'}.{ext}"
        if p.is_file():
            return p
    return None


def resolve(spec, base_dir=None):
    """spec -> (regular_path, bold_path_or_None). Accepts a bundled key,
    'system:Family Name' (via fontconfig) or a path to a .ttf/.otf file."""
    spec = (spec or DEFAULT_FONT).strip()
    key = spec.lower().replace(" ", "-")
    if key in bundled():
        return face_path(key), face_path(key, bold=True)
    if spec.lower().startswith("system:"):
        fam = spec.split(":", 1)[1].strip()
        fc = shutil.which("fc-match")
        if not fc or not fam:
            raise FontError("system: fonts need fontconfig (fc-match) installed")
        def match(pattern):
            res = subprocess.run([fc, "-f", "%{file}\n%{family}", pattern], capture_output=True, text=True)
            lines = res.stdout.split("\n", 1)
            return Path(lines[0]) if lines[0] else None
        reg = match(fam)
        if not reg or not reg.is_file():
            raise FontError(f"system font '{fam}' not found (check: fc-list : family)")
        bold = match(f"{fam}:bold")
        return reg, (bold if bold and bold != reg and bold.is_file() else None)
    p = Path(spec).expanduser()
    if not p.is_absolute() and base_dir:
        p = Path(base_dir) / p
    if p.is_file() and p.suffix.lower() in (".ttf", ".otf", ".pcf", ".ttc"):
        return p, None
    names = ", ".join(sorted(bundled()))
    raise FontError(f"unknown font '{spec}'. Use one of: {names}; or system:<Family>; or a path to a .ttf/.otf")


# ---------------------------------------------------------------- PF2 reader
class PF2:
    def __init__(self, path):
        self.path = Path(path)
        d = self.data = self.path.read_bytes()
        if d[:4] != b"FILE" or d[8:12] != b"PFF2":
            raise FontError(f"{path}: not a PF2 font")
        self.name = ""
        self.ascent = self.descent = self.maxh = self.maxw = 0
        self.index = {}
        pos = 0
        while pos + 8 <= len(d):
            tag = d[pos:pos + 4]
            (ln,) = struct.unpack(">I", d[pos + 4:pos + 8])
            body = d[pos + 8:pos + 8 + ln] if tag != b"DATA" else b""
            if tag == b"NAME":
                self.name = body.split(b"\0")[0].decode("utf-8", "replace")
            elif tag == b"ASCE":
                (self.ascent,) = struct.unpack(">H", body)
            elif tag == b"DESC":
                (self.descent,) = struct.unpack(">H", body)
            elif tag == b"MAXH":
                (self.maxh,) = struct.unpack(">H", body)
            elif tag == b"MAXW":
                (self.maxw,) = struct.unpack(">H", body)
            elif tag == b"CHIX":
                for i in range(0, ln, 9):
                    cp, _fl, off = struct.unpack(">IBI", body[i:i + 9])
                    self.index[cp] = off
            if tag == b"DATA":
                break
            pos += 8 + ln

    def has(self, cp):
        return cp in self.index

    def missing(self, text):
        return sorted({c for c in text if ord(c) not in self.index})

    def glyph(self, cp):
        off = self.index.get(cp)
        if off is None:
            off = self.index.get(ord("?"))
            if off is None:
                return None
        w, h, xo, yo, dw = struct.unpack(">HHhhh", self.data[off:off + 10])
        bits = self.data[off + 10:off + 10 + (w * h + 7) // 8]
        return w, h, xo, yo, dw, bits

    def width(self, text):
        total = 0
        for c in text:
            g = self.glyph(ord(c))
            total += g[4] if g else 0
        return total

    def line_height(self):
        return self.ascent + self.descent


def verify(path, text=""):
    """Raise FontError unless printable ASCII (and any `text`) is covered."""
    f = PF2(path)
    need = "".join(chr(c) for c in range(0x20, 0x7f)) + text
    miss = f.missing(need)
    if miss:
        raise FontError(f"{Path(path).name} ({f.name}) lacks glyphs: {''.join(miss)!r}")
    return f


def make_pf2(ttf, size, out, bold=False, charset=CHARSET, family=None):
    tool = find_mkfont()
    if not tool:
        raise FontError("grub-mkfont (grub2-mkfont) not found. Install your distro's GRUB tools "
                        "(Debian/Ubuntu/Mint: grub-common).")
    base = [tool, "-s", str(size), "-o", str(out)] + (["--bold"] if bold else [])
    if family:
        base.extend(["-n", family])
    last = ""
    for cmd in (base + ["-r", charset, str(ttf)], base + [str(ttf)]):
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0 and Path(out).is_file():
            try:
                f = verify(out)
                return f.name
            except FontError as e:
                last = str(e)
                continue
        else:
            last = res.stderr.strip()
            if "libfreetype.so" in last and res.returncode == 127:
                raise FontError(f"{last}. Install the FreeType runtime (Arch: freetype2) for grub-mkfont.")
    raise FontError(f"grub-mkfont failed for {Path(ttf).name}: {last}")


def cached_pf2(ttf, size, out, cache, bold=False):
    """Reuse verified font bytes within one Studio session, including rEFInd strips."""
    if cache is None:
        return make_pf2(ttf, size, out, bold=bold)
    st = Path(ttf).stat()
    key = (str(ttf), st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns, size, bold)
    if key in cache:
        data, name = cache[key] = cache.pop(key)
        Path(out).write_bytes(data)
        return name
    name = make_pf2(ttf, size, out, bold=bold)
    if len(cache) >= 12:
        del cache[next(iter(cache))]
    cache[key] = (Path(out).read_bytes(), name)
    return name


def write_cp437_bitmap(out_path, use_custom_os_glyphs=False):
    """Write a 4,096-byte (256 x 8x16) Code Page 437 font.bin for Limine `term_font`."""
    table = cp437.build_cp437_table(use_custom_os_glyphs=use_custom_os_glyphs)
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"".join(table))
    return p


def write_refind_font_strip(out_path, text_rgb, pf2=None, target_height=24, compress_level=9, backing=None):
    """Write a horizontal 96-cell RGBA PNG strip (ASCII 0x20..0x7E + fallback) for rEFInd `font`."""
    codes = list(range(0x20, 0x7F)) + [0x3F]
    r, g, b = (max(0, min(255, int(round(c)))) for c in text_rgb)
    blank = bytes(backing) if backing is not None else bytes(4)

    if pf2 is not None:
        glyphs = [pf2.glyph(c) for c in codes]
        cell_w = max([8] + [max(ginfo[4], ginfo[0] + abs(ginfo[2])) + 2 for ginfo in glyphs if ginfo])
        cell_h = max(16, pf2.line_height() + 4)
        base_y = pf2.ascent + 2
        total_w = cell_w * len(codes)
        buf = [bytearray(blank * total_w) for _ in range(cell_h)]
        for idx_c, ginfo in enumerate(glyphs):
            if not ginfo:
                continue
            gw, gh, xo, yo, dw, bits = ginfo
            gx0 = idx_c * cell_w + max(0, (cell_w - dw) // 2) + xo
            gy0 = base_y - yo - gh
            for yy in range(gh):
                dy = gy0 + yy
                if not (0 <= dy < cell_h):
                    continue
                row = buf[dy]
                for xx in range(gw):
                    bit_i = yy * gw + xx
                    if (bits[bit_i >> 3] >> (7 - (bit_i & 7))) & 1:
                        dx = gx0 + xx
                        if idx_c * cell_w <= dx < (idx_c + 1) * cell_w:
                            o = dx * 4
                            row[o], row[o + 1], row[o + 2], row[o + 3] = r, g, b, 255
    else:
        scale = max(1, min(4, int(round(target_height / 16))))
        cell_w, cell_h = 8 * scale, 16 * scale
        total_w = cell_w * len(codes)
        buf = [bytearray(blank * total_w) for _ in range(cell_h)]
        for idx_c, code in enumerate(codes):
            bm = cp437.glyph_bitmap_for_char(chr(code))
            x0 = idx_c * cell_w
            for row_i in range(16):
                byte_v = bm[row_i]
                for col_i in range(8):
                    if not ((byte_v >> (7 - col_i)) & 1):
                        continue
                    for sy in range(scale):
                        row = buf[row_i * scale + sy]
                        for sx in range(scale):
                            o = (x0 + col_i * scale + sx) * 4
                            row[o], row[o + 1], row[o + 2], row[o + 3] = r, g, b, 255

    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    pngio.write_png(out_p, total_w, cell_h, buf, compress_level=compress_level)
    return cell_w, cell_h
