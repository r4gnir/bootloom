"""Minimal PNG reader/writer on top of zlib + struct (no third-party code).

Images are handled as lists of RGBA rows (bytearray/bytes, w*4 each).
"""
import math
import os
import stat
import struct
import uuid
import zlib
from pathlib import Path

PNG_SIG = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
MAX_PIXELS = 64_000_000          # refuse absurd images (decompression bombs)


class PngError(ValueError):
    pass


def parse_header(head):
    """Validate the 33-byte signature and IHDR shared by imports and the decoder."""
    if len(head) != 33 or head[:8] != PNG_SIG or head[8:16] != b"\0\0\0\rIHDR":
        raise PngError("not a PNG file")
    w, h, depth, ctype, compression, filtering, interlace = struct.unpack(">IIBBBBB", head[16:29])
    if not w or not h or w * h > MAX_PIXELS:
        raise PngError("invalid or oversized PNG dimensions")
    if compression or filtering or interlace or ctype not in CHANNELS or depth not in (1, 2, 4, 8, 16):
        raise PngError("unsupported PNG variant (need 1/2/4/8/16-bit, non-interlaced)")
    if (depth < 8 and ctype not in (0, 3)) or (depth == 16 and ctype == 3):
        raise PngError("unsupported PNG color depth")
    return w, h, depth, ctype


def png_size(path):
    """Read and bound the image dimensions before allocating pixel buffers."""
    with open(path, "rb") as stream:
        return parse_header(stream.read(33))[:2]


def encode_png(stream, w, h, rows, compress_level=9, *, opaque=False):
    """Compress an iterable of RGBA scanlines into bounded IDAT chunks."""
    if w <= 0 or h <= 0 or w * h > MAX_PIXELS:
        raise PngError("invalid or oversized PNG dimensions")

    def chunk(tag, data):
        stream.write(struct.pack(">I", len(data)) + tag)
        stream.write(data)
        stream.write(struct.pack(">I", zlib.crc32(data, zlib.crc32(tag)) & 0xFFFFFFFF))

    stream.write(PNG_SIG)
    chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2 if opaque else 6, 0, 0, 0))
    compressor = zlib.compressobj(compress_level)
    buf = bytearray()
    count = 0
    for row in rows:
        if count >= h or len(row) != w * 4:
            raise PngError("invalid RGBA scanline dimensions")
        count += 1
        if opaque:
            if row[3::4] != b"\xff" * w:
                raise PngError("expected opaque wallpaper pixels")
            # RGB with the PNG Sub filter compresses smooth gradients without
            # quantizing colors. Leave the renderer’s RGBA rows untouched.
            rgb = bytearray(row)
            del rgb[3::4]
            buf.append(1)
            buf.extend(rgb[:3])
            buf.extend((v - left) & 255 for v, left in zip(rgb[3:], rgb))
        else:
            buf.append(0)
            buf.extend(row)
        if len(buf) >= 65536:
            part = compressor.compress(buf)
            if part:
                chunk(b"IDAT", part)
            buf.clear()
    if count != h:
        raise PngError("incomplete RGBA image")
    chunk(b"IDAT", compressor.compress(buf) + compressor.flush())
    chunk(b"IEND", b"")


def write_png(path, w, h, rows, compress_level=9, *, opaque=False):
    """Never truncate a previous preview if row generation fails."""
    path = Path(path)
    tmp = path.with_name(".bootloom-png-" + uuid.uuid4().hex)
    stream = tmp.open("xb")
    try:
        with stream:
            if path.is_file() and not path.is_symlink():
                os.fchmod(stream.fileno(), stat.S_IMODE(path.stat().st_mode) & 0o777)
            encode_png(stream, w, h, rows, compress_level, opaque=opaque)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _scanlines(stream, stride, h, palette, transparency):
    """Bound both compressed input and decompressed output, even for a false IHDR."""
    decoder = zlib.decompressobj()
    remaining = (stride + 1) * h
    pending = bytearray()
    while True:
        header = stream.read(8)
        if len(header) != 8:
            raise PngError("truncated PNG")
        size, tag = struct.unpack(">I4s", header)
        if tag == b"IEND":
            if size or len(stream.read(4)) != 4 or not decoder.eof or remaining:
                raise PngError("incomplete PNG data")
            return
        if tag in (b"PLTE", b"tRNS"):
            if size > (768 if tag == b"PLTE" else 256):
                raise PngError("invalid PNG palette")
            data = stream.read(size)
            if tag == b"PLTE":
                if not data or len(data) % 3:
                    raise PngError("invalid PNG palette")
                palette[:] = [tuple(data[i:i + 3]) for i in range(0, len(data), 3)]
            else:
                transparency[:] = data
        elif tag == b"IDAT":
            while size:
                data = stream.read(min(size, 65536))
                if not data:
                    raise PngError("truncated PNG chunk")
                size -= len(data)
                while data:
                    try:
                        block = decoder.decompress(data, min(65536, remaining + 1))
                    except zlib.error as exc:
                        raise PngError(f"corrupt PNG data: {exc}") from exc
                    remaining -= len(block)
                    if remaining < 0 or decoder.unused_data:
                        raise PngError("PNG data exceeds declared dimensions")
                    pending.extend(block)
                    pos = 0
                    while len(pending) - pos >= stride + 1:
                        yield pending[pos], pending[pos + 1:pos + stride + 1]
                        pos += stride + 1
                    if pos:
                        del pending[:pos]
                    data = decoder.unconsumed_tail
        else:
            stream.seek(size, 1)
        if len(stream.read(4)) != 4:
            raise PngError("truncated PNG chunk")


