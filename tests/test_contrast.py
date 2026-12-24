"""Measure actual composited panel and nine-slice pixels, not just palette colors."""
import tempfile
import unittest
from pathlib import Path

from test_all import build, colors, config, draw, preview, setUpModule
from bootloom import layouts


def over(row, x, bg):
    r, g, b, a = row[4*x:4*x+4]
    return tuple(round(v) for v in colors.blend((r, g, b), a/255, bg))


class RenderedContrast(unittest.TestCase):
    def test_selection_pixels_over_extreme_wallpapers(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bg, mode in [((255, 255, 255), "dark"), ((0, 0, 0), "light")]:
                pal = colors.build_palette("nord", mode, backdrop_extremes=(bg, bg))
                for layout in config.LAYOUTS:
                    for surface in config.PANEL_STYLES:
                        cfg = config.Config(layout=layout, panel_style=surface, mode=mode)
                        geom = layouts.compute(cfg, 480, 270)
                        blur = [bytes(bg) * geom.pw] * geom.ph if geom.panel_style in ("glass", "frosted") else None
                        panel = list(build._panel_rows(cfg, geom, pal, blur))
                        menu, item = geom.menu, geom.item
                        width = menu.w - geom.scroll_w - item.pad
                        card = None
                        if geom.menu.use_cards:
                            draw.write_item_cards(Path(tmp), geom.sel_r, (*pal.panel, round(255 * pal.alpha)),
                                                  (*pal.dim, 130), padding=item.pad)
                            card = preview._nine(Path(tmp), "item", width, item.h + 2 * item.pad)
                        for style in config.SELECTIONS:
                            draw.write_selection(Path(tmp), style, geom.sel_r, (*pal.accent, 255),
                                                 (*pal.sel_fill, 255), geom.sel_bw, geom.stripe,
                                                 base_fill=(*pal.panel, 255), text=pal.text, padding=item.pad)
                            rows = preview._nine(Path(tmp), "select", width, item.h + 2 * item.pad)
                            y = len(rows) // 2
                            for x in (width // 4, width // 2, int(0.8 * width)):
                                base = over(panel[geom.shadow + menu.y + y],
                                            geom.shadow + menu.x + item.pad + x, bg)
                                under = over(rows[y], x, base)
                                ink = colors.selection_ink(style, pal)
                                with self.subTest(mode=mode, layout=layout, surface=surface, style=style, x=x):
                                    self.assertGreaterEqual(colors.contrast(ink, under), colors.TARGET_SOFT)
                                    regular = over(card[y], x, base) if card else base
                                    self.assertGreaterEqual(colors.contrast(pal.text, regular), colors.TARGET_TEXT)
