"""Menu icons & split-hero emblems drawn from vector strokes with signed-distance anti-aliasing.

GRUB picks an icon by menu class (menuentry ... --class ubuntu): the first
class with a matching icons/<class>.png wins. Bundled logos retain their own licenses.
"""
import math
from pathlib import Path

from .colors import mix
from .pngio import PngError, png_size, read_png, resize_rgba_contain, write_png

SIZE = 64


# ---- vector primitives -------------------------------------------------
def seg_dist(px, py, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    ln = dx * dx + dy * dy
    t = 0.0 if ln == 0 else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / ln))
    return math.hypot(px - (a[0] + t * dx), py - (a[1] + t * dy))


def arc(cx, cy, r, a0, a1, n=48):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def bezier(p0, p1, p2, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        out.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                    (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))
    return out


def stroke(pts, wd):
    return ("s", pts, wd)


def disc(cx, cy, r):
    return ("d", cx, cy, r)


def box(cx, cy, hw, hh):
    return ("b", cx, cy, hw, hh)


# ---- glyphs (64x64 design grid) ----------------------------------------
def g_power():
    return [stroke(arc(32, 35, 19, -60, 240), 5), stroke([(32, 9), (32, 31)], 5)]


def g_restart():
    ops = [stroke(arc(32, 34, 18, 20, 300), 5)]
    th = math.radians(-60)
    p = (32 + 18 * math.cos(th), 34 + 18 * math.sin(th))
    tan = (-math.sin(th), math.cos(th))
    rad = (math.cos(th), math.sin(th))
    tip = (p[0] + tan[0] * 9, p[1] + tan[1] * 9)
    b1 = (p[0] + rad[0] * 9, p[1] + rad[1] * 9)
    b2 = (p[0] - rad[0] * 9, p[1] - rad[1] * 9)
    ops.append(stroke([b1, tip, b2, b1], 4))
    return ops


def g_chip():
    ops = [stroke([(18, 18), (46, 18), (46, 46), (18, 46), (18, 18)], 4), box(32, 32, 5, 5)]
    for v in (25, 32, 39):
        ops += [stroke([(v, 8), (v, 18)], 3), stroke([(v, 46), (v, 56)], 3),
                stroke([(8, v), (18, v)], 3), stroke([(46, v), (56, v)], 3)]
    return ops


def g_ring3():
    ops = [stroke(arc(32, 32, 22, 0, 360, 72), 4)]
    for ang in (90, 210, 330):
        a = math.radians(ang)
        ops.append(disc(32 + 10 * math.cos(a), 32 + 10 * math.sin(a), 5))
    return ops


def g_spiral():
    pts = []
    for i in range(0, 121):
        t = i / 120
        ang = t * 4.2 * math.pi
        rad = 3 + 21 * t
        pts.append((32 + rad * math.cos(ang), 32 + rad * math.sin(ang)))
    return [stroke(pts, 4.5)]


def g_leaf():
    a, b = (14, 50), (50, 14)
    return [stroke(bezier(a, (12, 12), b), 4), stroke(bezier(a, (52, 52), b), 4),
            stroke([(14, 50), (40, 24)], 3)]


def g_terminal():
    return [stroke([(9, 12), (55, 12), (55, 52), (9, 52), (9, 12)], 4),
            stroke([(19, 24), (29, 32), (19, 40)], 4), stroke([(34, 42), (46, 42)], 4)]


def g_windows():
    return [box(cx, cy, 8, 8) for cx in (21, 43) for cy in (21, 43)]


def g_sliders():
    ops = []
    for y, x in ((18, 42), (32, 22), (46, 36)):
        ops += [stroke([(8, y), (56, y)], 3.5), disc(x, y, 6)]
    return ops


def g_peak():                      # Arch family: a tall peak with a notch
    return [stroke([(10, 54), (32, 8), (54, 54)], 5), stroke([(22, 42), (32, 34), (42, 42)], 4)]