def _unfilter(lines, stride, ch):
    prev = bytearray(stride)
    for ft, line in lines:
        if ft == 1:
            for i in range(ch, stride):
                line[i] = (line[i] + line[i - ch]) & 255
        elif ft == 2:
            line = bytearray([(a + b) & 255 for a, b in zip(line, prev)])
        elif ft == 3:
            for i in range(stride):
                left = line[i - ch] if i >= ch else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif ft == 4:
            for i in range(stride):
                a = line[i - ch] if i >= ch else 0
                b = prev[i]
                c = prev[i - ch] if i >= ch else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pred) & 255
        elif ft != 0:
            raise PngError("corrupt PNG (bad filter type)")
        prev = line
        yield line


def iter_png_rows(path):
    """Return (width, height, one-pass RGBA rows). Keep the previous filter row private."""
    with open(path, "rb") as stream:
        header = parse_header(stream.read(33))
    w, h, depth, ctype = header
    ch = CHANNELS[ctype]
    bps = depth // 8
    scan_bytes = (w * ch * depth + 7) // 8
    plte, trns = [], bytearray()

    def _unpack_bits(line):
        mask = (1 << depth) - 1
        per_byte = 8 // depth
        vals = bytearray(w)
        idx = 0
        for b in line:
            for s in range(per_byte - 1, -1, -1):
                if idx >= w:
                    return vals
                vals[idx] = (b >> (s * depth)) & mask
                idx += 1
        return vals

    def source_rows():
        with open(path, "rb") as stream:
            if parse_header(stream.read(33)) != header:
                raise PngError("PNG header changed during decoding")
            filtered = _scanlines(stream, scan_bytes, h, plte, trns)
            for line in _unfilter(filtered, scan_bytes, max(1, ch * bps)):
                if ctype == 3 and not plte:
                    raise PngError("palette PNG without palette")
                yield _unpack_bits(line) if depth < 8 else line

    def gen():
        it_lines = source_rows()
        gray_scale = 255 // ((1 << depth) - 1) if (depth < 8 and ctype == 0) else 1
        for line in it_lines:
            if bps == 2:
                line = line[::2]          # keep the high byte of each sample
            if ctype == 6:
                yield line.copy()
            elif ctype == 2:
                out = bytearray(w * 4)
                out[0::4], out[1::4], out[2::4] = line[0::3], line[1::3], line[2::3]
                out[3::4] = b"\xff" * w
                yield out
            elif ctype == 0:
                out = bytearray(w * 4)
                if gray_scale != 1:
                    scaled = bytearray(v * gray_scale for v in line)
                    out[0::4] = out[1::4] = out[2::4] = scaled
                else:
                    out[0::4] = out[1::4] = out[2::4] = line
                out[3::4] = b"\xff" * w
                yield out
            elif ctype == 4:
                out = bytearray(w * 4)
                out[0::4] = out[1::4] = out[2::4] = line[0::2]
                out[3::4] = line[1::2]
                yield out
            else:
                out = bytearray(w * 4)
                for x in range(w):
                    r, g, b = plte[line[x]] if line[x] < len(plte) else (0, 0, 0)
                    a = trns[line[x]] if trns and line[x] < len(trns) else 255
                    out[x * 4:x * 4 + 4] = bytes((r, g, b, a))
                yield out

    return w, h, gen()


def read_png(path):
    w, h, g = iter_png_rows(path)
    return w, h, list(g)


