"""Offline preview: composites the built theme the way GRUB will draw it,
using the same PNG assets and PF2 glyph bitmaps."""
import math
from pathlib import Path

from . import colors, config, cp437, wallpapers
from .pngio import iter_png_rows, iter_resize_cover, read_png, resize_cover, resize_rgba_contain, write_png

SAMPLE = [("Ubuntu", "ubuntu"), ("Advanced options for Ubuntu", "submenu"),
          ("Windows Boot Manager (on /dev/nvme0n1p1)", "windows"),
          ("UEFI Firmware Settings", "efi"), ("Restart", "restart"), ("Shutdown", "shutdown")]


REFIND_SAMPLE = [("Ubuntu", "ubuntu"), ("Arch Linux", "arch"), ("Fedora", "fedora"),
                 ("Windows Boot Manager", "windows"), ("macOS", "macos")]

# Fixed, offline fixtures for checking clipping and long menus in Studio.
EXTRA_SAMPLE = [(f"Ubuntu snapshot {i:02d} with Linux 6.8.0-generic (recovery mode) "
                 "on the encrypted system partition /dev/nvme0n1p3", "ubuntu")
                for i in range(1, 49)]


def sample_start(selected, count, rows):
    return max(0, min(count, selected + 1) - rows)


def fast_size(w, h):
    """Share the aspect ratio and minimum height across Studio and bundle covers."""
    factor = min(1, max(960 / w, config.MIN_H / h))
    return round(w * factor), round(h * factor)


def load_jpeg_preview(result, tmp):
    """Use a disposable converted image for CLI display, preserving the native JPEG."""
    jpeg = result.out / "background.jpg"
    if result.rows is not None or not jpeg.is_file():
        return
    converted = wallpapers.convert_to_png(jpeg, Path(tmp) / "display.png")
    if converted is None:
        result.warnings.append("JPEG preview unavailable. Install ImageMagick or ffmpeg, or use PNG.")
        return
    w, h, rows = iter_png_rows(converted)
    if (w, h) != (result.W, result.H):
        rows = iter_resize_cover(w, h, rows, result.W, result.H, stretch=result.bootloader == "limine")
    result.rows = list(rows)


def _canvas(result):
    if result.rows is not None:
        return [bytearray(r) for r in result.rows]
    background = result.out / "background.png"
    if background.is_file():
        return read_png(background)[2]
    line = (bytes(result.palettes[0].panel) + b"\xff") * result.W
    return [bytearray(line) for _ in range(result.H)]


def _menu_box(result, x, y, w, h, pitch, rows, start, horizontal=False):
    """Studio click targets follow the same clipped window as the compositor."""
    W, H = result.W, result.H
    result.menu_box = dict(x=x / W, y=y / H, w=w / W, h=h / H,
                           pitch=pitch / (W if horizontal else H),
                           rows=rows, start=start, horizontal=horizontal)


def _fit_cells(text, cells):
    if len(text) <= cells:
        return text
    return text[:max(0, cells - 3)] + "." * min(3, max(0, cells))


def _over(dst, x, y, src_rows, sw, sh, W, H, opacity=1.0):
    left, right = max(0, -x), min(sw, W - x)
    if left >= right:
        return
    start, stop = left * 4, right * 4
    for j in range(max(0, -y), min(sh, H - y)):
        srow, drow = src_rows[j], dst[y + j]
        alphas = srow[start + 3:stop:4]
        if not alphas.strip(b"\0"):
            continue
        if opacity == 1.0 and alphas.count(255) == right - left:
            # Copy the three channels in bulk without changing the destination alpha.
            for c in range(3):
                drow[x * 4 + start + c:x * 4 + stop:4] = srow[start + c:stop:4]
            continue
        for i in range(start, stop, 4):
            a = srow[i + 3] * opacity / 255
            if a <= 0:
                continue
            o = x * 4 + i
            if a >= 0.999:
                drow[o:o + 3] = srow[i:i + 3]
            else:
                for c in range(3):
                    drow[o + c] = int(srow[i + c] * a + drow[o + c] * (1 - a) + 0.5)


def _fill(dst, x, y, w, h, color, W, H, alpha=1.0):
    left, right = max(0, x), min(W, x + w)
    if left >= right or alpha <= 0:
        return
    # One lookup per possible channel value instead of three float blends per pixel.
    if alpha == 1:
        solid = [bytes([v]) * (right - left) for v in color[:3]]
    else:
        tables = [bytes(int(v * alpha + old * (1 - alpha) + 0.5) for old in range(256))
                  for v in color[:3]]
    for yy in range(max(0, y), min(H, y + h)):
        row = dst[yy]
        for c in range(3):
            span = slice(left * 4 + c, right * 4, 4)
            row[span] = solid[c] if alpha == 1 else row[span].translate(tables[c])