def g_loop():                      # Fedora family: open loop with a bar
    return [stroke(arc(30, 34, 17, 90, 330), 5), stroke([(30, 17), (47, 17)], 5),
            stroke([(18, 34), (42, 34)], 4)]


def g_gecko():                     # SUSE family: ring with a dot
    return [stroke(arc(32, 32, 22, 30, 330, 64), 5), disc(32, 32, 7)]


def g_blocks():                    # Manjaro family: staircase of blocks
    return [box(14, 14, 7, 7), box(32, 14, 7, 7), box(50, 14, 7, 7), box(14, 32, 7, 7),
            box(14, 50, 7, 7), box(32, 32, 7, 7)]


def g_flake():                     # NixOS-style six-armed star
    ops = []
    for ang in (0, 60, 120):
        a = math.radians(ang)
        ops.append(stroke([(32 - 22 * math.cos(a), 32 - 22 * math.sin(a)),
                           (32 + 22 * math.cos(a), 32 + 22 * math.sin(a))], 5))
    return ops


def g_diamond():                   # Gentoo/Void/generic: ring with a diamond
    return [stroke(arc(32, 32, 24, 0, 360, 72), 4),
            stroke([(32, 18), (46, 32), (32, 46), (18, 32), (32, 18)], 4)]


def g_apple():                     # macOS geometric silhouette
    return [
        stroke(arc(35, 14, 7, 110, 220, 24), 4),
        disc(25, 34, 13),
        disc(39, 34, 13),
        disc(26, 44, 10),
        disc(38, 44, 10),
    ]


GLYPHS = {
    # Debian family
    "ubuntu": g_ring3, "pop": g_ring3, "zorin": g_ring3, "elementary": g_ring3,
    "debian": g_spiral, "kali": g_spiral, "raspbian": g_spiral, "devuan": g_spiral,
    "linuxmint": g_leaf, "mint": g_leaf, "lmde": g_leaf,
    # Arch family
    "arch": g_peak, "archlinux": g_peak, "endeavouros": g_peak, "artix": g_peak, "garuda": g_peak,
    "manjaro": g_blocks,
    # RPM family
    "fedora": g_loop, "rhel": g_loop, "centos": g_loop, "rocky": g_loop, "almalinux": g_loop,
    "opensuse": g_gecko, "suse": g_gecko, "sles": g_gecko, "opensuse-leap": g_gecko,
    "opensuse-tumbleweed": g_gecko,
    # others
    "nixos": g_flake, "gentoo": g_diamond, "void": g_diamond, "alpine": g_diamond, "solus": g_diamond,
    # generic
    "gnu-linux": g_terminal, "linux": g_terminal, "gnu": g_terminal, "os": g_terminal,
    "windows": g_windows,
    "macos": g_apple, "mac": g_apple,
    "memtest86": g_chip, "memtest": g_chip, "efi": g_chip, "firmware": g_chip,
    "submenu": g_sliders, "recovery": g_sliders, "tool": g_sliders, "restart": g_restart, "shutdown": g_power,
}