def cover_geometry(sw, sh, dw, dh):
    """Source rectangle (x0, y0, cw, ch) that, scaled to dw x dh, fills it ('cover')."""
    if sw * dh > sh * dw:               # source is wider: crop the sides
        cw, chh = sh * dw / dh, sh
    else:
        cw, chh = sw, sw * dh / dw
    return (sw - cw) / 2, (sh - chh) / 2, cw, chh


def _lanczos_taps(origin, step, index, bound):
    """Normalized six-tap Lanczos enlargement, centered on pixel centers."""
    center = origin + (index + .5) * step - .5
    # The outer half-pixel has no neighbour beyond the source. Extend the
    # edge sample instead of extrapolating with a truncated negative lobe.
    if center <= 0:
        return [(0, 1.)]
    if center >= bound - 1:
        return [(bound - 1, 1.)]
    first = math.floor(center) - 2
    taps = []
    for i in range(max(0, first), min(bound, first + 6)):
        t = math.pi * (center - i)
        weight = 3 * math.sin(t) * math.sin(t / 3) / (t * t) if t else 1.
        taps.append((i, weight))
    total = sum(weight for _, weight in taps)
    return [(i, weight / total) for i, weight in taps]


def _enlarge(w, h, rows, dw, dh, x0, y0, sx, sy):
    """Filter horizontally once per source row. Clamp only after the vertical pass."""
    xt = [[(i * 4, weight) for i, weight in _lanczos_taps(x0, sx, x, w)] for x in range(dw)]
    source = iter(rows)
    current = -1
    window = {}
    opaque = b"\xff" * dw
    for y in range(dh):
        yt = _lanczos_taps(y0, sy, y, h)
        for old in list(window):
            if old < yt[0][0]:
                del window[old]
        for j, _ in yt:
            if j <= current:
                continue
            for _ in range(j - current):
                row = next(source, None)
                if row is None:
                    raise PngError("incomplete source image")
            current = j
            if row == row[:4] * w:
                window[j] = row[:3] * dw
            else:
                scaled = []
                for taps in xt:
                    r = g = b = 0.
                    for i, weight in taps:
                        r += row[i] * weight
                        g += row[i+1] * weight
                        b += row[i+2] * weight
                    scaled.extend((r, g, b))
                window[j] = scaled
        first = window[yt[0][0]]
        if isinstance(first, (bytes, bytearray)) and all(window[j] == first for j, _ in yt):
            yield bytearray(first[:3] + b"\xff") * dw
            continue
        channels = [0.5] * (dw * 3)
        for j, weight in yt:
            channels = [v + sample * weight for v, sample in zip(channels, window[j])]
        rgb = bytes(0 if v < 0 else 255 if v > 255 else int(v) for v in channels)
        out = bytearray(dw * 4)
        out[0::4], out[1::4], out[2::4], out[3::4] = rgb[0::3], rgb[1::3], rgb[2::3], opaque
        yield out
    # Validate even an excluded portion of a cropped source.
    for _ in source:
        pass


def iter_resize_cover(w, h, rows, dw, dh, *, stretch=False):
    """Area sample reductions and use Lanczos for detail-preserving enlargements."""
    x0, y0, cw, ch = (0, 0, w, h) if stretch else cover_geometry(w, h, dw, dh)
    sx, sy = cw / dw, ch / dh
    if sx < 1 and sy < 1:
        yield from _enlarge(w, h, rows, dw, dh, x0, y0, sx, sy)
        return

    def weights(origin, step, index, bound):
        a, b = origin + index * step, origin + (index + 1) * step
        start, end = int(a), min(bound - 1, max(int(a), int(b - 1e-9)))
        if start == end:
            return [(start, 1.0)]
        parts = [(i, max(0.0, min(b, i + 1) - max(a, i))) for i in range(start, end + 1)]
        total = sum(wt for _, wt in parts) or 1.0
        return [(i, wt / total) for i, wt in parts]

    xt = [weights(x0, sx, x, w) for x in range(dw)]

    def horizontal(row):
        if w == dw and sx == 1:
            res = bytearray(row)
        else:
            res = bytearray(dw * 4)
            for x, parts in enumerate(xt):
                k = x * 4
                if len(parts) == 1:
                    i = parts[0][0] * 4
                    res[k:k + 3] = row[i:i + 3]
                else:
                    for c in range(3):
                        res[k + c] = int(sum(row[i * 4 + c] * wt for i, wt in parts) + 0.5)
        res[3::4] = b"\xff" * dw
        return res

    source = iter(rows)
    current = -1
    for y in range(dh):
        parts = weights(y0, sy, y, h)
        acc = None
        for j, wt in parts:
            if current != j:
                for _ in range(j - current):
                    try:
                        row = next(source)
                    except StopIteration:
                        raise PngError("incomplete source image") from None
                current, scaled = j, horizontal(row)
            if len(parts) == 1:
                yield scaled.copy()
            elif acc is None:
                acc = [v * wt for v in scaled]
            else:
                acc = [a + v * wt for a, v in zip(acc, scaled)]
        if acc is not None:
            yield bytearray(int(v + 0.5) for v in acc)
    # Cropping must still check the final IDAT and IEND chunks.
    for _ in source:
        pass


