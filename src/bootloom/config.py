"""theme.conf: one INI file holding every option (shareable, cleanly validated)."""
import configparser
import re
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Optional

from . import colors, cp437, fonts, icons, presets

BOOTLOADERS = ("auto", "grub", "refind", "limine")
LIMINE_ICONS = ("default", "ascii-badge", "cp437", "pixel-glyph")
LIMINE_SCOPES = ("same", "per-os")
LAYOUTS = ("box", "left", "right", "bottom", "minimal", "cards", "split", "terminal", "dock", "clean-minimal",
           "editorial", "rail", "dashboard", "cinematic", "blueprint", "showcase")
SELECTIONS = ("filled", "outline", "stripe", "underline", "pill", "glow", "bracket", "gradient",
              "keycap", "slash", "reticle", "phosphor", "ticket", "relic", "cursor")
FRAMES = ("none", "cabinet", "poster", "scope", "receiver", "station", "filigree", "bios")
PANEL_STYLES = ("auto", "solid", "frosted", "glass", "shadow", "crt", "transparent")
PROGRESS_STYLES = ("auto", "bar", "circular", "pill-text", "none")
MODES = ("auto", "dark", "light")
RES_ALIASES = {"4k": "3840x2160", "2k": "2560x1440", "1080p": "1920x1080", "720p": "1280x720"}

TITLE_MAX_LEN = 14
TITLE_PATTERN = r"^[A-Za-z0-9 _.:-]{0,14}$"
TITLE_ALLOWED_DESC = "letters, digits, spaces, and - _ . :"
SAFE_TITLE_RE = re.compile(TITLE_PATTERN)
SAFE_TEXT = re.compile(r'^[^"\\\x00-\x1f\x7f]{0,80}$')
SAFE_NAME = re.compile(r"^[^'\\\x00-\x1f\x7f]{1,80}$")
SAFE_BADGE = re.compile(r"^[^'\"\x00-\x1f\x7f]{0,16}$")
CLASS_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,40}$")
RES_RE = re.compile(r"^(\d{2,4})x(\d{2,4})$")
MIN_W, MIN_H = 640, 480            # tests lower these to build tiny fixtures

THEME_KEYS = tuple((
    "preset layout frame panel_style blur_radius panel_shadow colors mode accent "
    "font title_font font_scale resolution min_opacity selection refind_tile_transparency "
    "panel_radius panel_border dividers icon_style icon_pack title footer "
    "progress_bar progress_style wallpaper"
).split())
GRUB_KEYS = ("timeout", "enable_os_prober", "default_entry", "remember_last", "flatten_submenus", "hide_recovery")
BOOT_KEYS = ("bootloader",) + GRUB_KEYS + ("limine_icons", "limine_scope", "limine_symbol")
SECURITY_KEYS = ("lock_user",)


class ConfigError(ValueError):
    def __init__(self, message, *, field=None):
        super().__init__(message)
        self.field = field


def normalize_legacy_title(raw):
    """Map legacy titles into the strict 14-char allowlist for non-breaking upgrades."""
    text = str(raw or "").strip()
    if text == "Select Operating System":
        return "Select System"
    cleaned = re.sub(r"[^A-Za-z0-9 _.:-]+", " ", text)
    cleaned = re.sub(r" {2,}", " ", cleaned).strip()
    return cleaned[:TITLE_MAX_LEN].rstrip()