BRAND_COLORS = {
    "ubuntu": ((233, 84, 32), (255, 255, 255)),
    "debian": ((168, 0, 48), (255, 255, 255)),
    "linuxmint": ((111, 180, 63), (255, 255, 255)),
    "arch": ((23, 147, 209), (255, 255, 255)),
    "archlinux": ((23, 147, 209), (255, 255, 255)),
    "manjaro": ((53, 191, 92), (255, 255, 255)),
    "fedora": ((60, 110, 180), (255, 255, 255)),
    "opensuse": ((115, 186, 37), (255, 255, 255)),
    "gentoo": ((94, 79, 162), (255, 255, 255)),
    "void": ((71, 128, 97), (255, 255, 255)),
    "alpine": ((13, 89, 127), (255, 255, 255)),
    "gnu-linux": ((235, 174, 42), (24, 26, 34)),
    "linux": ((235, 174, 42), (24, 26, 34)),
    "windows": ((0, 120, 215), (255, 255, 255)),
    "macos": ((56, 62, 74), (255, 255, 255)),
    "mac": ((56, 62, 74), (255, 255, 255)),
    "efi": ((96, 118, 156), (255, 255, 255)),
    "firmware": ((96, 118, 156), (255, 255, 255)),
    "memtest86": ((84, 140, 168), (255, 255, 255)),
    "memtest": ((84, 140, 168), (255, 255, 255)),
    "recovery": ((142, 98, 212), (255, 255, 255)),
    "tool": ((120, 110, 190), (255, 255, 255)),
    "restart": ((228, 142, 42), (255, 255, 255)),
    "shutdown": ((214, 58, 66), (255, 255, 255)),
}

STYLES = ("brand", "neon", "candy", "glass", "outline", "filled", "tinted", "mono-badge", "none")


# ---- rasterisation -------------------------------------------------------
def _cov(ops, size=SIZE):
    """Coverage map (list of floats, row-major) of the glyph ops (64x64 design grid)."""
    scale = size / 64.0
    out = [0.0] * (size * size)
    for y in range(size):
        for x in range(size):
            px, py = (x + 0.5) / scale, (y + 0.5) / scale
            cov = 0.0
            for op in ops:
                if op[0] == "s":
                    pts = op[1]
                    d = min(seg_dist(px, py, pts[i], pts[i + 1]) for i in range(len(pts) - 1)) * scale
                    c = (op[2] * scale) / 2 + 0.5 - d
                elif op[0] == "d":
                    c = op[3] * scale + 0.5 - math.hypot(px - op[1], py - op[2]) * scale
                else:
                    dx = abs(px - op[1]) - op[3]
                    dy = abs(py - op[2]) - op[4]
                    d = (math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0)) * scale
                    c = 0.5 - d
                if c > cov:
                    cov = c
            out[y * size + x] = max(0.0, min(1.0, cov))
    return out


_COV_CACHE = {}


def coverage(fn, size=SIZE):
    key = (fn, size)
    if key not in _COV_CACHE:
        _COV_CACHE[key] = _cov(fn(), size=size)
    return _COV_CACHE[key]


_BADGE = {}


def badge_coverage(size=SIZE):
    """Filled circle used by the 'filled' icon style."""
    if size not in _BADGE:
        r = size / 2 - 1.5
        c = size / 2
        _BADGE[size] = [max(0.0, min(1.0, r + 0.5 - math.hypot(x + 0.5 - c, y + 0.5 - c)))
                        for y in range(size) for x in range(size)]
    return _BADGE[size]


_SQ_BADGE = {}


def sq_badge_coverage(size=SIZE):
    """Rounded square tile + inner border coverage for 'mono-badge' icon style."""
    if size not in _SQ_BADGE:
        r = max(4.0, size * 0.24)
        bw = max(1.5, size * 0.04)
        outer, border = [], []
        for y in range(size):
            py = y + 0.5
            for x in range(size):
                px = x + 0.5
                cx = r if px < r else (size - r if px > size - r else None)
                cy = r if py < r else (size - r if py > size - r else None)
                if cx is not None and cy is not None:
                    d = math.hypot(px - cx, py - cy)
                    cov = max(0.0, min(1.0, r - d + 0.5))
                    inn = max(0.0, min(1.0, r - bw - d + 0.5))
                else:
                    cov = 1.0
                    inn = 1.0 if min(px, size - px, py, size - py) > bw else 0.0
                outer.append(cov)
                border.append(max(0.0, min(1.0, cov - inn)))
        _SQ_BADGE[size] = (outer, border)
    return _SQ_BADGE[size]


