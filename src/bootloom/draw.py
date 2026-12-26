"""Raster helpers: blurred glass panels, shadows, terminal chrome, cards, 9-slice art, circular progress."""
from itertools import accumulate
import math

from .pngio import write_png


# ------------------------------------------------------------- blur & crop
def crop_rows(bg_rows, W, H, x0, y0, w, h):
    """Safely extract w x h RGBA rows from full-screen bg_rows at (x0, y0)."""
    out = []
    for j in range(h):
        sy = max(0, min(H - 1, y0 + j))
        src = bg_rows[sy]
        if 0 <= x0 and x0 + w <= W:
            out.append(src[x0 * 4:(x0 + w) * 4])
        else:
            row = bytearray(w * 4)
            for i in range(w):
                sx = max(0, min(W - 1, x0 + i))
                row[i * 4:i * 4 + 4] = src[sx * 4:sx * 4 + 4]
            out.append(bytes(row))
    return out


def _box_1d(vals, length, r):
    """1D horizontal/vertical symmetric box blur using C-accelerated prefix sums."""
    if r <= 0 or length <= 1:
        return vals
    pad_l = [vals[0]] * r
    pad_r = [vals[-1]] * r
    padded = pad_l + vals + pad_r
    pref = [0] + list(accumulate(padded))
    span = 2 * r + 1
    return [(pref[i + span] - pref[i]) // span for i in range(length)]


def box_blur_rows(rows, w, h, radius):
    """Fast 3-pass separable box blur (Gaussian approximation) returning w x h RGB byte rows."""
    if radius <= 0 or w < 2 or h < 2:
        return [b"".join(r[i:i+3] for i in range(0, len(r), 4)) if len(r) == w * 4 else r for r in rows]

    ds = 4 if (radius >= 12 and w >= 128 and h >= 128) else (2 if (radius >= 6 and w >= 64 and h >= 64) else 1)
    if ds > 1:
        dw, dh = max(2, w // ds), max(2, h // ds)
        grid = [[0] * dw for _ in range(3 * dh)]
        for dy in range(dh):
            y0, y1 = dy * h // dh, max(dy * h // dh + 1, (dy + 1) * h // dh)
            cnt_y = y1 - y0
            for dx in range(dw):
                x0, x1 = dx * w // dw, max(dx * w // dw + 1, (dx + 1) * w // dw)
                cnt = cnt_y * (x1 - x0)
                sr = sg = sb = 0
                for sy in range(y0, y1):
                    row = rows[sy]
                    for sx in range(x0, x1):
                        o = sx * 4
                        sr += row[o]
                        sg += row[o + 1]
                        sb += row[o + 2]
                grid[dy][dx] = sr // cnt
                grid[dh + dy][dx] = sg // cnt
                grid[2 * dh + dy][dx] = sb // cnt
        br = max(1, int(round(radius / ds)))
    else:
        dw, dh = w, h
        grid = [[0] * dw for _ in range(3 * dh)]
        for y in range(dh):
            row = rows[y]
            grid[y] = list(row[0::4])
            grid[dh + y] = list(row[1::4])
            grid[2 * dh + y] = list(row[2::4])
        br = max(1, int(radius))

    for _ in range(3):
        for ch_off in (0, dh, 2 * dh):
            for y in range(dh):
                grid[ch_off + y] = _box_1d(grid[ch_off + y], dw, br)
            for x in range(dw):
                col = [grid[ch_off + y][x] for y in range(dh)]
                blurred = _box_1d(col, dh, br)
                for y in range(dh):
                    grid[ch_off + y][x] = blurred[y]

    if ds == 1:
        out = []
        for y in range(h):
            row = bytearray(w * 3)
            row[0::3] = bytes(grid[y])
            row[1::3] = bytes(grid[dh + y])
            row[2::3] = bytes(grid[2 * dh + y])
            out.append(bytes(row))
        return out

    # Bilinear upscale back to w x h
    x_map = []
    for x in range(w):
        fx = (x + 0.5) * dw / w - 0.5
        i0 = max(0, min(dw - 1, int(math.floor(fx))))
        i1 = min(dw - 1, i0 + 1)
        tx = max(0.0, min(1.0, fx - i0))
        x_map.append((i0, i1, tx, 1.0 - tx))

    out = []
    for y in range(h):
        fy = (y + 0.5) * dh / h - 0.5
        j0 = max(0, min(dh - 1, int(math.floor(fy))))
        j1 = min(dh - 1, j0 + 1)
        ty = max(0.0, min(1.0, fy - j0))
        iy = 1.0 - ty
        row = bytearray(w * 3)
        for c in range(3):
            r0 = grid[c * dh + j0]
            r1 = grid[c * dh + j1]
            for x, (i0, i1, tx, ix) in enumerate(x_map):
                top = r0[i0] * ix + r0[i1] * tx
                bot = r1[i0] * ix + r1[i1] * tx
                row[x * 3 + c] = max(0, min(255, int(top * iy + bot * ty + 0.5)))
        out.append(bytes(row))
    return out


# ------------------------------------------------------------- drop shadows
def add_shadow(panel_rows, w, h, r, shadow, max_alpha=125):
    """Expand (w x h) RGBA panel_rows by `shadow` px on every side with a smooth drop shadow."""
    if shadow <= 0:
        return panel_rows
    tw, th = w + 2 * shadow, h + 2 * shadow
    r = max(0, min(r, w // 2, h // 2))
    dy = max(1, shadow // 5)
    lut = [int(round(max_alpha * ((1.0 - d / shadow) ** 2))) for d in range(shadow + 2)]

    def shadow_alpha(px, py):
        # Distance from point (px, py) in panel-space [0..w] x [0..h] to rounded rect
        cx = r if px < r else (w - r if px > w - r else px)
        cy = r if py < r else (h - r if py > h - r else py)
        if (px < r or px > w - r) and (py < r or py > h - r):
            d = math.hypot(px - cx, py - cy) - r
        else:
            dx = max(0.0, -px, px - w)
            dy_ = max(0.0, -py, py - h)
            d = math.hypot(dx, dy_)
        if d <= 0:
            return lut[0]
        if d >= shadow:
            return 0
        idx = int(d)
        frac = d - idx
        return int(lut[idx] * (1.0 - frac) + lut[min(shadow + 1, idx + 1)] * frac)

    out = []
    for ty in range(th):
        y = ty - shadow
        in_y = 0 <= y < h
        src = panel_rows[y] if in_y else None
        # Fast inner copy for straight middle rows well inside [shadow+r, shadow+h-r]
        if in_y and r <= y < h - r:
            left_s = b"".join(bytes((0, 0, 0, shadow_alpha(tx - shadow + 0.5, y - dy + 0.5))) for tx in range(shadow))
            right_s = b"".join(bytes((0, 0, 0, shadow_alpha(tx - shadow + 0.5, y - dy + 0.5))) for tx in range(shadow + w, tw))
            out.append(left_s + src + right_s)
            continue
        row = bytearray(tw * 4)
        for tx in range(tw):
            x = tx - shadow
            sa = shadow_alpha(x + 0.5, y - dy + 0.5)
            if in_y and 0 <= x < w:
                o = x * 4
                fa = src[o + 3]
                if fa >= 254:
                    row[tx * 4:tx * 4 + 4] = src[o:o + 4]
                    continue
                if fa > 0:
                    # Composite panel edge pixel over shadow pixel
                    a_f = fa / 255.0
                    a_s = sa / 255.0
                    a_out = a_f + a_s * (1.0 - a_f)
                    if a_out > 1e-6:
                        for c in range(3):
                            row[tx * 4 + c] = int(round((src[o + c] * a_f) / a_out))
                        row[tx * 4 + 3] = int(round(a_out * 255))
                    continue
            row[tx * 4 + 3] = sa
        out.append(bytes(row))
    return out


# ------------------------------------------------------------- panel shapes
def rounded_rect(w, h, r, fill, border=None, bw=0, div_ys=(), div_color=None, div_inset=40,
                 split_x=None, shadow=0):
    """Anti-aliased rounded rectangle as RGBA rows. Colors are (r, g, b, a)."""
    r = max(0, min(r, w // 2, h // 2))
    border = border or fill
    div_ys = set(div_ys)

    def pix(x, y, div):
        px, py = x + 0.5, y + 0.5
        cov, inner = 1.0, 1.0
        cx = r if px < r else (w - r if px > w - r else None)
        cy = r if py < r else (h - r if py > h - r else None)
        if r and cx is not None and cy is not None:
            d = math.hypot(px - cx, py - cy)
            cov = max(0.0, min(1.0, r - d + 0.5))
            inner = max(0.0, min(1.0, r - bw - d + 0.5)) if bw else 1.0
        else:
            inner = 1.0 if (bw == 0 or min(px, w - px, py, h - py) > bw) else 0.0
        col = [border[i] * (1 - inner) + fill[i] * inner for i in range(4)]
        if split_x and div_color and split_x <= x < split_x + 2 and div_inset <= y < h - div_inset:
            col = list(div_color)
        if div and div_color and div_inset <= x < w - div_inset:
            if not split_x or x > split_x + 12:
                col = list(div_color)
        col[3] *= cov
        return bytes(int(round(c)) for c in col)

    rows, cache = [], {}
    # A square corner can still have a border. Only cache interior rows or
    # the top border becomes the fill for the entire panel.
    edge = max(r, bw)
    for y in range(h):
        div = y in div_ys
        if edge <= y < h - edge and not (split_x and (y < div_inset or y >= h - div_inset)):
            if div not in cache:
                cache[div] = b"".join(pix(x, y, div) for x in range(w))
            rows.append(cache[div])
        else:
            rows.append(b"".join(pix(x, y, div) for x in range(w)))
    return add_shadow(rows, w, h, r, shadow)


def frosted_panel(blurred_rgb, w, h, r, fill, border=None, bw=0, div_ys=(), div_color=None,
                  div_inset=40, sheen=True, split_x=None, shadow=0):
    """Composite panel fill/border/sheen over pre-blurred wallpaper RGB rows inside a rounded shape."""
    r = max(0, min(r, w // 2, h // 2))
    border = border or fill
    div_ys = set(div_ys)
    fa = fill[3] / 255.0
    ba = border[3] / 255.0
    da = (div_color[3] / 255.0) if div_color else 0.0

    rows = []
    for y in range(h):
        py = y + 0.5
        cy = r if py < r else (h - r if py > h - r else None)
        div = y in div_ys
        brow = blurred_rgb[y]
        out = bytearray(w * 4)
        for x in range(w):
            px = x + 0.5
            cx = r if px < r else (w - r if px > w - r else None)
            if r and cx is not None and cy is not None:
                d = math.hypot(px - cx, py - cy)
                cov = max(0.0, min(1.0, r - d + 0.5))
                inner = max(0.0, min(1.0, r - bw - d + 0.5)) if bw else 1.0
            else:
                cov = 1.0
                inner = 1.0 if (bw == 0 or min(px, w - px, py, h - py) > bw) else 0.0
            if cov <= 0.0:
                continue
            bo = x * 3
            br, bg_, bb = brow[bo], brow[bo + 1], brow[bo + 2]
            # Base frosted glass color: blurred backdrop tinted by fill
            fr = br * (1.0 - fa) + fill[0] * fa
            fg = bg_ * (1.0 - fa) + fill[1] * fa
            fb = bb * (1.0 - fa) + fill[2] * fa
            if sheen and bw <= y <= bw + 1:
                fr = fr * 0.86 + 255 * 0.14
                fg = fg * 0.86 + 255 * 0.14
                fb = fb * 0.86 + 255 * 0.14
            if inner < 1.0:
                b_mix = (1.0 - inner) * ba
                fr = fr * (1.0 - b_mix) + border[0] * b_mix
                fg = fg * (1.0 - b_mix) + border[1] * b_mix
                fb = fb * (1.0 - b_mix) + border[2] * b_mix
            if split_x and div_color and split_x <= x < split_x + 2 and div_inset <= y < h - div_inset:
                fr = fr * (1.0 - da) + div_color[0] * da
                fg = fg * (1.0 - da) + div_color[1] * da
                fb = fb * (1.0 - da) + div_color[2] * da
            elif div and div_color and div_inset <= x < w - div_inset and (not split_x or x > split_x + 12):
                fr = fr * (1.0 - da) + div_color[0] * da
                fg = fg * (1.0 - da) + div_color[1] * da
                fb = fb * (1.0 - da) + div_color[2] * da
            o = x * 4
            out[o] = max(0, min(255, int(round(fr))))
            out[o + 1] = max(0, min(255, int(round(fg))))
            out[o + 2] = max(0, min(255, int(round(fb))))
            out[o + 3] = int(round(255 * cov))
        rows.append(bytes(out))
    return add_shadow(rows, w, h, r, shadow)


def flat_panel(w, h, fill, border, bw, edge, div_ys, div_color, div_inset=30):
    """Full-height sidebar; `edge` ('left'/'right') gets the accent line."""
    rows, cache = [], {}
    for y in range(h):
        div = y in div_ys
        if div not in cache:
            px = [fill] * w
            if bw:
                for x in (range(w - bw, w) if edge == "right" else range(0, bw)):
                    px[x] = border
            if div and div_color:
                for x in range(div_inset, w - div_inset):
                    px[x] = div_color
            cache[div] = b"".join(bytes(c) for c in px)
        rows.append(cache[div])
    return rows


def fade_panel(w, h, fill, solid_until, div_ys, div_color, div_x0, div_x1):
    """Opaque until `solid_until`, then a smooth fade to transparent at w."""
    factor = []
    for x in range(w):
        if x <= solid_until:
            factor.append(1.0)
        else:
            t = (x - solid_until) / max(1, (w - solid_until))
            factor.append(1.0 - t * t * (3 - 2 * t))
    rows, cache = [], {}
    for y in range(h):
        div = y in div_ys
        if div not in cache:
            out = bytearray()
            for x in range(w):
                col = div_color if (div and div_color and div_x0 <= x < div_x1) else fill
                out += bytes((col[0], col[1], col[2], int(round(col[3] * factor[x]))))
            cache[div] = bytes(out)
        rows.append(cache[div])
    return rows


def vignette_panel(w, h, fill, div_ys=(), div_color=None, div_inset=40, solid_until=None):
    """Soft edge-feathered scrim for clean-minimal layout (no visible box or border)."""
    rows = []
    solid_x = int(w * 0.92) if solid_until is None else solid_until
    div_ys = set(div_ys)
    for y in range(h):
        div = y in div_ys
        out = bytearray(w * 4)
        for x in range(w):
            if x <= solid_x:
                fx = 1.0
            else:
                t = (x - solid_x) / max(1, w - solid_x)
                fx = (1.0 - t * t * (3 - 2 * t))
            col = div_color if (div and div_color and div_inset <= x < w - div_inset) else fill
            o = x * 4
            out[o] = col[0]
            out[o + 1] = col[1]
            out[o + 2] = col[2]
            out[o + 3] = int(round(col[3] * fx))
        rows.append(bytes(out))
    return rows


def terminal_panel(w, h, r, fill, border, bw, header_h, header_fill, dots, div_ys, div_color,
                   div_inset, scanlines=True, shadow=0):
    """Tiling-WM / retro CRT terminal window with titlebar dots and optional scanlines."""
    r = max(0, min(r, w // 2, h // 2))
    bw = max(1, bw)
    div_ys = set(div_ys)
    rows = []
    for y in range(h):
        py = y + 0.5
        cy = r if py < r else (h - r if py > h - r else None)
        div = y in div_ys
        in_hdr = y < header_h
        is_hdr_line = header_h - bw <= y < header_h
        scan = scanlines and (not in_hdr) and (y % 3 == 0)
        out = bytearray(w * 4)
        for x in range(w):
            px = x + 0.5
            cx = r if px < r else (w - r if px > w - r else None)
            if r and cx is not None and cy is not None:
                d = math.hypot(px - cx, py - cy)
                cov = max(0.0, min(1.0, r - d + 0.5))
                inner = max(0.0, min(1.0, r - bw - d + 0.5))
            else:
                cov = 1.0
                inner = 1.0 if min(px, w - px, py, h - py) > bw else 0.0
            if cov <= 0:
                continue
            base = header_fill if in_hdr else fill
            col = [border[i] * (1 - inner) + base[i] * inner for i in range(4)]
            if is_hdr_line and inner > 0.5:
                col = list(border)
            elif div and div_color and div_inset <= x < w - div_inset and not in_hdr:
                col = list(div_color)
            if in_hdr and dots:
                for dcx, dcy, dr, drgb in dots:
                    dc = dr + 0.5 - math.hypot(px - dcx, py - dcy)
                    if dc > 0:
                        t = min(1.0, dc)
                        for c in range(3):
                            col[c] = col[c] * (1 - t) + drgb[c] * t
                        col[3] = max(col[3], 245 * t)
            if scan and inner > 0.5:
                for c in range(3):
                    col[c] *= 0.88
            o = x * 4
            out[o] = max(0, min(255, int(round(col[0]))))
            out[o + 1] = max(0, min(255, int(round(col[1]))))
            out[o + 2] = max(0, min(255, int(round(col[2]))))
            out[o + 3] = max(0, min(255, int(round(col[3] * cov))))
        rows.append(bytes(out))
    return add_shadow(rows, w, h, r, shadow)


def cards_scrim_panel(w, h, r, fill, header_rect=None, footer_rect=None, border=None, bw=0, shadow=0):
    """Transparent menu backdrop with rounded pill scrims around title and footer only."""
    rows = [bytearray(w * 4) for _ in range(h)]
    rects = [rc for rc in (header_rect, footer_rect) if rc is not None]
    for rx, ry, rw, rh in rects:
        rw = max(8, min(rw, w - rx))
        rh = max(8, min(rh, h - ry))
        rr = min(r, rh // 2, rw // 2)
        sub = rounded_rect(rw, rh, rr, fill, border, bw)
        for j in range(rh):
            yy = ry + j
            if 0 <= yy < h:
                rows[yy][rx * 4:(rx + rw) * 4] = sub[j]
    return [bytes(rw_) for rw_ in rows]


# ------------------------------------------------------------- 9-slice art
def _slice_and_write(outdir, prefix, rows, r, compress_level=9, padding=None):
    # GRUB adds fixed north/south slices outside the item height. Keep the
    # tall artwork in the stretchable middle so it cannot cover adjacent rows.
    edge = min(r if padding is None else padding, (len(rows) - 1) // 2)
    xs = {"w": (0, r), "c": (r, r + 1), "e": (r + 1, 2 * r + 1)}
    ys = {"n": (0, edge), "": (edge, len(rows) - edge), "s": (len(rows) - edge, len(rows))}
    for ykey, (y0, y1) in ys.items():
        for xkey, (x0, x1) in xs.items():
            suffix = ykey if (ykey and xkey == "c") else (ykey + xkey if ykey else xkey)
            suffix = suffix or "c"
            write_png(outdir / f"{prefix}_{suffix}.png", x1 - x0, y1 - y0,
                      [row[x0 * 4:x1 * 4] for row in rows[y0:y1]], compress_level=compress_level)


def write_nine_slice(outdir, prefix, r, fill, border=None, bw=0, compress_level=9, padding=None):
    """Plain rounded box (used for scrollbar parts and card rows)."""
    r = max(1, r)
    _slice_and_write(outdir, prefix, rounded_rect(2 * r + 1, 2 * r + 1, r, fill, border, bw),
                     r, compress_level, padding)


def styled_row(style, r, height, base, accent, text, selected):
    """Small left/right caps and one flat stretch column. Never bake a label into a row."""
    from . import colors
    w = 2 * r + 1
    mid = max(1, ((height or w) - 1) // 2)
    thick = max(1, r // 5)
    clear = (0, 0, 0, 0)
    foreground = (*text, 255) if text else accent
    def shade(a, b, t):
        return (*[round(v) for v in colors.mix(a[:3], b[:3], t)], 255)
    def wash(t):
        if not text:
            return shade(base, accent, t)
        return (*colors.safe_tint(base[:3], accent[:3], text, t, colors.TARGET_SOFT), 255)

    face = accent if selected else base
    shadow = shade(face, (0, 0, 0), .5)
    light = shade(face, (255, 255, 255), .52)
    rule = shade(base, accent, .45)
    dim = wash(.16 if style == "relic" else .10)
    bright = wash(.34)
    scan = wash(.25)

    def pixel(x, y):
        dx, dy = min(x, 2*r-x), min(y, 2*mid-y)
        if style == "keycap":
            # Keep the bevel off the center pixel, even on very small caps.
            step = max(1, min(max(2, thick), r // 3, (mid - 1) // 2))
            if (dx < 2*step and dy < step) or (dy < 2*step and dx < step):
                return clear
            if dy == 0 or dx == 0:
                return foreground if selected else rule
            if (y > mid and dy <= step*2) or x >= 2*r - step:
                return shadow
            if y <= step or x <= step:
                return light
            return face
        if style == "slash":
            # Parallel diagonal cuts, detached trailing sliver and offset ink shadow.
            edge = round((r - 2*thick) * (1 - y / (2*mid)))
            if x < edge or x > r + edge + 2*thick:
                return clear
            if r + edge < x <= r + edge + thick:
                return clear
            if 2*mid-y < thick or x > r + edge + thick:
                return foreground
            if not selected and (dy < thick or x == edge):
                return rule
            return face
        if style == "ticket":
            if dx**2 + (y-mid)**2 < (r * .53)**2 or dx + dy < thick:
                return clear
            if dx == r - thick and y % (thick*3) < thick*2:
                return shadow if selected else rule
            if dy < thick:
                return light if selected else rule
            return face
        if style == "reticle":
            if (dx < thick and dy < mid*.58) or (dy < thick and dx < r):
                return accent
            if dx < r * .5 and abs(y-mid) < thick:
                return accent
            return rule if dy == 0 else dim
        if style == "phosphor":
            if x < r and abs(y-mid) + x < r:
                return accent
            if dy < thick:
                return accent
            return bright if y % max(3, thick*2) else scan
        if style == "relic":
            diamond = abs(dx - r//2) + abs(y - mid)
            if dx < r and diamond <= r//2:
                return accent if diamond > r//2-thick or diamond <= thick//2 else base
            if dy <= thick and dx >= r - thick:
                return rule
            if dx + dy < r:
                return clear
            return accent if dx + dy == r else dim
        if style == "cursor":
            if x < r and abs(y-mid) + x < r:
                return base
            return face
        raise ValueError(f"unknown row style: {style}")

    return [b"".join(bytes(pixel(x, y)) for x in range(w)) for y in range(2*mid+1)]


def write_item_cards(outdir, r, fill, border, bw=1, compress_level=9, style=None, height=None, text=None,
                     padding=None):
    """GRUB paints a different pixmap on idle rows."""
    if style in ("keycap", "slash", "ticket"):
        rows = styled_row(style, r, height, fill, (*border[:3], 255), text, False)
        _slice_and_write(outdir, "item", rows, r, compress_level, padding)
    else:
        write_nine_slice(outdir, "item", max(4, r), fill, border, bw, compress_level, padding)


def write_selection(outdir, style, r, accent, fill, bw, stripe, base_fill=None, compress_level=9,
                    text=None, height=None, padding=None):
    """Generate GRUB selection pixmaps at the current row pitch."""
    r = max(2, r)
    s = 2 * r + 1
    clear = (accent[0], accent[1], accent[2], 0)
    def _tinted(default_a):
        if base_fill is not None:
            if text is not None:
                from . import colors
                rgb = colors.safe_tint(base_fill[:3], accent[:3], text, default_a / 255, colors.TARGET_SOFT)
                return (*rgb, 255)
            t = min(0.22, default_a / 255.0)
            rgb = tuple(round(base_fill[i] * (1 - t) + accent[i] * t) for i in range(3))
            return (*rgb, max(base_fill[3], default_a))
        return (accent[0], accent[1], accent[2], default_a)

    if style in ("keycap", "slash", "reticle", "phosphor", "ticket", "relic", "cursor"):
        rows = styled_row(style, r, height, base_fill or fill, accent, text, True)
    elif style == "filled":
        rows = rounded_rect(s, s, r, fill, accent, bw)
    elif style == "pill":
        pr = max(r, 14)
        s = 2 * pr + 1
        rows = rounded_rect(s, s, pr, fill, accent, bw)
        _slice_and_write(outdir, "select", rows, pr, compress_level, padding)
        return
    elif style == "outline":
        rows = rounded_rect(s, s, r, _tinted(28), accent, max(1, bw))
    elif style == "glow":
        glow_r = max(6, r)
        s = 2 * glow_r + 1
        rows = rounded_rect(s, s, glow_r, _tinted(72), accent, max(2, bw + 1))
        _slice_and_write(outdir, "select", rows, glow_r, compress_level, padding)
        return
    elif style == "stripe":
        tint = _tinted(36)
        base = rounded_rect(s, s, r, tint, tint, 0)
        rows = []
        for row in base:
            row = bytearray(row)
            for x in range(min(stripe, s)):
                a = row[x * 4 + 3]
                if a:
                    row[x * 4:x * 4 + 4] = bytes((accent[0], accent[1], accent[2], 255 if a > 200 else a))
            rows.append(bytes(row))
    elif style == "underline":
        rows = []
        thick = max(2, bw + 1)
        bg = _tinted(0) if base_fill is not None else clear
        for y in range(s):
            rows.append(bytes(accent) * s if y >= s - thick else bytes(bg) * s)
    elif style == "bracket":
        tint = _tinted(20)
        rows = []
        thick = max(2, bw + 1)
        arm = max(4, r // 2 + 2)
        for y in range(s):
            row = bytearray()
            for x in range(s):
                is_left = x < thick or (x < arm and (y < thick or y >= s - thick))
                is_right = x >= s - thick or (x >= s - arm and (y < thick or y >= s - thick))
                row += bytes(accent if (is_left or is_right) else tint)
            rows.append(bytes(row))
    elif style == "gradient":
        # The center slice stretches behind text. Never discard the card scrim there.
        ramp = [_tinted(round(110 - 98 * x / (s - 1))) for x in range(s)]
        rows = [b"".join(bytes(pixel) for pixel in ramp)] * s
    else:
        raise ValueError(f"unknown selection style: {style}")
    _slice_and_write(outdir, "select", rows, r, compress_level, padding)


def write_circular_progress(outdir, size, accent, ring_bg, bw=3, compress_level=9):
    """Write circle_center.png and circle_tick.png for GRUB2 + circular_progress."""
    csize = max(28, int(size * 0.72))
    c_mid = csize / 2.0
    r_outer = c_mid - 1.5
    r_inner = max(2.0, r_outer - max(2, bw))
    c_rows = []
    for y in range(csize):
        row = bytearray()
        for x in range(csize):
            d = math.hypot(x + 0.5 - c_mid, y + 0.5 - c_mid)
            cov_out = max(0.0, min(1.0, r_outer + 0.5 - d))
            cov_ring = max(0.0, min(1.0, cov_out - max(0.0, min(1.0, r_inner + 0.5 - d))))
            a = int(round(ring_bg[3] * 0.45 * cov_out + 110 * cov_ring))
            a = min(230, a)
            row += bytes((ring_bg[0], ring_bg[1], ring_bg[2], a))
        c_rows.append(bytes(row))
    write_png(outdir / "circle_center.png", csize, csize, c_rows, compress_level=compress_level)

    tsize = max(5, min(10, int(round(size * 0.1))))
    t_mid = tsize / 2.0
    tr = t_mid - 0.8
    t_rows = []
    for y in range(tsize):
        row = bytearray()
        for x in range(tsize):
            d = math.hypot(x + 0.5 - t_mid, y + 0.5 - t_mid)
            cov = max(0.0, min(1.0, tr + 0.5 - d))
            row += bytes((accent[0], accent[1], accent[2], int(round(255 * cov))))
        t_rows.append(bytes(row))
    write_png(outdir / "circle_tick.png", tsize, tsize, t_rows, compress_level=compress_level)


def menu_details(rows, layout, palette, motif="none"):
    """Paint ornaments outside the native scrolling list and its labels."""
    L = layout
    canvas = [bytearray(row) for row in rows]
    w, h = L.pw, L.ph
    r = lambda value: max(1, round(value * L.u))
    strong = bytes((*palette.accent, 255))
    soft = bytes((*[round(a * .32 + b * .68) for a, b in zip(palette.accent, palette.panel)], 255))

    def rect(x, y, width, height, ink=strong):
        left, right = max(0, x), min(w, x + width)
        if left >= right:
            return
        stripe = ink * (right - left)
        for j in range(max(0, y), min(h, y + height)):
            canvas[j + L.shadow][4*(left + L.shadow):4*(right + L.shadow)] = stripe

    def frame(x, y, width, height):
        rect(x, y, width, r(1), soft)
        rect(x, y + height, width, r(1), soft)
        rect(x, y, r(1), height, soft)
        rect(x + width, y, r(1), height, soft)

    # Frames are baked into panel.png, underneath the real GRUB components.
    # Keep the horizontal strokes above the heading and below the footer.
    body = bytes((*palette.text, 255))
    paper = bytes((*palette.panel, 255))
    def outline(m, width, ink):
        rect(m, m, w-2*m, width, ink)
        rect(m, h-m-width, w-2*m, width, ink)
        for x in (m, w-m-width):
            rect(x, m, width, h-2*m, ink)

    def jewel(x, y, size, ink):
        for i in range(-size, size+1):
            span = size - abs(i)
            rect(x-span, y+i, 2*span+1, 1, ink)

    if motif == "cabinet":
        outline(0, r(5), body)
        outline(r(8), r(3), strong)
        for x in (r(18), w-r(29)):
            rect(x, r(16), r(11), h-r(32), soft)
            for y in range(r(18), h-r(18), r(17)):
                rect(x, y, r(11), r(10), strong if (y//r(17))%3 else body)
        for x in (r(56), w-r(148)):
            for i, color in enumerate(("ff48af", "ff9b58", "ffda4a", "45d9da")):
                rect(x+i*r(23), r(29), r(17), r(19), bytes.fromhex(color+"ff"))
    elif motif == "poster":
        outline(0, r(8), body)
        rect(r(31), r(28), r(17), h-r(56), strong)
        rect(r(61), r(30), w-r(94), r(6), body)
        for i in range(12):
            for j in range(r(24)):
                rect(w-r(91+i*23)-j//2, r(76)+j, r(12), 1, strong)
        for i in range(36):
            rect(w-r(80+i*5), h-r(55), r(1+i%3), r(29), body)
    elif motif == "scope":
        x = r(30)
        rect(x, r(70), 1, h-r(140), soft)
        for y in range(r(70), h-r(65), r(22)):
            rect(x, y, r(17) if (y//r(22))%5 == 0 else r(7), r(1), strong)
        for y in (r(70), h-r(70)):
            rect(x, y, r(50), r(2))
        for i in range(6):
            rect(r(86+18*i), r(82), r(12), r(5), soft if i else strong)
    elif motif == "receiver":
        for i, color in enumerate(("101815", "758678", "39473f", "28332d", "18261e", "0a0f0e")):
            outline(r(2)*i, r(2), bytes.fromhex(color+"ff"))
        for x in (r(21), w-r(29)):
            for y in (r(25), h-r(32)):
                rect(x-r(2), y-r(2), r(12), r(12), soft)
                rect(x, y+r(3), r(8), r(2), paper)
            for i in range(20):
                rect(x, h//2+r(14)*(i-10), r(9), r(9), strong if i < 12 else soft)
        for i in range(3):
            rect(w-r(71+i*20), r(33), r(11), r(10), bytes.fromhex("ffb341ff") if i == 0 else soft)
    elif motif == "station":
        rect(0, 0, r(8), h)
        for y in range(0, h, r(21)):
            rect(r(17), y, r(2), r(10), soft)
        for i in range(4):
            rect(r(40), r(14+i*7), w-r(80), r(3), body if i < 2 else strong)
        for i in range(32):
            rect(w-r(46+i*5), r(55), r(1+(i*7)%3), r(22), body)
        rect(r(42), h-r(14), w-r(84), r(4))
    elif motif == "filigree":
        outline(r(6), r(2), soft)
        outline(r(12), r(1), strong)
        for x in (r(18), w-r(18)):
            for y in (r(18), h-r(18), h//2):
                jewel(x, y, r(13), strong)
                jewel(x, y, r(10), paper)
                jewel(x, y, r(5), strong)
            for dy in (-1, 1):
                for i in range(1,4):
                    jewel(x, h//2+dy*r(14+i*12), r(6-i), strong)
        for x, sign in ((r(32),1),(w-r(32),-1)):
            for y in (r(51), h-r(39)):
                rect(x if sign > 0 else x-r(128), y, r(128), r(1))
                for i in range(3):
                    jewel(x+sign*r(128+i*17), y, r(6-i), strong)
    elif motif == "bios":
        outline(r(5), r(3), body)
        outline(r(13), r(2), body)
        if L.title and L.kind != "split" and L.title.y < L.menu.y:
            rect(r(14), L.menu.y-r(12), w-r(28), r(2), body)
        if L.foot:
            rect(r(14), L.foot.y-r(8), w-r(28), r(2), body)
    elif L.layout == "editorial":
        rect(r(40), r(40), r(5), h - r(80))
        rect(r(90), r(36), r(88), r(6))
        rect(r(185), r(36), r(30), r(6), soft)
    elif L.layout == "rail":
        if L.item.icon:
            x = L.menu.x + 2 * L.item.pad + L.item.icon + L.item.space // 2
            rect(x, L.menu.y, r(2), L.menu.h, soft)
        rect(r(18), r(52), r(5), h - r(104))
        for i in range(3):
            rect(r(54 + i * 28), r(72), r(18), r(7), strong if i == 0 else soft)
    elif L.layout == "cinematic":
        rect(L.split_x, r(26), r(2), h - r(52), soft)
        rect(r(46), r(24), r(126), r(4))
        rect(L.split_x, h // 2 - r(24), r(2), r(48))
    elif L.layout == "dashboard":
        pad = r(24)
        frame(pad, pad, L.split_x - 2 * pad, h - 2 * pad)
        frame(L.split_x + pad, pad, w - L.split_x - 2 * pad, h - 2 * pad)
        e = L.emblem
        for x in (e.x - r(16), e.x + e.size + r(16)):
            for y in (e.y - r(16), e.y + e.size + r(10)):
                rect(x - (r(22) if x > e.x else 0), y, r(24), r(2))
                rect(x, y - (r(20) if y > e.y else 0), r(2), r(22))
        for i in range(17):
            rect(L.split_x // 2 + (i - 8) * r(16), r(66), r(9), r(7), strong if i % 4 == 0 else soft)
    elif L.layout == "blueprint":
        margin = r(26)
        frame(margin, margin, w - 2 * margin, h - 2 * margin)
        step = r(20)
        for x in (margin, w - margin - r(40)):
            for y in range(margin, h - margin, step):
                rect(x, y, r(40), 1, soft)
            for offset in (0, step, r(40)):
                rect(x + offset, margin, 1, h - margin * 2, soft)
            for y in (margin, h // 2, h - margin):
                rect(x + r(7), y, r(26), r(2))
                rect(x + r(19), y - r(12), r(2), r(26))
        for i in range(8):
            rect(r(110 + 16 * i), margin - r(2), r(8), r(6), strong if i % 3 == 0 else soft)
    elif L.layout == "showcase":
        for y in (r(26), h - r(24)):
            rect(w // 2 - r(48), y, r(96), r(4))
    # Keep the original, contrast-checked surface under live GRUB components.
    for x, y, width, height in L.frame_clearance:
        left = 4 * (L.shadow + max(0, x))
        right = 4 * (L.shadow + min(w, x + width))
        for j in range(max(0, y), min(h, y + height)):
            i = L.shadow + j
            canvas[i][left:right] = rows[i][left:right]
    return canvas