def resize_cover(w, h, rows, dw, dh):
    return list(iter_resize_cover(w, h, rows, dw, dh))


def resize_rgba_contain(w, h, rows, dw, dh):
    """Aspect-preserving RGBA resize into a transparent dw x dh canvas with premultiplied filtering."""
    if w == dw and h == dh:
        return [bytearray(r) for r in rows]
    scale = min(dw / max(1, w), dh / max(1, h))
    tw = max(1, min(dw, int(round(w * scale))))
    th = max(1, min(dh, int(round(h * scale))))
    ox = (dw - tw) // 2
    oy = (dh - th) // 2
    sx_step = w / tw
    sy_step = h / th

    out = [bytearray(dw * 4) for _ in range(dh)]
    if sx_step >= 1.0 and sy_step >= 1.0:
        # Area-averaged premultiplied downscale (sharp + zero fringe)
        xt = []
        for x in range(tw):
            a, b = x * sx_step, (x + 1) * sx_step
            i0, i1 = int(a), min(w - 1, max(int(a), int(b - 1e-9)))
            ws = [(i, max(0.0, min(b, i + 1) - max(a, i))) for i in range(i0, i1 + 1)]
            tot = sum(wt for _, wt in ws) or 1.0
            xt.append([(i, wt / tot) for i, wt in ws])
        for y in range(th):
            ya, yb = y * sy_step, (y + 1) * sy_step
            j0, j1 = int(ya), min(h - 1, max(int(ya), int(yb - 1e-9)))
            yws = [(j, max(0.0, min(yb, j + 1) - max(ya, j))) for j in range(j0, j1 + 1)]
            ytot = sum(wt for _, wt in yws) or 1.0
            yws = [(j, wt / ytot) for j, wt in yws]
            drow = out[oy + y]
            for x, xws in enumerate(xt):
                pr = pg = pb = pa = 0.0
                for j, wy in yws:
                    sr = rows[j]
                    for i, wx in xws:
                        wxy = wx * wy
                        idx = i * 4
                        a = sr[idx + 3] * wxy
                        pr += sr[idx] * a
                        pg += sr[idx + 1] * a
                        pb += sr[idx + 2] * a
                        pa += a
                di = (ox + x) * 4
                if pa > 0.5:
                    drow[di] = min(255, int(pr / pa + 0.5))
                    drow[di + 1] = min(255, int(pg / pa + 0.5))
                    drow[di + 2] = min(255, int(pb / pa + 0.5))
                    drow[di + 3] = min(255, int(pa + 0.5))
        return out

    # Smooth premultiplied bilinear upscale / mixed-axis resample
    for y in range(th):
        fy = (y + 0.5) * sy_step - 0.5
        y0 = max(0, min(h - 1, int(fy)))
        y1 = min(h - 1, y0 + 1)
        ty = max(0.0, min(1.0, fy - y0))
        r0, r1 = rows[y0], rows[y1]
        drow = out[oy + y]
        for x in range(tw):
            fx = (x + 0.5) * sx_step - 0.5
            x0 = max(0, min(w - 1, int(fx)))
            x1 = min(w - 1, x0 + 1)
            tx = max(0.0, min(1.0, fx - x0))
            pr = pg = pb = pa = 0.0
            for sr, wy in ((r0, 1.0 - ty), (r1, ty)):
                for ix, wx in ((x0, 1.0 - tx), (x1, tx)):
                    wxy = wx * wy
                    idx = ix * 4
                    a = sr[idx + 3] * wxy
                    pr += sr[idx] * a
                    pg += sr[idx + 1] * a
                    pb += sr[idx + 2] * a
                    pa += a
            di = (ox + x) * 4
            if pa > 0.5:
                drow[di] = min(255, int(pr / pa + 0.5))
                drow[di + 1] = min(255, int(pg / pa + 0.5))
                drow[di + 2] = min(255, int(pb / pa + 0.5))
                drow[di + 3] = min(255, int(pa + 0.5))
    return out
