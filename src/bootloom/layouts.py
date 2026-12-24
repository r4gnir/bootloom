"""Layout geometry. Everything is designed on a 1920x1080 grid and scaled by
u = min(W/1920, H/1080), so the same layout works from 720p to 4K and on 16:10.

Row pitch rule (verified against real GRUB in the emulator): rows repeat every
item_height + item_spacing, and the selection art extends item_padding above
and below its row. So item_spacing = 2*item_padding + gap keeps rows from
overlapping.
"""
from types import SimpleNamespace as NS

LAYOUT_BASE = {
    #                 kind        pw    ph   anchor   my  main small big  item_h pad title_y mx  bar_w align   min_rows
    "box":           dict(kind="box", pw=960, ph=640, ax="c", ay="c", my=0, sizes=(28, 18, 34), item_h=40, pad=10,
                          title_y=16, mx=50, bar_w=760, align="center", min_rows=5),
    "bottom":        dict(kind="box", pw=1300, ph=430, ax="c", ay="b", my=50, sizes=(24, 18, 30), item_h=34, pad=9,
                          title_y=14, mx=50, bar_w=800, align="center", min_rows=3),
    "left":          dict(kind="sidebar", pw=780, ph=None, ax="l", ay="t", my=0, sizes=(24, 18, 34), item_h=34, pad=9,
                          title_y=70, mx=30, bar_w=600, align="center", min_rows=6),
    "right":         dict(kind="sidebar", pw=780, ph=None, ax="r", ay="t", my=0, sizes=(24, 18, 34), item_h=34, pad=9,
                          title_y=70, mx=30, bar_w=600, align="center", min_rows=6),
    "minimal":       dict(kind="fade", pw=1000, ph=None, ax="l", ay="t", my=0, sizes=(24, 18, 34), item_h=34, pad=9,
                          title_y=120, mx=60, bar_w=560, align="left", min_rows=6),
    "cards":         dict(kind="cards", pw=940, ph=680, ax="c", ay="c", my=0, sizes=(25, 18, 34), item_h=42, pad=11,
                          title_y=18, mx=44, bar_w=760, align="center", min_rows=5),
    "split":         dict(kind="split", pw=1280, ph=660, ax="c", ay="c", my=0, sizes=(24, 18, 32), item_h=38, pad=10,
                          title_y=36, mx=44, bar_w=640, align="left", min_rows=5),
    "terminal":      dict(kind="terminal", pw=980, ph=640, ax="c", ay="c", my=0, sizes=(24, 17, 22), item_h=36, pad=8,
                          title_y=10, mx=42, bar_w=820, align="left", min_rows=6),
    "dock":          dict(kind="dock", pw=1160, ph=440, ax="c", ay="b", my=38, sizes=(23, 17, 28), item_h=38, pad=10,
                          title_y=16, mx=44, bar_w=780, align="center", min_rows=4),
    "clean-minimal": dict(kind="vignette", pw=860, ph=None, ax="l", ay="t", my=0, sizes=(26, 18, 36), item_h=36, pad=9,
                          title_y=110, mx=72, bar_w=540, align="left", min_rows=6),
    "editorial":     dict(kind="box", pw=1030, ph=730, ax="l", ay="c", my=0, sizes=(25, 17, 52), item_h=35, pad=8,
                          title_y=64, mx=84, bar_w=660, align="left", min_rows=5),
    "rail":          dict(kind="sidebar", pw=850, ph=None, ax="r", ay="t", my=0, sizes=(24, 17, 33), item_h=51, pad=12,
                          title_y=112, mx=44, bar_w=660, align="left", min_rows=5),
    "dashboard":     dict(kind="split", pw=1570, ph=710, ax="c", ay="c", my=0, sizes=(26, 18, 30), item_h=48, pad=13,
                          title_y=32, mx=48, bar_w=780, align="left", min_rows=5),
    "cinematic":     dict(kind="box", pw=1800, ph=340, ax="c", ay="b", my=58, sizes=(24, 17, 36), item_h=33, pad=8,
                          title_y=32, mx=46, bar_w=564, align="left", min_rows=3),
    "blueprint":     dict(kind="box", pw=1200, ph=770, ax="c", ay="c", my=0, sizes=(26, 18, 32), item_h=40, pad=10,
                          title_y=62, mx=108, bar_w=784, align="left", min_rows=5),
    "showcase":      dict(kind="cards", pw=1140, ph=850, ax="c", ay="c", my=0, sizes=(30, 18, 42), item_h=70, pad=15,
                          title_y=36, mx=62, bar_w=780, align="center", min_rows=4),
}


