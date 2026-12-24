"""Curated beginner starter packs combining layout, surface style, palette, and font."""

def _framed(description, layout, frame, palette, selection, title, font, *,
           icons="none", progress="pill-text", surface="solid", title_font="", footer="default",
           radius=0, opacity=100, scale=1.0):
    return dict(description=description, wallpaper="builtin:solid", layout=layout, frame=frame,
                colors=palette, selection=selection, title=title, font=font, title_font=title_font,
                font_scale=scale, footer=footer, progress_style=progress, panel_style=surface,
                panel_radius=radius, min_opacity=opacity, panel_border=0, panel_shadow=0,
                icon_style=icons, icon_pack="builtin", blur_radius=0, dividers=False,
                mode="auto", accent="")


STARTER_PACKS = {
    "neon-arcade": _framed("Striped arcade cabinet and raised keys",
                          "cards", "cabinet", "arcade-dark", "keycap", "S E L E C T   S Y S T E M",
                          "space-mono", icons="glass", progress="bar", scale=1.05,
                          footer="UP / DOWN    SELECT         ENTER    START"),
    "cut-paper": _framed("Print-style menu with diagonal ribbons",
                        "editorial", "poster", "print-light", "slash", "TAKE FLIGHT", "inter",
                        footer="UP / DOWN    Choose       ENTER    Boot", scale=1.12),
    "orbital-dawn": _framed("Precision flight display with a targeting reticle",
                           "clean-minimal", "scope", "orbit-dark", "reticle", "ORBIT   /   09",
                           "geist-mono", icons="outline", progress="circular", opacity=45,
                           footer="Select destination     [ENTER] Launch"),
    "echo-station": _framed("Phosphor monitor with scan lines",
                           "box", "receiver", "phosphor-dark", "phosphor", "ECHO   //   STATION 04",
                           "ibm-plex-mono", progress="bar", surface="crt", radius=18,
                           footer="[UP / DOWN] Tune      [ENTER] Boot      [C] Console"),
    "last-express": _framed("Departure board with perforated tickets",
                           "right", "station", "linen-light", "ticket", "Departures", "ubuntu",
                           icons="brand", footer="Up / Down    Select      Enter    Board", scale=1.08),
    "moonlit-vault": _framed("Gold filigree and a jeweled selection",
                            "box", "filigree", "vesper-dark", "relic", "The Moonlit Vault",
                            "noto-sans", title_font="pirata-one", radius=12, opacity=87,
                            footer="Choose a path     /     Enter to begin", scale=1.17),
    "blue-setup": _framed("Double-line firmware screen and reverse-video cursor",
                         "box", "bios", "firmware-dark", "cursor", "Boot Device Selection",
                         "dejavu-sans-mono", footer="Enter = Boot     E = Edit     C = Console"),

    "frosted-nord": {
        "description": "Translucent frosted-glass box with Nord colors, pill selection & circular countdown",
        "layout": "box",
        "panel_style": "frosted",
        "blur_radius": 20,
        "panel_radius": 20,
        "panel_border": 1,
        "panel_shadow": 20,
        "min_opacity": 56,
        "colors": "nord",
        "selection": "pill",
        "progress_style": "circular",
        "icon_style": "mono-badge",
        "icon_pack": "refind-nord",
        "font": "inter",
        "dividers": True,
    },
    "cyber-cards": {
        "description": "Floating entry cards directly over the wallpaper with Tokyo Night glow",
        "layout": "cards",
        "panel_style": "transparent",
        "blur_radius": 14,
        "panel_radius": 14,
        "panel_border": 1,
        "panel_shadow": 14,
        "min_opacity": 76,
        "colors": "tokyo-night",
        "selection": "glow",
        "progress_style": "bar",
        "icon_style": "tinted",
        "icon_pack": "cyberpunk",
        "font": "jetbrains-mono",
        "dividers": False,
    },
    "retro-crt": {
        "description": "Tiling terminal window with scanlines, bracket highlight & Gruvbox palette",
        "layout": "terminal",
        "panel_style": "crt",
        "blur_radius": 0,
        "panel_radius": 8,
        "panel_border": 2,
        "panel_shadow": 16,
        "min_opacity": 92,
        "colors": "gruvbox-dark",
        "selection": "bracket",
        "progress_style": "pill-text",
        "icon_style": "none",
        "icon_pack": "fallout",
        "font": "ibm-plex-mono",
        "title": "bootloom@grub:~#",
        "dividers": True,
    },
    "split-tokyo": {
        "description": "50/50 split hero emblem showcase + frosted menu card in Tokyo Night",
        "layout": "split",
        "panel_style": "frosted",
        "blur_radius": 18,
        "panel_radius": 20,
        "panel_border": 2,
        "panel_shadow": 18,
        "min_opacity": 62,
        "colors": "tokyo-night",
        "selection": "stripe",
        "progress_style": "bar",
        "icon_style": "brand",
        "icon_pack": "catppuccin-pastel",
        "font": "geist-mono",
        "dividers": True,
    },
    "minimal-kanagawa": {
        "description": "Clean iconless typography inspired by Matter with Kanagawa palette",
        "layout": "clean-minimal",
        "panel_style": "transparent",
        "blur_radius": 0,
        "panel_radius": 0,
        "panel_border": 0,
        "panel_shadow": 0,
        "min_opacity": 72,
        "colors": "kanagawa",
        "selection": "stripe",
        "progress_style": "pill-text",
        "icon_style": "none",
        "icon_pack": "minimal-white",
        "font": "ubuntu",
        "dividers": False,
    },
    "macos-dock": {
        "description": "Compact bottom floating dock with Catppuccin glass & circular countdown",
        "layout": "dock",
        "panel_style": "frosted",
        "blur_radius": 22,
        "panel_radius": 24,
        "panel_border": 1,
        "panel_shadow": 20,
        "min_opacity": 58,
        "colors": "catppuccin",
        "selection": "pill",
        "progress_style": "circular",
        "icon_style": "brand",
        "icon_pack": "whitesur",
        "font": "inter",
        "dividers": False,
    },
    "everforest-glass": {
        "description": "Full-height frosted sidebar with Everforest palette and gradient highlight",
        "layout": "left",
        "panel_style": "glass",
        "blur_radius": 16,
        "panel_radius": 0,
        "panel_border": 2,
        "panel_shadow": 0,
        "min_opacity": 62,
        "colors": "everforest",
        "selection": "gradient",
        "progress_style": "bar",
        "icon_style": "outline",
        "icon_pack": "breeze",
        "font": "fira-code",
        "dividers": True,
    },
}


FRAMED_PACKS = tuple(key for key, spec in STARTER_PACKS.items() if "frame" in spec)


def apply_pack(cfg, name):
    """Apply visual settings only. Framed packs start on a neutral canvas."""
    if name not in STARTER_PACKS:
        raise ValueError(f"unknown starter preset '{name}'. Choose: {', '.join(sorted(STARTER_PACKS))}")
    pack = STARTER_PACKS[name]
    # Reset untouched frame captions and typography when switching to a classic.
    if cfg.preset in FRAMED_PACKS and name not in FRAMED_PACKS:
        from .config import Config
        original = STARTER_PACKS[cfg.preset]
        defaults = Config()
        for k in ("title", "footer", "title_font", "font_scale"):
            if getattr(cfg, k) == original[k]:
                setattr(cfg, k, getattr(defaults, k))
    cfg.frame = "none"
    for k, v in pack.items():
        if k == "description":
            continue
        setattr(cfg, k, v)
    cfg.preset = name
    return cfg