def _text(dst, font, text, x, baseline, color, W, H, right=None):
    pen = x
    for ch in text:
        g = font.glyph(ord(ch))
        if not g:
            continue
        w, h, xo, yo, dw, bits = g
        if right is not None and pen + max(dw, xo+w) > right:
            break
        gx, gy = pen + xo, baseline - yo - h
        for j in range(h):
            yy = gy + j
            if not 0 <= yy < H:
                continue
            for i in range(w):
                k = j * w + i
                if bits[k >> 3] & (0x80 >> (k & 7)):
                    xx = gx + i
                    if 0 <= xx < W:
                        dst[yy][xx * 4:xx * 4 + 3] = bytes(color)
        pen += dw


def _aligned_x(font, text, x, w, align):
    tw = font.width(text)
    return x + max(0, (w - tw) // 2) if align == "center" else x


def _bmp_text(dst, text, x, y, color, W, H, scale=1, use_custom_os_glyphs=False):
    """Draw UTF-8 string using 8x16 CP437 (plus optional custom 8x16 OS pixel glyphs)."""
    pen = x
    step = 8 * scale
    cbytes = bytes(color[:3])
    for ch in text:
        bm = cp437.glyph_bitmap_for_char(ch, use_custom_os_glyphs=use_custom_os_glyphs)
        for ry in range(16):
            byte_v = bm[ry]
            if not byte_v:
                continue
            for rx in range(8):
                if not ((byte_v >> (7 - rx)) & 1):
                    continue
                for sy in range(scale):
                    yy = y + ry * scale + sy
                    if not (0 <= yy < H):
                        continue
                    row = dst[yy]
                    for sx in range(scale):
                        xx = pen + rx * scale + sx
                        if 0 <= xx < W:
                            row[xx * 4:xx * 4 + 3] = cbytes
        pen += step
    return pen - x


def _nine(theme_dir, prefix, w, h):
    """Assemble a 9-slice image of size w x h from <prefix>_{nw,n,...}.png."""
    parts = {}
    for k in ("nw", "n", "ne", "w", "c", "e", "sw", "s", "se"):
        pw, ph, rows = read_png(Path(theme_dir) / f"{prefix}_{k}.png")
        parts[k] = (pw, ph, rows)
    cw, ce = parts["nw"][0], parts["ne"][0]
    ct, cb = parts["nw"][1], parts["sw"][1]
    out = [bytearray(w * 4) for _ in range(h)]

    def put(key, x0, y0, tw, th):
        sw_, sh_, rows = parts[key]
        for j in range(th):
            sr = rows[min(sh_ - 1, j * sh_ // max(1, th))]
            if sw_ == 1 or sw_ == tw:
                out[y0 + j][x0 * 4:(x0 + tw) * 4] = sr * tw if sw_ == 1 else sr
            else:
                for i in range(tw):
                    si = i * sw_ // tw
                    out[y0 + j][(x0 + i) * 4:(x0 + i) * 4 + 4] = sr[si * 4:si * 4 + 4]

    mh = max(0, h - ct - cb)
    mw = max(0, w - cw - ce)
    put("nw", 0, 0, cw, ct); put("n", cw, 0, mw, ct); put("ne", w - ce, 0, ce, ct)
    put("w", 0, ct, cw, mh); put("c", cw, ct, mw, mh); put("e", w - ce, ct, ce, mh)
    put("sw", 0, h - cb, cw, cb); put("s", cw, h - cb, mw, cb); put("se", w - ce, h - cb, ce, cb)
    return out


def _scaled_icon(path, size):
    w, h, rows = read_png(path)
    if w == h == size:
        return rows
    return resize_rgba_contain(w, h, rows, size, size)


def grub_text_bounds(layout):
    """Horizontal room for a title, relative to the start of the menu."""
    item = layout.item
    left = 2 * item.pad + (item.icon + item.space + 2 if item.icon > 0 else 4)
    return left, layout.menu.w - layout.scroll_w - item.pad


def render_grub(result, cfg, out_png, selected=0, scale=1.0, entries=None, compress_level=9):
    """Render GRUB2 built theme the way GRUB draws it."""
    L, pal = result.layout, result.palettes[0]
    W, H = result.W, result.H
    theme = result.out
    dst = _canvas(result)
    pw_, ph_, prow = read_png(theme / "panel.png")
    _over(dst, L.x0 - L.shadow, L.y0 - L.shadow, prow, pw_, ph_, W, H)
    del prow

    if L.emblem and (theme / "hero.png").is_file():
        hw, hh, hrow = read_png(theme / "hero.png")
        _over(dst, L.x0 + L.emblem.x, L.y0 + L.emblem.y, hrow, hw, hh, W, H)

    fm, fs, fb = result.pf2["main"], result.pf2["small"], result.pf2["big"]
    if L.title:
        t = L.title
        tcol = pal.text if L.kind == "terminal" else pal.accent
        _text(dst, fb, t.text, L.x0 + _aligned_x(fb, t.text, t.x, t.w, t.align),
              L.y0 + t.y + int(fb.ascent + (fb.maxh - fb.line_height()) / 2 + 2), tcol, W, H,
              right=L.x0 + t.x + t.w)

    it = L.item
    entries = entries or SAMPLE
    selected = max(0, min(len(entries) - 1, selected))
    text_left, sw = grub_text_bounds(L)
    start = sample_start(selected, len(entries), L.menu.rows)
    sx, top = L.x0 + L.menu.x, L.y0 + L.menu.y
    _menu_box(result, sx + it.pad, top, sw, L.menu.h, it.pitch, L.menu.rows, start)
    if len(entries) > L.menu.rows:
        height = L.menu.h
        thumb = min(height, max(8, round(height * L.menu.rows / len(entries))))
        offset = round((height - thumb) * start / (len(entries) - L.menu.rows))
        for part, y, h in (("frame", top, height), ("thumb", top + offset, thumb)):
            track = _nine(theme, "scrollbar_" + part, L.scroll_w, h)
            _over(dst, sx + L.menu.w - L.scroll_w, y, track, L.scroll_w, h, W, H)
    card = None
    icons = {}
    for i, (name, cls) in enumerate(entries[start:start + L.menu.rows]):
        sy = top + i * it.pitch
        sel = i + start == selected
        base = sy + it.pad + (it.h - fm.line_height()) // 2 + fm.ascent
        if sel:
            box = _nine(theme, "select", sw, it.h + 2 * it.pad)
            _over(dst, sx + it.pad, sy, box, sw, it.h + 2 * it.pad, W, H)
        elif L.menu.use_cards and (theme / "item_c.png").is_file():
            if card is None:
                card = _nine(theme, "item", sw, it.h + 2 * it.pad)
            _over(dst, sx + it.pad, sy, card, sw, it.h + 2 * it.pad, W, H)
        if it.icon > 0:
            icon = theme / "icons" / f"{cls}.png"
            if icon.is_file():
                if cls not in icons:
                    icons[cls] = _scaled_icon(icon, it.icon)
                _over(dst, sx + 2 * it.pad, base - fm.ascent - (it.icon - fm.line_height()) // 2,
                      icons[cls], it.icon, it.icon, W, H)
        tcol = colors.selection_ink(cfg.selection, pal) if sel else pal.text
        _text(dst, fm, name, sx + text_left, base, tcol, W, H, right=sx + sw)

    shown_timeout = 10 if cfg.timeout is None else cfg.timeout
    if L.bar and shown_timeout > 0:
        b = L.bar
        bx, by = L.x0 + b.x, L.y0 + b.y
        if b.style == "circular":
            if (theme / "circle_center.png").is_file():
                cw, ch, crow = read_png(theme / "circle_center.png")
                _over(dst, bx + (b.w - cw) // 2, by + (b.h - ch) // 2, crow, cw, ch, W, H)
            if (theme / "circle_tick.png").is_file():
                tw, th, trow = read_png(theme / "circle_tick.png")
                rad = min(b.w, b.h) / 2 - max(tw, th) / 2
                cx_, cy_ = bx + b.w / 2, by + b.h / 2
                for k in range(60):
                    ang = math.radians(-90 + k * 6)
                    tx = int(round(cx_ + rad * math.cos(ang) - tw / 2))
                    ty = int(round(cy_ + rad * math.sin(ang) - th / 2))
                    _over(dst, tx, ty, trow, tw, th, W, H)
            txt = str(shown_timeout)
            _text(dst, fs, txt, bx + (b.w - fs.width(txt)) // 2,
                  by + (b.h - fs.line_height()) // 2 + fs.ascent, pal.text, W, H)
        elif b.style == "pill-text":
            txt = f"Booting highlighted entry in {shown_timeout} seconds"
            align = "left" if L.kind in ("terminal", "vignette", "fade") else "center"
            _text(dst, fs, txt, _aligned_x(fs, txt, bx, b.w, align),
                  by + (b.h - fs.line_height()) // 2 + fs.ascent, pal.accent, W, H, right=bx + b.w)
        else:
            _fill(dst, bx, by, b.w, b.h, pal.accent, W, H)
            _fill(dst, bx + 1, by + 1, b.w - 2, b.h - 2, pal.bar_fg, W, H)
            txt = f"The highlighted entry will boot in {shown_timeout} seconds"
            _text(dst, fs, txt, _aligned_x(fs, txt, bx, b.w, "center"),
                  by + (b.h - fs.line_height()) // 2 + fs.ascent, pal.bar_text, W, H, right=bx + b.w)

    if L.foot:
        f = L.foot
        _text(dst, fs, f.text, L.x0 + _aligned_x(fs, f.text, f.x, f.w, f.align),
              L.y0 + f.y + int(fs.ascent + (fs.maxh - fs.line_height()) / 2 + 2), pal.dim, W, H,
              right=L.x0 + f.x + f.w)

    if scale != 1.0:
        dst = resize_cover(W, H, dst, int(W * scale), int(H * scale))
        W, H = int(W * scale), int(H * scale)
    write_png(out_png, W, H, dst, compress_level=compress_level)
    return out_png


def _strip_label(dst, strip, cell, text, y, W, H):
    """Compose an rEFInd label from the same 96-cell font shipped with the theme."""
    cw, ch = cell
    label = _fit_cells(text, max(0, W // cw - 2))
    x = (W - cw * len(label)) // 2
    for char in label:
        idx = ord(char) - 32 if " " <= char <= "~" else 95
        glyph = [row[idx * cw * 4:(idx + 1) * cw * 4] for row in strip]
        _over(dst, x, y, glyph, cw, ch, W, H)
        x += cw


def render_refind(result, cfg, out_png, selected=0, scale=1.0, entries=None, compress_level=9):
    """Approximate rEFInd's horizontal menu using the generated banner, tiles and font."""
    from .bootloaders import refind as ref_mod

    L, theme = result.layout, result.out
    W, H = result.W, result.H
    dst = _canvas(result)
    items = entries or REFIND_SAMPLE
    big_s, small_s = L.big_size, L.small_size
    tile = big_s + 16
    gap = max(16, int(round(34 * L.u)))
    step = tile + gap
    capacity = max(1, (W - gap) // step)
    selected = max(0, min(len(items) - 1, selected))
    start = sample_start(selected, len(items), capacity)
    shown = items[start:start + capacity]
    row_w = len(shown) * step - gap
    x_start = (W - row_w) // 2
    y_icons = max(0, int(H * 0.42) - tile // 2)
    _menu_box(result, x_start, y_icons, row_w, tile, step, len(shown), start, horizontal=True)

    cls_to_ref = {}
    for key, cls in ref_mod.REFIND_ICON_MAP.items():
        cls_to_ref.setdefault(cls, key)
    cls_to_ref["mac"] = "os_mac"
    icons = {}
    for i, (_, cls) in enumerate(shown):
        tx = x_start + i * step
        if i + start == selected:
            sw, sh, srows = read_png(theme / "selection_big.png")
            _over(dst, tx + (tile - sw) // 2, y_icons + (tile - sh) // 2, srows, sw, sh, W, H)
        ref_key = cls_to_ref.get(cls, "os_linux")
        icon = theme / "icons" / f"{ref_key}.png"
        if not icon.is_file():
            icon = theme / "icons" / "os_linux.png"
        if icon.is_file():
            if icon not in icons:
                icons[icon] = _scaled_icon(icon, big_s)
            _over(dst, tx + 8, y_icons + 8, icons[icon], big_s, big_s, W, H)

    strip = read_png(theme / "font.png")[2]
    label_y = y_icons + tile + max(3, int(12 * L.u))
    _strip_label(dst, strip, L.font_cell, items[selected][0], label_y, W, H)
    funcs = ["func_firmware", "func_reset", "func_shutdown"]
    f_step = small_s + 24
    fx0 = (W - (len(funcs) * f_step - 24)) // 2
    fy0 = max(int(H * 0.72), label_y + L.font_cell[1] + 4)
    for k, fn in enumerate(funcs):
        fp = theme / "icons" / f"{fn}.png"
        if fp.is_file() and fy0 + small_s <= H:
            _over(dst, fx0 + k * f_step, fy0, _scaled_icon(fp, small_s), small_s, small_s, W, H)

    foot_y = fy0 + small_s + max(4, int(24 * L.u))
    if cfg.write_timeout and (cfg.timeout or 0) > 0 and foot_y + L.font_cell[1] <= H:
        _strip_label(dst, strip, L.font_cell, f"Booting in {cfg.timeout}s", foot_y, W, H)

    if scale != 1.0:
        dst = resize_cover(W, H, dst, int(W * scale), int(H * scale))
        W, H = int(W * scale), int(H * scale)
    write_png(out_png, W, H, dst, compress_level=compress_level)
    return out_png


def render_limine(result, cfg, out_png, selected=0, scale=1.0, entries=None, compress_level=9):
    """Approximate Limine's menu using the generated terminal settings and CP437 glyphs."""
    from .bootloaders import limine as lim_mod

    L, pal = result.layout, result.palettes[0]
    W, H = result.W, result.H
    dst = _canvas(result)
    px, py, pw, ph = L.x0, L.y0, L.pw, L.ph
    u, b_scale = L.u, L.font_scale
    use_os_glyphs = cfg.limine_icons == "pixel-glyph"
    _fill(dst, px, py, pw, ph, pal.panel, W, H, alpha=L.background_alpha)
    cell_w, cell_h = 8 * b_scale, 16 * b_scale
    inset = max(4, int(round(16 * u)))
    list_x = px + inset + cell_w
    cells = max(1, (pw - 2 * (inset + cell_w)) // cell_w)
    row_h = cell_h + max(4, int(round(14 * u)))
    top, bottom = py + inset, py + ph - inset

    # Reserve space for branding and help only if a complete entry will still fit.
    if bottom - top >= 2 * row_h:
        branding = _fit_cells(cfg.title.strip() or "Bootloom", cells)
        _bmp_text(dst, branding, list_x, top, pal.accent, W, H,
                  scale=b_scale, use_custom_os_glyphs=use_os_glyphs)
        top += row_h
        _fill(dst, px + inset, top - 2, pw - 2 * inset, 1, pal.dim, W, H, alpha=0.5)
    if bottom - top >= 2 * row_h:
        hint = "Enter: Boot"
        if cfg.write_timeout and (cfg.timeout or 0) > 0:
            hint += f"  |  Timeout: {cfg.timeout}s"
        bottom -= row_h
        _bmp_text(dst, _fit_cells(hint, cells), list_x, bottom + row_h - cell_h,
                  pal.dim, W, H, scale=b_scale)

    raw_items = entries or SAMPLE
    max_rows = max(1, min(len(raw_items), (bottom - top) // row_h))
    selected = max(0, min(len(raw_items) - 1, selected))
    start = sample_start(selected, len(raw_items), max_rows)
    for i, (title, _) in enumerate(raw_items[start:start + max_rows]):
        marker = lim_mod.resolve_entry_marker(title, cfg)
        disp = f"{marker} {title}" if marker else title
        ry = top + i * row_h
        if i + start == selected:
            _fill(dst, px + inset, ry, pw - 2 * inset, row_h, pal.sel_fill, W, H)
            tcol = pal.sel_text
        else:
            tcol = pal.text
        _bmp_text(dst, _fit_cells(disp, cells), list_x, ry + (row_h - cell_h) // 2, tcol, W, H,
                  scale=b_scale, use_custom_os_glyphs=use_os_glyphs)

    _menu_box(result, px + inset, top, pw - 2 * inset, max_rows * row_h, row_h, max_rows, start)

    if scale != 1.0:
        dst = resize_cover(W, H, dst, int(W * scale), int(H * scale))
        W, H = int(W * scale), int(H * scale)
    write_png(out_png, W, H, dst, compress_level=compress_level)
    return out_png


def render(result, cfg, out_png, selected=0, scale=1.0, entries=None, compress_level=9):
    """Render offline preview dispatched by resolved graphical bootloader."""
    bl = getattr(result, "bootloader", "grub")
    if bl == "refind":
        return render_refind(result, cfg, out_png, selected=selected, scale=scale, entries=entries, compress_level=compress_level)
    if bl == "limine":
        return render_limine(result, cfg, out_png, selected=selected, scale=scale, entries=entries, compress_level=compress_level)
    return render_grub(result, cfg, out_png, selected=selected, scale=scale, entries=entries, compress_level=compress_level)
