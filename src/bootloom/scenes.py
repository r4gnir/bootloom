"""Drawing primitives and the plain 960×540 canvas used for local previews."""
from functools import lru_cache
from math import sqrt


@lru_cache(maxsize=256)
def ink(color):
    return bytes.fromhex(color + "ff")


def mix(a, b, t):
    return bytes(round(x + (y-x)*t) for x, y in zip(ink(a), ink(b))).hex()[:6]


class Canvas:
    def __init__(self, stops, scale):
        self.scale = scale
        self.w, self.h = 960 * scale, 540 * scale
        self.rows = []
        for (y0, a), (y1, b) in zip(stops, stops[1:]):
            n = (y1-y0)*scale
            self.rows.extend(bytearray(ink(mix(a, b, y/n)) * self.w) for y in range(n))

    def span(self, x0, x1, y, color):
        l, r = max(0, round(x0)), min(self.w, round(x1))
        if l < r and 0 <= y < self.h:
            self.rows[y][4*l:4*r] = ink(color) * (r-l)

    def box(self, x, y, w, h, color):
        s = self.scale
        for j in range(round(y*s), round((y+h)*s)):
            self.span(x*s, (x+w)*s, j, color)

    def oval(self, x, y, rx, ry, color):
        s = self.scale
        for j in range(round((y-ry)*s), round((y+ry)*s)):
            dx = rx*s*sqrt(max(0, 1 - ((j+.5-y*s)/(ry*s))**2))
            self.span(x*s-dx, x*s+dx, j, color)

    def halo(self, x, y, radius, spread, color):
        """Feather a luminous disk into the sky's existing vertical gradient."""
        s = self.scale
        outer = radius + spread
        for j in range(max(0, (y-outer)*s), min(self.h, (y+outer)*s)):
            bg = self.rows[j][:3].hex()
            dy = (j+.5)/s-y
            for rad in range(outer, max(radius, int(abs(dy))), -1):
                dx = s*sqrt(rad**2-dy**2)
                self.span(x*s-dx, x*s+dx, j, mix(bg, color, ((outer-rad)/spread)**2))

    def poly(self, color, *points):
        s = self.scale
        edges = {}
        for (x, y), (u, v) in zip(points, points[1:]+points[:1]):
            if v == y:
                continue
            lo, hi = sorted((round(y*s), round(v*s)))
            for j in range(max(lo, 0), min(hi, self.h)):
                edges.setdefault(j, []).append(x*s + (j+.5-y*s)*(u-x)/(v-y))
        for j, xs in edges.items():
            xs.sort()
            for l, r in zip(xs[::2], xs[1::2]):
                self.span(l, r, j, color)

    def line(self, a, b, color, width=1):
        x, y = a
        u, v = b
        n = max(1, round(max(abs(x-u), abs(y-v))*self.scale))
        for i in range(n+1):
            self.box(x+(u-x)*i/n, y+(v-y)*i/n, width, width, color)

    def stars(self, rng, count, horizon, tint):
        for i in range(count):
            x, y = rng.randrange(960), rng.randrange(horizon)
            self.box(x, y, 1, 1, tint if i % 3 else "ffffff")
            if i % 27 == 0:
                self.box(x-2, y, 5, .95, tint)
                self.box(x, y-3, .95, 7, tint)
                self.box(x, y, 1, 1, "ffffff")


def solid():
    """Return independent rows so Studio can overlay the layout diagram in place."""
    return Canvas([(0, "202020"), (540, "202020")], 1).rows