def scale_factor(W, H):
    return min(W / 1920, H / 1080)


def font_sizes(cfg, W, H):
    """(main, small, big) pixel sizes for this config and resolution."""
    B = LAYOUT_BASE[cfg.layout]
    u = scale_factor(W, H)
    main, small, big = B["sizes"]
    if cfg.frame == "filigree" and cfg.layout == "box":
        big = 58
    return tuple(max(10, int(round(s * u * cfg.font_scale))) for s in (main, small, big))


def compute(cfg, W, H, measure=None, warnings=None):
    """Return a layout object with every number in pixels."""
    warnings = warnings if warnings is not None else []
    B = LAYOUT_BASE[cfg.layout]
    kind = B["kind"]
    u = scale_factor(W, H)
    fs = cfg.font_scale
    r = lambda v: max(1, int(round(v * u)))
    main, small, big = font_sizes(cfg, W, H)
    item_h = max(r(B["item_h"]), int(round(main * 1.4)))
    paired = cfg.selection in ("keycap", "slash", "ticket")
    # Match the fixed-width row ends to the padding outside the label/icon area.
    cap = {"keycap": 18, "slash": 26, "ticket": 24, "relic": 20,
           "cursor": 12, "reticle": 16, "phosphor": 14}.get(cfg.selection)
    pad = r(max(B["pad"], cap or 0))
    gap = r(10 if paired else 8 if kind in ("cards", "dock") else 6)
    sp = 2 * pad + gap
    pitch = item_h + sp
    icon = 0 if cfg.icon_style == "none" else item_h
    icon_space = 0 if cfg.icon_style == "none" else r(36 if cfg.layout in ("rail", "showcase") else 18)
    pw = min(r(B["pw"]), int(W * 0.96))
    # Leave room for versioned kernel titles (including Fedora's BLS entries)
    # in the default menu. Framed presets retain their original composition.
    if cfg.layout == "box" and cfg.frame == "none":
        pw = min(r(1160), int(W * .96))
    mx = r(B["mx"])
    if cfg.frame == "scope" and cfg.layout == "clean-minimal":
        pw = min(r(1000), int(W * .96))
    left_aligned = B["align"] == "left"

    cinema = cfg.layout == "cinematic"
    split_x = int(round(pw * 0.36)) if kind == "split" else 0
    if cinema:
        # A wide lower third. Keep title, countdown and help in a separate column.
        split_x = int(pw * 0.415)
    menu_x = (split_x + mx) if kind == "split" else mx
    inner_w = (pw - menu_x - mx) if kind == "split" else (pw - 2 * mx)

    if cinema:
        menu_x, inner_w = split_x + mx, pw - split_x - 2 * mx
    header_h = max(r(44), int(round(big * 1.9))) if kind == "terminal" else 0
    title = cfg.title.strip()
    caption_w = split_x - 2 * mx if cinema else inner_w
    foot = cfg.footer_text(fit=(lambda t: measure(t, "small") <= caption_w) if measure else None)
    if foot is not None and measure and measure(foot, "small") > caption_w:
        warnings.append("footer text is wider than the panel and will be cut off")
    title_max_w = (split_x - r(36)) if kind == "split" else (pw - mx * 2 if kind != "terminal" else pw - r(130))
    if cinema:
        title_max_w = caption_w
    if title and measure and measure(title, "big") > max(60, title_max_w):
        warnings.append("title is wider than the panel and will be cut off")

    # ---- vertical stack (panel-local coordinates)
    top = r(B["title_y"])
    if cfg.frame == "station" and cfg.layout == "right":
        top = r(96)
    if cinema:
        title_pos = r(44) if title else None
        menu_y, divs = r(25), []
    elif kind == "terminal":
        title_pos = max(4, (header_h - int(round(big * 1.2))) // 2) if title else None
        menu_y = header_h + r(22)
        divs = []
    elif kind == "split":
        title_pos = None
        menu_y = r(34)
        divs = []
    elif title:
        th = int(round(big * 1.35))
        title_pos = top
        div_top = title_pos + th + r(16)
        menu_y = div_top + r(20)
        divs = [div_top]
    else:
        title_pos, divs = None, []
        menu_y = top + r(24) if not B["ph"] and kind not in ("box", "cards", "dock") else r(30)

    pstyle = cfg.effective_progress_style()
    if pstyle == "circular":
        bar_h = max(48, int(round(r(68) * min(fs, 1.15))))
    elif pstyle == "pill-text":
        bar_h = max(20, int(round(small * 1.7)))
    elif pstyle == "bar":
        bar_h = max(14, int(round(r(28) * min(fs, 1.2))))
    else:
        bar_h = 0
    foot_h = int(round(small * 1.5))
    bm = r(24)

    def bottom_stack(ph_val):
        y = ph_val - bm
        pos = {}
        if foot is not None:
            y -= foot_h
            pos["foot"] = y
            y -= r(14)
        if pstyle != "none":
            y -= bar_h
            pos["bar"] = y
            y -= r(14)
        if (foot is not None or pstyle != "none") and kind != "cards":
            y -= 2
            pos["div"] = y
            y -= r(18)
        if cinema:
            pos.pop("div", None)
            pos["menu_bottom"] = pos.get("bar", pos.get("foot", ph_val - bm)) - r(12)
        else:
            pos["menu_bottom"] = y
        return pos

    ph = r(B["ph"]) if B["ph"] else H
    pos = bottom_stack(ph)
    is_compact = B["ph"] is not None
    # Compact panels can grow below to fit the final pitch. A full-height
    # sidebar has a fixed bottom edge, so reserve that pitch in full.
    rows = (pos["menu_bottom"] - menu_y + (sp if is_compact else 0)) // pitch
    if is_compact and rows < B["min_rows"]:
        ph += (B["min_rows"] - rows) * pitch
        ph = min(ph, int(H * 0.96))
        pos = bottom_stack(ph)
        rows = (pos["menu_bottom"] - menu_y + sp) // pitch
    rows = max(3, rows)
    menu_h = rows * pitch
    if "div" in pos:
        divs.append(pos["div"])
    if is_compact:
        used_bottom = menu_y + menu_h
        spare = pos["menu_bottom"] - used_bottom
        if spare > pitch // 2 or spare < 0:
            ph -= spare
            pos = bottom_stack(ph)
            divs = ([divs[0]] if (title and not cinema and kind not in ("terminal", "split", "cards")) else []) + (
                [pos["div"]] if "div" in pos else [])

    if cinema:
        divs = []
    bar_w = bar_h if pstyle == "circular" else min(r(B["bar_w"]), inner_w)
    if pstyle == "circular":
        bar_x = menu_x + (inner_w - bar_w) // 2 if kind == "split" else (pw - bar_w) // 2
    elif left_aligned:
        bar_x = menu_x + r(10)
    else:
        bar_x = menu_x + (inner_w - bar_w) // 2

    if cinema:
        bar_w = min(bar_w, caption_w)
        bar_x = mx
    if kind == "terminal":
        title_ns = None if title_pos is None else NS(
            x=r(84), y=title_pos, w=max(60, pw - r(110)), align="left", text=title)
    elif kind == "split":
        emblem_sz = min(r(156), max(64, int(split_x * 0.48)))
        emblem_y = max(r(40), (ph - emblem_sz - (int(round(big * 1.6)) if title else 0)) // 2)
        title_ns = None if not title else NS(
            x=r(20), y=emblem_y + emblem_sz + r(22), w=max(60, split_x - r(40)), align="center", text=title)
    else:
        emblem_sz = emblem_y = 0
        title_ns = None if title_pos is None else NS(
            x=(0 if not left_aligned else mx + r(10)), y=title_pos,
            w=(pw if not left_aligned else pw - mx - r(10)), align=B["align"], text=title)

    if kind != "split":
        emblem_sz = emblem_y = 0

    eff_pstyle = cfg.effective_panel_style()
    can_shadow = is_compact and eff_pstyle != "transparent" and cfg.panel_shadow > 0
    shadow = r(cfg.panel_shadow) if can_shadow else 0

    foot_x = menu_x + (r(10) if left_aligned else 0)
    foot_w = (inner_w - r(10)) if left_aligned else (inner_w if kind == "split" else pw)
    foot_align = B["align"] if kind != "split" else "center"

    if cinema:
        foot_w = caption_w
        if title_ns:
            title_ns.x, title_ns.w = mx, caption_w
    dots = []
    if kind == "terminal":
        dot_y = header_h / 2.0
        dot_r = max(4.0, r(6))
        dots = [(r(22), dot_y, dot_r, (243, 139, 168)),
                (r(44), dot_y, dot_r, (249, 226, 175)),
                (r(66), dot_y, dot_r, (166, 227, 161))]

    # GRUB and the preview consume the same geometry, including detached margins.
    L = NS(
        layout=cfg.layout, kind=kind, pw=pw, ph=ph, ax=B["ax"], ay=B["ay"], my=r(B["my"]),
        W=W, H=H, u=u, sizes=(main, small, big),
        item=NS(h=item_h, pad=pad, sp=sp, icon=icon, space=icon_space, pitch=pitch),
        title=title_ns,
        menu=NS(x=menu_x, y=menu_y, w=inner_w, h=menu_h, rows=rows, use_cards=(paired or kind in ("cards", "dock") or cfg.layout == "dashboard")),
        bar=None if pstyle == "none" else NS(
            style=pstyle, x=bar_x, y=pos["bar"], w=bar_w, h=bar_h),
        foot=None if foot is None else NS(
            x=foot_x if kind == "split" else (mx + r(10) if left_aligned else 0),
            y=pos["foot"],
            w=foot_w,
            align=foot_align, text=foot),
        emblem=None if kind != "split" else NS(
            x=(split_x - emblem_sz) // 2, y=emblem_y, size=emblem_sz),
        split_x=split_x,
        header_h=header_h,
        dots=dots,
        divs=divs, sel_r=max(4, r(cap) if cap else min(r(12), pad + 4)),
        sel_bw=max(1, r(2)), stripe=max(3, r(5)),
        scroll_w=max(8, r(14)),
        div_inset=r(40) if is_compact else r(30),
        solid_until=min(pw - 1, max(menu_x + inner_w, foot_x + foot_w)),
        shadow=shadow,
        foot_h=foot_h,
        panel_style=eff_pstyle,
    )
    # A frame can be combined with any layout, font and custom caption.
    # Reserve the actual text span so short headings still have room for trim.
    L.frame_clearance = []
    if cfg.frame != "none":
        for part in (L.menu, L.bar):
            if part:
                L.frame_clearance.append((part.x, part.y, part.w, part.h))
        for label, face, height in ((L.title, "big", round(big * 1.4)), (L.foot, "small", foot_h)):
            if label:
                width = measure(label.text, face) if measure else round(len(label.text) * height * .46)
                left = label.x + ((label.w - width) // 2 if label.align == "center" else 0)
                L.frame_clearance.append((left - r(10), label.y, width + 2*r(10), height + 2))
    L.x0 = 0 if L.ax == "l" else ((W - pw) // 2 if L.ax == "c" else W - pw)
    if cfg.layout == "editorial":
        L.x0 = min(r(104), max(0, W - pw))
    L.y0 = 0 if L.ay == "t" else ((H - ph) // 2 if L.ay == "c" else H - ph - L.my)
    if cfg.frame == "filigree" and cfg.layout == "box":
        L.y0 = min(H - ph, L.y0 + r(86))
    zx0 = L.x0 + L.menu.x - 10
    zx1 = L.x0 + L.menu.x + L.menu.w + 10
    zy0 = L.y0 + (L.title.y if L.title else L.menu.y)
    zy1 = L.y0 + (L.foot.y + foot_h if L.foot else (L.bar.y + L.bar.h if L.bar else L.menu.y + L.menu.h))
    L.zone = (max(0, zx0), max(0, zy0), min(W, zx1), min(H, zy1))
    if cinema or kind == "split":
        L.zone = (L.x0, L.y0, L.x0 + pw, L.y0 + ph)
    return L


def pos_expr(L, lx, ly):
    """Panel-local (lx, ly) -> GRUB position expressions (relative to the screen)."""
    if L.ax == "l":
        x = f"{lx + L.x0}"
    elif L.ax == "c":
        x = f"50%{lx - L.pw // 2:+d}"
    else:
        x = f"100%{lx - L.pw:+d}"
    if L.ay == "t":
        y = f"{ly}"
    elif L.ay == "c":
        y = f"50%{ly + L.y0 - L.H // 2:+d}"
    else:
        y = f"100%{ly - L.ph - L.my:+d}"
    return x, y