@dataclass
class Config:
    preset: str = ""
    layout: str = "box"
    frame: str = "none"
    panel_style: str = "auto"
    blur_radius: int = 18
    panel_shadow: int = 16
    colors: str = "auto"
    mode: str = "auto"
    accent: str = ""
    font: str = fonts.DEFAULT_FONT
    title_font: str = ""
    font_scale: float = 1.0
    resolution: str = "1920x1080"        # 'WxH', 'auto', or alias (4k/2k/1080p/720p)
    min_opacity: int = 90
    refind_tile_transparency: int = -1  # -1 keeps the selected style's native fill
    selection: str = "filled"
    panel_radius: int = 18
    panel_border: int = 2
    dividers: bool = True
    icon_style: str = "brand"
    icon_pack: str = "tela-color"
    title: str = "Select System"
    footer: str = "default"              # default | none | custom text
    progress_bar: bool = True
    progress_style: str = "auto"         # auto | bar | circular | pill-text | none
    wallpaper: str = "background.png"    # a file, or a folder (random one per grub-mkconfig)
    # [boot] / [grub]
    bootloader: str = "auto"             # auto | grub | refind | limine
    timeout: Optional[int] = None        # None ('keep') preserves system timeout; 0..3600 overrides
    enable_os_prober: bool = False
    default_entry: str = "keep"          # 'keep', index (incl. '0'), 'saved', or entry title/id
    remember_last: bool = False
    flatten_submenus: bool = False
    hide_recovery: bool = False
    limine_icons: str = "default"        # default | ascii-badge | cp437 | pixel-glyph
    limine_scope: str = "same"           # same | per-os
    limine_symbol: str = ""              # single badge/symbol when limine_scope == 'same' (empty = unset)
    # [security]
    lock_user: str = "admin"
    names: dict = field(default_factory=dict)          # [names]         entry title -> new title
    icon_map: dict = field(default_factory=dict)       # [icons]         menu class -> png path
    hide_entries: dict = field(default_factory=dict)   # [hide]          entry prefix -> bool
    limine_badges: dict = field(default_factory=dict)  # [limine_badges] OS class -> marker/symbol
    base_dir: Path = field(default_factory=Path.cwd)
    # Kept for caller compatibility; explicit values now use 'keep' vs concrete literals.
    explicit_boot: tuple = field(default=(), repr=False, compare=False)

    @property
    def write_timeout(self):
        return self.timeout is not None

    @property
    def write_default(self):
        return self.remember_last or self.default_entry.strip().lower() != "keep"

    # ------------------------------------------------------------------
    def effective_progress_style(self):
        if self.progress_style != "auto":
            return self.progress_style
        return "bar" if self.progress_bar else "none"

    def effective_panel_style(self):
        if self.panel_style != "auto":
            return self.panel_style
        if self.layout == "terminal":
            return "crt"
        if self.layout in ("cards", "clean-minimal"):
            return "transparent"
        if self.layout in ("split", "dock", "cinematic", "showcase"):
            return "frosted"
        return "solid"

    def size(self, auto=(1920, 1080)):
        res = RES_ALIASES.get(self.resolution.lower(), self.resolution)
        if res == "auto":
            return auto
        m = RES_RE.match(res)
        return int(m.group(1)), int(m.group(2))

    def validate(self):
        def need(cond, msg, *, field=None):
            if not cond:
                raise ConfigError(msg, field=field)
        if self.preset:
            need(self.preset in presets.STARTER_PACKS,
                 f"preset must be one of: {', '.join(sorted(presets.STARTER_PACKS))}")
        need(self.layout in LAYOUTS, f"layout must be one of: {', '.join(LAYOUTS)}")
        need(self.panel_style in PANEL_STYLES, f"panel_style must be one of: {', '.join(PANEL_STYLES)}")
        need(0 <= self.blur_radius <= 40, "blur_radius must be 0-40")
        need(0 <= self.panel_shadow <= 32, "panel_shadow must be 0-32")
        need(colors.is_valid_color_spec(self.colors),
             f"colors must be one of: {', '.join(colors.COLOR_CHOICES)}, or pywal[:path] / matugen[:path]")
        need(self.mode in MODES, f"mode must be one of: {', '.join(MODES)}")
        if self.accent:
            try:
                colors.parse_hex(self.accent)
            except ValueError as e:
                raise ConfigError(f"accent: {e}")
        need(0.7 <= self.font_scale <= 1.4, "font_scale must be between 0.7 and 1.4")
        res = RES_ALIASES.get(self.resolution.lower(), self.resolution)
        if res != "auto":
            m = RES_RE.match(res)
            need(bool(m), "resolution must look like 1920x1080, 4k/2k/1080p/720p, or 'auto'")
            w, h = int(m.group(1)), int(m.group(2))
            need(MIN_W <= w <= 7680 and MIN_H <= h <= 4320, f"resolution must be between {MIN_W}x{MIN_H} and 7680x4320")
        need(0 <= self.min_opacity <= 100, "min_opacity must be 0-100")
        need(-1 <= self.refind_tile_transparency <= 100, "refind_tile_transparency must be -1 or 0-100")
        need(self.frame in FRAMES, f"frame must be one of: {', '.join(FRAMES)}")
        need(self.selection in SELECTIONS, f"selection must be one of: {', '.join(SELECTIONS)}")
        need(0 <= self.panel_radius <= 40, "panel_radius must be 0-40")
        need(0 <= self.panel_border <= 8, "panel_border must be 0-8")
        need(self.icon_style in icons.STYLES, f"icon_style must be one of: {', '.join(icons.STYLES)}")
        from . import iconpacks
        self.icon_pack = (self.icon_pack or "tela-color").strip().lower()
        need(bool(re.match(r"^[a-z0-9][a-z0-9._-]{0,63}$", self.icon_pack)), "icon_pack contains invalid characters")
        if self.icon_pack not in ("builtin", "auto"):
            try:
                iconpacks.find_pack_dir(self.icon_pack, base_dir=self.base_dir)
            except iconpacks.IconPackError as e:
                raise ConfigError(str(e))
        need(self.progress_style in PROGRESS_STYLES, f"progress_style must be one of: {', '.join(PROGRESS_STYLES)}")
        need(bool(SAFE_TITLE_RE.fullmatch(self.title)),
             f"title: max {TITLE_MAX_LEN} characters; only {TITLE_ALLOWED_DESC} are allowed", field="title")
        need(bool(SAFE_TEXT.match(self.footer)),
             'footer: max 80 chars, no double quotes, backslashes or control characters', field="footer")
        need(self.bootloader in BOOTLOADERS, f"bootloader must be one of: {', '.join(BOOTLOADERS)}")
        need(self.limine_icons in LIMINE_ICONS, f"limine_icons must be one of: {', '.join(LIMINE_ICONS)}")
        need(self.limine_scope in LIMINE_SCOPES, f"limine_scope must be one of: {', '.join(LIMINE_SCOPES)}")
        need(bool(SAFE_BADGE.match(self.limine_symbol)), "limine_symbol: max 16 chars, no quotes or control characters")
        if self.limine_icons == "cp437" and self.limine_symbol.strip():
            try:
                self.limine_symbol = cp437.normalize_cp437_symbol(self.limine_symbol)
            except ValueError as e:
                raise ConfigError(f"limine_symbol: {e}")
        elif self.limine_icons == "pixel-glyph" and self.limine_symbol.strip():
            k = self.limine_symbol.strip().lower()
            need(k in cp437.PIXEL_GLYPH_MAP,
                 f"limine_symbol in pixel-glyph mode must be one of: {', '.join(sorted(cp437.PIXEL_GLYPH_MAP))}")
            self.limine_symbol = k
        if self.timeout is not None:
            need(type(self.timeout) is int and 0 <= self.timeout <= 3600,
                 "timeout must be 'keep' or 0-3600 seconds", field="timeout")
        need(bool(SAFE_TEXT.match(self.default_entry)) and len(self.default_entry.strip()) > 0,
             "default_entry must be 'keep', a number, 'saved', or a safe entry title/id", field="default_entry")
        need(bool(re.match(r"^[A-Za-z_][A-Za-z0-9_-]{0,30}$", self.lock_user)), "lock_user: letters, digits, _ and - only")
        for k, v in self.names.items():
            need(bool(SAFE_NAME.match(k)) and bool(SAFE_NAME.match(v)),
                 f"[names] '{k}': titles may not contain single quotes, backslashes or control characters")
        for k in self.icon_map:
            need(bool(CLASS_RE.match(k)), f"[icons] '{k}' is not a valid menu class (lowercase letters, digits, - _ .)")
        for k in self.hide_entries:
            need(bool(SAFE_NAME.match(k)), f"[hide] '{k}': patterns may not contain single quotes, backslashes or control characters")
        norm_badges = {}
        for k, v in self.limine_badges.items():
            kk = k.strip().lower()
            vv = str(v).strip()
            need(bool(CLASS_RE.match(kk)), f"[limine_badges] '{k}' is not a valid OS class")
            need(bool(SAFE_BADGE.match(vv)), f"[limine_badges] '{k}': marker too long or contains unsafe characters")
            if vv and self.limine_icons == "cp437":
                try:
                    vv = cp437.normalize_cp437_symbol(vv)
                except ValueError as e:
                    raise ConfigError(f"[limine_badges] '{k}': {e}")
            elif vv and self.limine_icons == "pixel-glyph":
                need(vv.lower() in cp437.PIXEL_GLYPH_MAP,
                     f"[limine_badges] '{k}': pixel-glyph must be one of {', '.join(sorted(cp437.PIXEL_GLYPH_MAP))}")
                vv = vv.lower()
            norm_badges[kk] = vv
        self.limine_badges = norm_badges
        return self

    def footer_text(self, fit=None):
        """None = no footer. `fit(text)->bool` picks the longest default that fits."""
        if self.footer.lower() == "none":
            return None
        if self.footer.lower() != "default":
            return self.footer
        long_ = "Up/Down: select     Enter: boot     E: edit     C: command line"
        short = "Up/Down: select    Enter: boot    E: edit    C: console"
        tiny = "Enter: boot    E: edit    C: console"
        for t in (long_, short, tiny):
            if fit is None or fit(t):
                return t
        return tiny