def _strip_icon_prefix(name):
    key = (name or "").lower()
    for pfx in ("os_", "func_", "tool_"):
        if key.startswith(pfx):
            return key[len(pfx):]
    return key


def render(fn, style, text, accent, badge_text, size=SIZE, panel=None, icon_name=None):
    """RGBA rows for one icon."""
    g = coverage(fn, size=size)
    rows = []
    short_key = _strip_icon_prefix(icon_name)
    pair = BRAND_COLORS.get((icon_name or "").lower(), BRAND_COLORS.get(short_key, (accent, badge_text)))
    if style == "brand":
        bg, fg = pair
        b = badge_coverage(size)
        for y in range(size):
            row = bytearray()
            shade = 1.0 - 0.14 * (y / max(1, size - 1))
            hi = 28 if y < size * 0.25 else 0
            b_row = [max(0, min(255, int(bg[k] * shade + hi * (1.0 - y / max(1, size * 0.35))))) for k in range(3)]
            for x in range(size):
                i = y * size + x
                gc = g[i]
                col = [b_row[k] * (1 - gc) + fg[k] * gc for k in range(3)]
                row += bytes(int(round(c)) for c in col) + bytes([int(255 * b[i])])
            rows.append(bytes(row))
        return rows
    if style == "neon":
        neon_fg, _ = pair
        mx = max(neon_fg) or 1
        neon_hi = tuple(min(255, int(c * 255 / mx * 0.85 + 38)) for c in neon_fg)
        outer, border = sq_badge_coverage(size)
        core = (14, 18, 28)
        for y in range(size):
            row = bytearray()
            for x in range(size):
                i = y * size + x
                gc = g[i]
                bc = border[i]
                rgb = [core[k] * (1 - bc) + neon_hi[k] * bc for k in range(3)]
                hot = max(0.0, (gc - 0.55) / 0.45)
                g_rgb = [neon_hi[k] * (1 - 0.45 * hot) + 255 * 0.45 * hot for k in range(3)]
                rgb = [rgb[k] * (1 - gc) + g_rgb[k] * gc for k in range(3)]
                row += bytes(int(round(c)) for c in rgb) + bytes([int(242 * outer[i])])
            rows.append(bytes(row))
        return rows
    if style == "candy":
        # Vivid diagonal multi-hue gradient strokes inspired by BeautyLine / Candy icons
        stops = [(255, 92, 168), (82, 214, 255), (140, 245, 138)]
        for y in range(size):
            row = bytearray()
            for x in range(size):
                t = max(0.0, min(1.0, (x + y) / max(1.0, 2.0 * (size - 1))))
                if t < 0.5:
                    u = t * 2.0
                    c = [stops[0][k] * (1 - u) + stops[1][k] * u for k in range(3)]
                else:
                    u = (t - 0.5) * 2.0
                    c = [stops[1][k] * (1 - u) + stops[2][k] * u for k in range(3)]
                row += bytes(int(round(v)) for v in c) + bytes([int(255 * g[y * size + x])])
            rows.append(bytes(row))
        return rows
    if style == "glass":
        tint, _ = pair
        outer, border = sq_badge_coverage(size)
        for y in range(size):
            row = bytearray()
            gloss = max(0.0, 1.0 - y / max(1.0, size * 0.55)) * 0.28
            base_c = [min(255, tint[k] * 0.35 + (panel or (30, 38, 56))[k] * 0.65 + 255 * gloss) for k in range(3)]
            rim_c = [min(255, 190 + tint[k] * 0.25) for k in range(3)]
            for x in range(size):
                i = y * size + x
                gc = g[i]
                bc = border[i]
                rgb = [base_c[k] * (1 - bc * 0.65) + rim_c[k] * (bc * 0.65) for k in range(3)]
                rgb = [rgb[k] * (1 - gc) + 255 * gc for k in range(3)]
                row += bytes(int(round(c)) for c in rgb) + bytes([int(215 * outer[i])])
            rows.append(bytes(row))
        return rows
    if style == "filled":
        b = badge_coverage(size)
        for y in range(size):
            row = bytearray()
            for x in range(size):
                i = y * size + x
                gc = g[i]
                col = [accent[k] * (1 - gc) + badge_text[k] * gc for k in range(3)]
                row += bytes(int(round(c)) for c in col) + bytes([int(255 * b[i])])
            rows.append(bytes(row))
        return rows
    if style == "mono-badge":
        outer, border = sq_badge_coverage(size)
        base = tuple(int(round(v)) for v in mix(panel or (24, 24, 32), accent, 0.14))
        bcol = tuple(int(round(v)) for v in mix(base, accent, 0.55))
        for y in range(size):
            row = bytearray()
            for x in range(size):
                i = y * size + x
                gc = g[i]
                bc = border[i]
                rgb = [base[k] * (1 - bc) + bcol[k] * bc for k in range(3)]
                rgb = [rgb[k] * (1 - gc) + text[k] * gc for k in range(3)]
                row += bytes(int(round(c)) for c in rgb) + bytes([int(240 * outer[i])])
            rows.append(bytes(row))
        return rows
    color = accent if style == "tinted" else text
    for y in range(size):
        row = bytearray()
        for x in range(size):
            row += bytes(color) + bytes([int(255 * g[y * size + x])])
        rows.append(bytes(row))
    return rows


