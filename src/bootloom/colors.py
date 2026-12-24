"""Color math, image statistics, presets, Pywal/Matugen import, and adaptive contrast solver.

GRUB composites the panel over the wallpaper per channel in sRGB, so the
solver does the same: it blends the panel color over the *worst-case* pixels
of the wallpaper (or pre-blurred backdrop) behind the text and raises panel
opacity (and nudges text colors) until WCAG contrast targets are met.
"""
import colorsys
import json
import math
import re
from pathlib import Path

DEFAULT_HUE = 0.11            # warm gold, used when the image has no dominant color
HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")

TARGET_TEXT = 7.0             # body text over the worst-case background
TARGET_SOFT = 4.5             # dim text, accent/title text, selected text


# ---------------------------------------------------------------- basics
def parse_hex(s):
    m = HEX_RE.match(s.strip())
    if not m:
        raise ValueError(f"'{s}' is not a color like #1a2b3c")
    v = m.group(1)
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))


def hexs(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(c)))) for c in rgb)


def hls(h, l, s):
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return (round(r * 255), round(g * 255), round(b * 255))


def _lin(c):
    c /= 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    r, g, b = (_lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def blend(fg, alpha, bg):
    """GRUB-style per-channel sRGB alpha blend."""
    return tuple(fg[i] * alpha + bg[i] * (1 - alpha) for i in range(3))


def mix(a, b, t):
    return tuple(a[i] * (1 - t) + b[i] * t for i in range(3))


# ---------------------------------------------------------------- image stats
CORNER = (900, 170)           # pixels of the top-left corner where "Loading Linux ..." appears

# GRUB's 16 console colors (VGA values). Black is skipped: GRUB treats a black foreground
# on its black background as "no color".
GRUB_COLORS = {
    "white": (255, 255, 255), "light-gray": (170, 170, 170), "dark-gray": (85, 85, 85),
    "yellow": (255, 255, 85), "light-cyan": (85, 255, 255), "light-green": (85, 255, 85),
    "light-blue": (85, 85, 255), "red": (170, 0, 0), "blue": (0, 0, 170), "green": (0, 170, 0),
}


def console_color(corner_mean):
    """Name of the GRUB console color to use, or None when GRUB's default (light-gray) is fine."""
    if corner_mean is None:
        return None
    if contrast(GRUB_COLORS["light-gray"], corner_mean) >= 4.5:
        return None
    return max(("white", "dark-gray", "blue", "red", "green"),
               key=lambda n: contrast(GRUB_COLORS[n], corner_mean))


class ImageStats:
    """Streaming statistics: dominant hue (whole image) and brightness range
    (text zone). Feed rows with add_row(); then read the properties."""

    def __init__(self, w, h, zone, *, sample_from_zone=False):
        self.w, self.h = w, h
        self.zone = zone                      # (x0, y0, x1, y1) in image pixels
        # Native menu overlays sample from the zone origin, like region_extremes().
        self._sample_y = max(0, zone[1]) if sample_from_zone else 0
        self._hue = [0.0] * 36
        self._hx = [0.0] * 36
        self._hy = [0.0] * 36
        self._hist = [[0] * 256 for _ in range(3)]
        self._n = 0
        self._sum = 0.0
        self._corner = [0.0, 0.0, 0.0, 0]

    def add_row(self, y, row):
        if y % 6 == 0:
            for x in range(0, self.w, 6):
                r, g, b = row[x * 4], row[x * 4 + 1], row[x * 4 + 2]
                hh, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
                if s >= 0.25 and v >= 0.25:
                    wgt = s * v
                    i = int(hh * 36) % 36
                    self._hue[i] += wgt
                    self._hx[i] += wgt * math.cos(2 * math.pi * hh)
                    self._hy[i] += wgt * math.sin(2 * math.pi * hh)
        if y < CORNER[1] and y % 2 == 0:
            for x in range(0, min(self.w, CORNER[0]), 2):
                c = self._corner
                c[0] += row[x * 4]
                c[1] += row[x * 4 + 1]
                c[2] += row[x * 4 + 2]
                c[3] += 1
        x0, y0, x1, y1 = self.zone
        if y0 <= y < y1 and (y - self._sample_y) % 2 == 0:
            for x in range(max(0, x0), min(self.w, x1), 2):
                r, g, b = row[x * 4], row[x * 4 + 1], row[x * 4 + 2]
                self._hist[0][r] += 1
                self._hist[1][g] += 1
                self._hist[2][b] += 1
                self._sum += 0.299 * r + 0.587 * g + 0.114 * b
                self._n += 1

    @property
    def hue(self):
        t = self._hue
        if sum(t) < 1e-6:
            return None
        best = max(range(36), key=lambda i: t[i] + 0.5 * (t[i - 1] + t[(i + 1) % 36]))
        return (math.atan2(self._hy[best], self._hx[best]) / (2 * math.pi)) % 1.0

    @property
    def corner_mean(self):
        c = self._corner
        return None if c[3] == 0 else (c[0] / c[3], c[1] / c[3], c[2] / c[3])

    @property
    def mean_luma(self):
        return None if self._n == 0 else self._sum / self._n / 255

    def _pct(self, ch, q):
        target, acc = self._n * q, 0
        for v, c in enumerate(self._hist[ch]):
            acc += c
            if acc >= target:
                return v
        return 255

    def extremes(self):
        """(lo, hi) virtual pixels: 1st / 99th percentile of each channel in the text zone."""
        if self._n == 0:
            return (0, 0, 0), (255, 255, 255)
        return (tuple(self._pct(c, 0.01) for c in range(3)),
                tuple(self._pct(c, 0.99) for c in range(3)))


def unknown_stats():
    """Used for non-PNG wallpapers: assume anything from black to white."""
    return ImageStats(1, 1, (0, 0, 0, 0))


def region_extremes(rows, w, h, zone=(0, 0, 0, 0)):
    """Compute 1st/99th percentile extremes over pre-rendered/blurred RGB or RGBA rows."""
    st = ImageStats(w, h, zone if zone != (0, 0, 0, 0) else (0, 0, w, h))
    if not rows or w <= 0 or h <= 0:
        return st.extremes()
    bpp = max(3, len(rows[0]) // w)
    x0, y0, x1, y1 = st.zone
    for y in range(max(0, y0), min(h, y1), 2):
        row = rows[y]
        for x in range(max(0, x0), min(w, x1), 2):
            o = x * bpp
            st._hist[0][row[o]] += 1
            st._hist[1][row[o + 1]] += 1
            st._hist[2][row[o + 2]] += 1
            st._n += 1
    return st.extremes()


# ---------------------------------------------------------------- presets
# Approximate community palette values (colors are facts, not code):
# name: (mode, background, text, dim text, accent, selection fill)
PRESETS = {
    "arcade-dark": ("dark", "#18132f", "#fff5de", "#d8bcec", "#ffdb53", "#653554"),
    "print-light": ("light", "#fff2ce", "#181520", "#4d3440", "#bb0829", "#e6d2b5"),
    "orbit-dark": ("dark", "#070e1b", "#ecf5ff", "#96b6dc", "#88e5ff", "#214675"),
    "phosphor-dark": ("dark", "#04150f", "#abffae", "#75d78d", "#53ffa0", "#196d49"),
    "linen-light": ("light", "#fff5df", "#102640", "#384660", "#a32a23", "#ded3bd"),
    "vesper-dark": ("dark", "#17112c", "#fff7dd", "#c7bddf", "#ffda91", "#4f426e"),
    "firmware-dark": ("dark", "#070b95", "#ffffff", "#d8ffff", "#91ffff", "#17172e"),
    "catppuccin-mocha": ("dark", "#1e1e2e", "#cdd6f4", "#a6adc8", "#cba6f7", "#45475a"),
    "catppuccin-latte": ("light", "#eff1f5", "#4c4f69", "#6c6f85", "#8839ef", "#ccd0da"),
    "gruvbox-dark": ("dark", "#282828", "#ebdbb2", "#a89984", "#fabd2f", "#504945"),
    "gruvbox-light": ("light", "#fbf1c7", "#3c3836", "#665c54", "#af3a03", "#ebdbb2"),
    "nord-dark": ("dark", "#2e3440", "#eceff4", "#d8dee9", "#88c0d0", "#434c5e"),
    "nord-light": ("light", "#eceff4", "#2e3440", "#4c566a", "#5e81ac", "#d8dee9"),
    "dracula-dark": ("dark", "#282a36", "#f8f8f2", "#bfc4e0", "#bd93f9", "#44475a"),
    "dracula-light": ("light", "#fffbeb", "#1f1f1f", "#545454", "#644ac9", "#cfcfde"),
    "tokyo-night-dark": ("dark", "#1a1b26", "#c0caf5", "#9aa5ce", "#7aa2f7", "#33467c"),
    "tokyo-night-day": ("light", "#e1e2e7", "#3760bf", "#4f5b8d", "#2e7de9", "#b7c1e3"),
    "rose-pine-dark": ("dark", "#191724", "#e0def4", "#908caa", "#c4a7e7", "#403d52"),
    "rose-pine-dawn": ("light", "#faf4ed", "#575279", "#6e6a86", "#907aa9", "#dfdad9"),
    "kanagawa-wave": ("dark", "#1f1f28", "#dcd7ba", "#9e9b93", "#7e9cd8", "#2d4f67"),
    "kanagawa-lotus": ("light", "#f2ecbc", "#545464", "#716e61", "#4d699b", "#d5cea3"),
    "everforest-dark": ("dark", "#2d353b", "#d3c6aa", "#9da9a0", "#a7c080", "#475258"),
    "everforest-light": ("light", "#fdf6e3", "#5c6a72", "#829181", "#8da101", "#efebd4"),
    "onedark-dark": ("dark", "#282c34", "#abb2bf", "#7f848e", "#61afef", "#3e4451"),
    "onedark-light": ("light", "#fafafa", "#383a42", "#696c77", "#4078f2", "#e5e5e6"),
    "solarized-dark": ("dark", "#002b36", "#93a1a1", "#657b83", "#268bd2", "#073642"),
    "solarized-light": ("light", "#fdf6e3", "#586e75", "#839496", "#268bd2", "#eee8d5"),
}
FAMILIES = {
    "catppuccin": ("catppuccin-mocha", "catppuccin-latte"),
    "gruvbox": ("gruvbox-dark", "gruvbox-light"),
    "nord": ("nord-dark", "nord-light"),
    "dracula": ("dracula-dark", "dracula-light"),
    "tokyo-night": ("tokyo-night-dark", "tokyo-night-day"),
    "rose-pine": ("rose-pine-dark", "rose-pine-dawn"),
    "kanagawa": ("kanagawa-wave", "kanagawa-lotus"),
    "everforest": ("everforest-dark", "everforest-light"),
    "onedark": ("onedark-dark", "onedark-light"),
    "solarized": ("solarized-dark", "solarized-light"),
}
COLOR_CHOICES = ("auto",) + tuple(sorted(set(PRESETS) | set(FAMILIES)))
EXTERNAL_KINDS = ("pywal", "matugen")


def is_valid_color_spec(spec):
    s = (spec or "").strip()
    if s in COLOR_CHOICES or s in EXTERNAL_KINDS:
        return True
    return s.startswith(("pywal:", "matugen:")) and len(s.split(":", 1)[1].strip()) > 0


# ---------------------------------------------------------------- external palettes
def _sat(rgb):
    _, s, v = colorsys.rgb_to_hsv(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)
    return s * v


def _matugen_hex(val):
    if isinstance(val, str):
        return parse_hex(val)
    if isinstance(val, dict):
        for k in ("hex", "default", "color"):
            if k in val:
                return _matugen_hex(val[k])
    raise ValueError("unsupported matugen color entry")


def load_external_palette(spec, mode="auto"):
    """Load Pywal (~/.cache/wal/colors.json) or Matugen JSON into (mode, panel, text, dim, accent, sel, name)."""
    kind, _, raw_path = spec.partition(":")
    kind = kind.strip().lower()
    if kind == "pywal":
        p = Path(raw_path.strip() or "~/.cache/wal/colors.json").expanduser()
        if not p.is_file():
            raise ValueError(f"pywal colors file not found: {p} (run `wal -i wallpaper.png` or specify pywal:/path/to/colors.json)")
        data = json.loads(p.read_text(encoding="utf-8"))
        sp = data.get("special") or {}
        cols = data.get("colors") or {}
        panel = parse_hex(sp.get("background") or cols["color0"])
        text = parse_hex(sp.get("foreground") or cols["color7"])
        dim = parse_hex(cols["color8"]) if "color8" in cols else tuple(int(round(v)) for v in mix(panel, text, 0.58))
        acc_cands = [parse_hex(cols[k]) for k in ("color4", "color5", "color6", "color2", "color1", "color3") if k in cols]
        accent = max(acc_cands, key=_sat) if acc_cands else text
        sel = tuple(int(round(v)) for v in mix(panel, accent, 0.30))
        inferred = "light" if luminance(panel) > 0.45 else "dark"
        return (inferred if mode == "auto" else mode), panel, text, dim, accent, sel, "pywal"
    if kind == "matugen":
        cands = ([Path(raw_path.strip()).expanduser()] if raw_path.strip() else [
            Path("~/.cache/matugen/colors.json").expanduser(),
            Path("~/.config/matugen/colors.json").expanduser(),
        ])
        p = next((c for c in cands if c.is_file()), None)
        if p is None:
            raise ValueError("matugen colors.json not found (run `matugen image wallpaper.png --json hex > ~/.cache/matugen/colors.json` or use matugen:/path/to/colors.json)")
        data = json.loads(p.read_text(encoding="utf-8"))
        root = data.get("colors", data)
        use_mode = "dark" if mode not in ("dark", "light") else mode
        if use_mode in root and isinstance(root[use_mode], dict):
            pal = root[use_mode]
        elif "dark" in root or "light" in root:
            use_mode = "dark" if "dark" in root else "light"
            pal = root[use_mode]
        else:
            pal = root
        panel = _matugen_hex(pal.get("surface") or pal.get("background"))
        text = _matugen_hex(pal.get("on_surface") or pal.get("on_background"))
        dim = _matugen_hex(pal["on_surface_variant"]) if "on_surface_variant" in pal else tuple(
            int(round(v)) for v in mix(panel, text, 0.62))
        accent = _matugen_hex(pal.get("primary") or pal.get("secondary"))
        sel = _matugen_hex(pal["primary_container"]) if "primary_container" in pal else tuple(
            int(round(v)) for v in mix(panel, accent, 0.32))
        inferred = "light" if luminance(panel) > 0.45 else "dark"
        return (inferred if mode == "auto" else mode), panel, text, dim, accent, sel, f"matugen-{use_mode}"
    raise ValueError(f"unknown external palette '{spec}'")


# ---------------------------------------------------------------- palette
class Palette:
    """All colors of one built theme (RGB tuples) plus the solved panel opacity."""
    FIELDS = ("mode", "panel", "alpha", "text", "dim", "accent", "sel_fill", "sel_text",
              "bar_bg", "bar_fg", "bar_text", "badge_text", "name")

    def __init__(self, **kw):
        for f in self.FIELDS:
            setattr(self, f, kw.get(f))

    def worst_case_contrasts(self, lo, hi):
        res = {}
        for label, col in (("text", self.text), ("dim", self.dim), ("accent", self.accent)):
            res[label] = min(contrast(col, blend(self.panel, self.alpha, bg)) for bg in (lo, hi))
        return res


def safe_tint(panel, tint, foreground, amount, target):
    """Limit accent coverage over a row. Return an opaque RGB for the text area."""
    for step in range(round(amount * 255), -1, -1):
        color = tuple(round(v) for v in mix(panel, tint, step / 255))
        if contrast(foreground, color) >= target:
            return color
    return panel


def _push(color, bg_list, target, toward):
    """Move `color` toward `toward` (white or black) until it reaches `target`
    contrast against every color in bg_list. Returns the adjusted color."""
    col = tuple(color)
    for step in range(0, 101):
        c = mix(color, toward, step / 100)
        if min(contrast(c, b) for b in bg_list) >= target:
            return tuple(int(round(v)) for v in c)
        col = c
    return tuple(int(round(v)) for v in col)


def _auto_base(hue, mode):
    if mode == "dark":
        return dict(panel=hls(hue, 0.06, 0.40), text=hls(hue, 0.94, 0.20),
                    dim=hls(hue, 0.80, 0.14), accent=hls(hue, 0.62, 0.85),
                    sel=hls(hue, 0.30, 0.70))
    return dict(panel=hls(hue, 0.93, 0.50), text=hls(hue, 0.10, 0.35),
                dim=hls(hue, 0.28, 0.25), accent=hls(hue, 0.30, 0.85),
                sel=hls(hue, 0.82, 0.60))


def choose_mode(requested, stats):
    if requested in ("dark", "light"):
        return requested
    luma = stats.mean_luma
    if luma is None:
        return "dark"
    return "light" if luma > 0.55 else "dark"


def resolve_preset(name, mode):
    """Return the concrete PRESETS key for `name` given the final mode."""
    if name in PRESETS:
        return name
    dark_key, light_key = FAMILIES[name]
    return light_key if mode == "light" else dark_key


def selection_ink(style, pal):
    """Text over the stretched center column of the GRUB focus artwork."""
    if style in ("keycap", "slash", "ticket", "cursor"):
        return pal.badge_text  # Highest contrast against the opaque accent.
    return pal.sel_text if style in ("filled", "pill") else pal.text


def build_palette(colors="auto", mode="auto", accent=None, min_opacity=0.9, stats=None, backdrop_extremes=None):
    """Solve a complete palette.

    colors             'auto', a preset/family name, or 'pywal[:path]' / 'matugen[:path]'
    mode               'auto' | 'dark' | 'light' (auto = follow wallpaper brightness)
    accent             optional '#rrggbb' override
    stats              ImageStats of the wallpaper (None = unknown image -> worst case)
    backdrop_extremes  optional (lo, hi) override (e.g. from pre-blurred frosted glass crop)
    """
    stats = stats or unknown_stats()
    lo, hi = backdrop_extremes if backdrop_extremes is not None else stats.extremes()
    forced_mode = mode
    if colors != "auto" and colors in PRESETS and mode == "auto":
        forced_mode = PRESETS[colors][0]
    final_mode = choose_mode(forced_mode, stats)

    if colors == "auto":
        hue = stats.hue
        hue = DEFAULT_HUE if hue is None else hue
        base = _auto_base(hue, final_mode)
        panel, text, dim, acc, sel = (base[k] for k in ("panel", "text", "dim", "accent", "sel"))
        name = "auto"
    elif colors == "pywal" or colors == "matugen" or colors.startswith(("pywal:", "matugen:")):
        final_mode, panel, text, dim, acc, sel, name = load_external_palette(colors, final_mode)
    else:
        key = resolve_preset(colors, final_mode)
        pm, bg, fg, dm, ac, sl = PRESETS[key]
        final_mode = pm
        panel, text, dim, acc, sel = (parse_hex(v) for v in (bg, fg, dm, ac, sl))
        name = key
    if accent:
        acc = parse_hex(accent)

    toward = (255, 255, 255) if final_mode == "dark" else (0, 0, 0)
    text = _push(text, [panel], TARGET_TEXT + 1, toward)
    dim = _push(dim, [panel], TARGET_SOFT + 0.5, toward)
    acc = _push(acc, [panel], TARGET_SOFT + 0.5, toward)

    alpha = 1.0
    start = int(round(max(0.0, min(1.0, min_opacity)) * 100))
    for pct in range(start, 101):
        a = pct / 100
        # Test quantized pixels as well as the nominal opacity reported in metadata.
        pixel_alpha = round(255 * a) / 255
        unders = [blend(panel, a, bg) for bg in (lo, hi)]
        unders += [tuple(round(v) for v in blend(panel, pixel_alpha, bg)) for bg in (lo, hi)]
        if (min(contrast(text, u) for u in unders) >= TARGET_TEXT + 0.05
                and min(contrast(dim, u) for u in unders) >= TARGET_SOFT + 0.05
                and min(contrast(acc, u) for u in unders) >= TARGET_SOFT + 0.05):
            alpha = a
            break

    sel_fill = sel
    under_sel = blend(sel_fill, 0.94, blend(panel, alpha, hi if final_mode == "dark" else lo))
    cands = [text, (255, 255, 255), (0, 0, 0)]
    sel_text = max(cands, key=lambda c: contrast(c, under_sel))
    for _ in range(40):
        if contrast(sel_text, blend(sel_fill, 0.94, panel)) >= TARGET_SOFT + 0.5:
            break
        sel_fill = mix(sel_fill, (0, 0, 0) if sel_text == (255, 255, 255) else (255, 255, 255), 0.06)
        sel_fill = tuple(int(round(v)) for v in sel_fill)
    sel_text = max(cands, key=lambda c: contrast(c, blend(sel_fill, 0.94, panel)))

    bar_bg = tuple(int(round(v)) for v in mix(panel, toward, 0.12))
    bar_fg = sel_fill
    bar_text = max(cands, key=lambda c: min(contrast(c, bar_fg), contrast(c, bar_bg)))
    badge_text = max([(255, 255, 255), (0, 0, 0), panel], key=lambda c: contrast(c, acc))
    return Palette(mode=final_mode, panel=panel, alpha=alpha, text=text, dim=dim, accent=acc,
                   sel_fill=sel_fill, sel_text=sel_text, bar_bg=bar_bg, bar_fg=bar_fg,
                   bar_text=bar_text, badge_text=badge_text, name=name)