_BOOL = {"1": True, "true": True, "yes": True, "on": True, "0": False, "false": False, "no": False, "off": False}


def _conv(name, typ, raw):
    raw = raw.strip()
    if name == "timeout" and raw.lower() in ("keep", "auto", ""):
        return None
    if name == "default_entry" and raw.lower() == "keep":
        return "keep"
    if typ is bool:
        if raw.lower() not in _BOOL:
            raise ConfigError(f"{name}: expected true/false, got '{raw}'", field=name)
        return _BOOL[raw.lower()]
    if typ is int:
        try:
            return int(raw)
        except ValueError:
            raise ConfigError(f"{name}: expected a whole number, got '{raw}'", field=name)
    if typ is float:
        try:
            return float(raw)
        except ValueError:
            raise ConfigError(f"{name}: expected a number, got '{raw}'", field=name)
    return raw


def _field_typ(name, raw_type):
    if name == "timeout":
        return int
    if raw_type in ("int", int):
        return int
    if raw_type in ("float", float):
        return float
    if raw_type in ("bool", bool):
        return bool
    return str


def parse(text, base_dir=None):
    cp = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=None)
    cp.optionxform = str
    try:
        cp.read_string(text)
    except configparser.Error as e:
        raise ConfigError(f"cannot parse theme.conf: {e}")
    cfg = Config(base_dir=Path(base_dir) if base_dir else Path.cwd())
    types = {f.name: f.type for f in fields(Config)}

    # If preset is specified in [theme], apply pack defaults first so explicit lines override it
    if cp.has_section("theme") and cp.has_option("theme", "preset"):
        pname = cp.get("theme", "preset").strip()
        if pname:
            if pname not in presets.STARTER_PACKS:
                raise ConfigError(f"[theme] unknown preset '{pname}'. Known: {', '.join(sorted(presets.STARTER_PACKS))}")
            presets.apply_pack(cfg, pname)

    sections = {"theme": THEME_KEYS, "boot": BOOT_KEYS, "grub": BOOT_KEYS, "security": SECURITY_KEYS}
    for sec, keys in sections.items():
        if not cp.has_section(sec):
            continue
        for k, v in cp.items(sec):
            if k not in keys:
                raise ConfigError(f"[{sec}] unknown option '{k}'. Known: {', '.join(keys)}")
            typ = _field_typ(k, types[k])
            setattr(cfg, k, _conv(k, typ, v))
    if cp.has_section("names"):
        cfg.names = {k: v.strip() for k, v in cp.items("names")}
    if cp.has_section("icons"):
        cfg.icon_map = {k.strip().lower(): v.strip() for k, v in cp.items("icons")}
    if cp.has_section("hide"):
        cfg.hide_entries = {k.strip(): _conv(f"[hide] {k}", bool, v) for k, v in cp.items("hide")}
    if cp.has_section("limine_badges"):
        cfg.limine_badges = {k.strip().lower(): v.strip() for k, v in cp.items("limine_badges")}
    unknown = [s for s in cp.sections() if s not in ("theme", "boot", "grub", "security", "names", "icons", "hide", "limine_badges")]
    if unknown:
        raise ConfigError(f"unknown section [{unknown[0]}]")
    return cfg.validate()