def write_emblem(out_path, family_key, pal, size=160, compress_level=9, icon_pack="builtin", base_dir=None):
    """Render a large split-layout hero emblem matching the detected distro family."""
    from . import iconpacks
    if icon_pack:
        try:
            pack_dir = iconpacks.find_pack_dir(iconpacks.style_pack(icon_pack, "brand"), base_dir=base_dir)
            alias = "opensuse" if family_key == "suse" else family_key
            matched = iconpacks.logo_for(iconpacks._pack_stem_map(pack_dir), alias) or iconpacks.resolve_pack_icon(pack_dir, "linux")
            if matched is not None:
                w, h, rows = read_png(matched)
                outer, border = sq_badge_coverage(size)
                base = tuple(int(round(v)) for v in mix(pal.panel or (24, 24, 32), pal.accent, 0.14))
                bcol = tuple(int(round(v)) for v in mix(base, pal.accent, 0.55))
                pad = max(12, size // 5)
                inner = max(16, size - 2 * pad)
                scaled = resize_rgba_contain(w, h, rows, inner, inner)
                out_rows = []
                for y in range(size):
                    row = bytearray()
                    srow = scaled[y - pad] if pad <= y < pad + inner else None
                    for x in range(size):
                        i = y * size + x
                        bc = border[i]
                        r = int(round(base[0] * (1 - bc) + bcol[0] * bc))
                        g = int(round(base[1] * (1 - bc) + bcol[1] * bc))
                        b = int(round(base[2] * (1 - bc) + bcol[2] * bc))
                        a = int(240 * outer[i])
                        if srow is not None and pad <= x < pad + inner:
                            si = (x - pad) * 4
                            sa = srow[si + 3] / 255.0
                            r = int(round(r * (1 - sa) + srow[si] * sa))
                            g = int(round(g * (1 - sa) + srow[si + 1] * sa))
                            b = int(round(b * (1 - sa) + srow[si + 2] * sa))
                            a = max(a, srow[si + 3])
                        row += bytes((r, g, b, a))
                    out_rows.append(bytes(row))
                write_png(out_path, size, size, out_rows, compress_level=compress_level)
                return
        except (iconpacks.IconPackError, PngError):
            pass
    fn_map = {
        "debian": g_ring3, "arch": g_peak, "fedora": g_loop, "suse": g_gecko,
        "void": g_diamond, "gentoo": g_diamond, "alpine": g_diamond, "solus": g_diamond,
    }
    fn = fn_map.get(family_key, g_terminal)
    rows = render(fn, "mono-badge", pal.accent, pal.accent, pal.badge_text, size=size, panel=pal.panel)
    write_png(out_path, size, size, rows, compress_level=compress_level)


def _copy_or_resize_png(src_path, dst_path, target_size=None, compress_level=9):
    """Write PNG from `src_path` to `dst_path`, normalizing size if `target_size` is requested."""
    if not target_size:
        dst_path.write_bytes(Path(src_path).read_bytes())
        return
    w, h, rows = read_png(src_path)
    if w == target_size and h == target_size:
        dst_path.write_bytes(Path(src_path).read_bytes())
        return
    write_png(dst_path, target_size, target_size,
              resize_rgba_contain(w, h, rows, target_size, target_size),
              compress_level=compress_level)


def menu_icon_names(stems):
    """Classes the GRUB renderer writes for this pack, including aliases."""
    from . import iconpacks
    return (set(GLYPHS) | set(iconpacks.OS_CLASSES) | set(iconpacks.CLASS_SYNONYMS)
            | {path.stem for path in stems.values()})


def write_icons(outdir, style, text, accent, badge_text, custom=None, base_dir=None, panel=None,
                compress_level=9, only_names=None, icon_pack="builtin", target_size=None):
    """Write icons/<class>.png from a curated/downloaded pack or built-in vector generator."""
    if style not in STYLES:
        raise ValueError(f"icon style must be one of {', '.join(STYLES)}")
    outdir.mkdir(parents=True, exist_ok=True)
    if style == "none":
        return

    from . import iconpacks
    key = iconpacks.style_pack(icon_pack, style)
    pack_dir = iconpacks.find_pack_dir(key, base_dir=base_dir)
    stems = iconpacks._pack_stem_map(pack_dir)
    quick = icon_pack in (None, "", "builtin", "auto")
    if quick:
        target_size = target_size or SIZE
    names = menu_icon_names(stems)
    cache = {}
    for name in sorted(names):
        if only_names is not None and name not in only_names:
            continue
        dst = outdir / f"{name}.png"
        matched = iconpacks.logo_for(stems, name)
        if matched is not None:
            if quick:
                if matched not in cache:
                    rows = iconpacks.logo_pixels(matched, target_size, trim=True)
                    write_png(dst, target_size, target_size, rows, compress_level=compress_level)
                    cache[matched] = dst.read_bytes()
                else:
                    dst.write_bytes(cache[matched])
            else:
                _copy_or_resize_png(matched, dst, target_size=target_size, compress_level=compress_level)
            continue
        # An unknown OS must never be represented by a different distribution's logo.
        fn = GLYPHS.get(name)
        if fn is None:
            continue
        ck = (fn, name if style in ("brand", "neon", "glass") else None)
        if ck not in cache:
            cache[ck] = render(fn, style, text, accent, badge_text, panel=panel, icon_name=name)
        sz = target_size or SIZE
        rows = cache[ck] if sz == SIZE else resize_rgba_contain(SIZE, SIZE, cache[ck], sz, sz)
        write_png(dst, sz, sz, rows, compress_level=compress_level)

    for cls, path in (custom or {}).items():
        src = Path(base_dir) / path if base_dir and not path.startswith("/") else None
        src = src if (src is not None and src.is_file()) else Path(path).expanduser()
        if not src.is_file():
            raise ValueError(f"custom icon for '{cls}' not found: {path}")
        try:
            w, h = png_size(src)
        except PngError:
            raise ValueError(f"custom icon for '{cls}' must be a PNG: {path}")
        if not (8 <= w <= 512 and 8 <= h <= 512) or src.stat().st_size > 1_000_000:
            raise ValueError(f"custom icon for '{cls}' must be 8-512 px and under 1 MB: {path}")
        (outdir / f"{cls}.png").write_bytes(src.read_bytes())