def set_option(cfg, key, raw):
    """Apply one KEY=VALUE override (same conversion and validation as the file)."""
    key = key.strip()
    types = {f.name: f.type for f in fields(Config)}
    simple = list(THEME_KEYS) + list(BOOT_KEYS) + list(SECURITY_KEYS)
    if key not in simple:
        raise ConfigError(f"--set: unknown option '{key}'. Known: {', '.join(simple)}")
    if key == "preset":
        val = raw.strip()
        if val:
            if val not in presets.STARTER_PACKS:
                raise ConfigError(f"preset must be one of: {', '.join(sorted(presets.STARTER_PACKS))}")
            presets.apply_pack(cfg, val)
        else:
            cfg.preset = ""
        return cfg.validate()
    t = _field_typ(key, types[key])
    setattr(cfg, key, _conv(key, t, raw))
    if key in ("timeout", "default_entry") and key not in cfg.explicit_boot:
        cfg.explicit_boot += (key,)
    return cfg.validate()


def load(path):
    p = Path(path)
    return parse(p.read_text(encoding="utf-8"), base_dir=p.resolve().parent)


APPEARANCE_KEYS = tuple(k for k in THEME_KEYS if k != "resolution")


def with_appearance(current, design):
    from dataclasses import replace
    visual = {k: getattr(design, k) for k in APPEARANCE_KEYS}
    return replace(current, **visual, icon_map=dict(design.icon_map)).validate()


def dump(cfg, *, appearance=False):
    """Serialize back to theme.conf text (comments are not preserved)."""
    b = lambda v: "true" if v else "false"
    lines = ["[theme]"]
    for k in (APPEARANCE_KEYS if appearance else THEME_KEYS):
        v = getattr(cfg, k)
        if k == "preset" and not v:
            continue
        if k == "refind_tile_transparency" and v == -1:
            continue
        # Keep legacy appearances readable by releases without the frame option.
        if k == "frame" and v == "none" and "frame" not in presets.STARTER_PACKS.get(cfg.preset, {}):
            continue
        lines.append(f"{k} = {'keep' if (k == 'timeout' and v is None) else (b(v) if isinstance(v, bool) else v)}")
    if appearance:
        if cfg.icon_map:
            lines += ["", "[icons]"] + [f"{k} = {v}" for k, v in cfg.icon_map.items()]
        return "\n".join(lines) + "\n"
    lines += ["", "[boot]"]
    for k in BOOT_KEYS:
        v = getattr(cfg, k)
        if k in ("limine_icons", "limine_scope", "limine_symbol") and cfg.bootloader == "grub":
            continue
        if k == "limine_symbol" and not v and cfg.bootloader == "auto":
            continue
        if k in ("limine_icons", "limine_scope") and cfg.bootloader == "auto" and v == ("default" if k == "limine_icons" else "same") and not cfg.limine_symbol and not cfg.limine_badges:
            continue
        lines.append(f"{k} = {'keep' if (k == 'timeout' and v is None) else (b(v) if isinstance(v, bool) else v)}")
    lines += ["", "[security]", f"lock_user = {cfg.lock_user}"]
    if cfg.names:
        lines += ["", "[names]"] + [f"{k} = {v}" for k, v in cfg.names.items()]
    if cfg.icon_map:
        lines += ["", "[icons]"] + [f"{k} = {v}" for k, v in cfg.icon_map.items()]
    if cfg.hide_entries:
        lines += ["", "[hide]"] + [f"{k} = {b(v)}" for k, v in cfg.hide_entries.items()]
    if cfg.limine_badges:
        lines += ["", "[limine_badges]"] + [f"{k} = {v}" for k, v in cfg.limine_badges.items()]
    return "\n".join(lines) + "\n"
