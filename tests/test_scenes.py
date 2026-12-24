"""The framed starter collection and its native GRUB pixmaps."""
from pathlib import Path
import tempfile
import unittest

from test_all import (HAVE_MKFONT, build, bundles, colors, config, draw, layouts, pngio,
                      presets, preview, setUpModule, studio)
from bootloom.bootloaders import refind


class FramedPackTests(unittest.TestCase):
    def test_glass_with_frame_zero_blur_retains_rgb(self):
        cfg = presets.apply_pack(config.Config(), "neon-arcade")
        cfg.panel_style = "glass"
        rgba = [bytes((10, 20, 30, 255, 70, 80, 90, 255))] * 2
        self.assertEqual(draw.box_blur_rows(rgba, 2, 2, cfg.blur_radius),
                         [bytes((10, 20, 30, 70, 80, 90))] * 2)

    def test_packs_are_distinct_and_leave_machine_settings_alone(self):
        settings = set()
        for name in presets.FRAMED_PACKS:
            cfg = config.Config(resolution="1920x1200", bootloader="refind", timeout=18,
                                default_entry="Windows", hide_entries={"test": True})
            old = {k: getattr(cfg, k) for k in config.BOOT_KEYS + config.SECURITY_KEYS}
            presets.apply_pack(cfg, name).validate()
            self.assertEqual(cfg.resolution, "1920x1200")
            self.assertEqual(cfg.hide_entries, {"test": True})
            self.assertEqual(old, {k: getattr(cfg, k) for k in old})
            self.assertEqual(cfg, config.parse(config.dump(cfg)))
            self.assertEqual(cfg.wallpaper, "builtin:solid")
            settings.add((cfg.frame, cfg.selection))
            for w, h in ((1280,720), (1920,1080), (2560,1440), (3840,2160), (1920,1200)):
                g = layouts.compute(cfg, w, h)
                self.assertGreaterEqual(g.menu.rows, 3)
                self.assertEqual(g.menu.h, g.item.pitch*g.menu.rows)
                self.assertGreaterEqual(g.item.sp, 2*g.item.pad)
                self.assertLessEqual(g.menu.y + g.menu.h, g.bar.y)
                self.assertLessEqual(g.x0 + g.pw, w)
                self.assertLessEqual(g.y0 + g.ph, h)
        self.assertEqual(len(settings), 7)
        with self.assertRaises(config.ConfigError):
            config.parse("[theme]\nframe = other")
        with self.assertRaises(build.BuildError):
            build.collect_wallpapers(config.Config(wallpaper="builtin:../unexpected"))

    def test_frame_controls_mix_with_every_layout(self):
        sizes = ((1280, 720), (1920, 1080), (2560, 1440), (3840, 2160), (1920, 1200))
        for name in presets.FRAMED_PACKS:
            cfg = presets.apply_pack(config.Config(), name)
            for layout in config.LAYOUTS:
                cfg.layout = layout
                for scale in (.7, 1, 1.4):
                    cfg.font_scale = scale
                    for w, h in sizes:
                        with self.subTest(name=name, layout=layout, scale=scale, size=(w, h)):
                            g = layouts.compute(cfg, w, h)
                            self.assertTrue(0 <= g.x0 <= w - g.pw)
                            self.assertTrue(0 <= g.y0 <= h - g.ph)
                            self.assertGreaterEqual(g.menu.rows, 3)
                            self.assertGreaterEqual(g.item.pad, g.sel_r)
                            self.assertGreaterEqual(g.item.sp, 2*g.item.pad)
                            self.assertEqual(g.item.pitch, g.item.h + g.item.sp)
                            self.assertEqual(g.menu.h, g.menu.rows*g.item.pitch)
                            self.assertLessEqual(g.menu.y + g.menu.h, g.bar.y)

    def test_frames_keep_native_labels_and_menu_clear(self):
        pal = colors.build_palette("nord")
        for layout in ("box", "terminal", "editorial", "cinematic", "right"):
            cfg = config.Config(layout=layout, frame="station", title="A custom title",
                                footer="A custom footer", panel_shadow=12)
            g = layouts.compute(cfg, 960, 540, measure=lambda text, face: 340)
            rows = build._panel_surface(cfg, g, pal, None)
            for frame in config.FRAMES[1:]:
                panel = draw.menu_details(rows, g, pal, frame)
                self.assertNotEqual(panel, rows)
                for x, y, width, height in g.frame_clearance:
                    start = 4 * (g.shadow + max(0, x))
                    end = 4 * (g.shadow + min(g.pw, x + width))
                    for j in range(y, min(g.ph, y + height)):
                        self.assertEqual(panel[j+g.shadow][start:end], rows[j+g.shadow][start:end])

    def test_frame_override_survives_switching_and_export(self):
        cfg = config.parse("[theme]\npreset = cut-paper\nframe = none")
        self.assertEqual(config.parse(config.dump(cfg, appearance=True)).frame, "none")
        cfg.title = "My systems"
        presets.apply_pack(cfg, "frosted-nord")
        self.assertEqual((cfg.title, cfg.frame, cfg.wallpaper), ("My systems", "none", "builtin:solid"))
        self.assertEqual(cfg.footer, config.Config().footer)
        self.assertNotIn("frame =", config.dump(cfg, appearance=True))

    def test_static_samples_and_refind_tiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp)/"sample.png"
            for kind, keys, size in (("frame", presets.FRAMED_PACKS, (320,180)),
                                     ("selection", config.SELECTIONS, (200,48))):
                samples = set()
                for name in keys:
                    data = studio._design_sample(kind, name)
                    samples.add(data)
                    dst.write_bytes(data)
                    self.assertEqual(pngio.png_size(dst), size)
                self.assertEqual(len(samples), len(keys))
                with self.assertRaises(ValueError):
                    studio._design_sample(kind, "../../foo")
            for name in presets.FRAMED_PACKS:
                cfg = presets.apply_pack(config.Config(), name)
                for size in (64, 111):
                    refind._write_selection_tile(dst, size, cfg.selection, colors.build_palette(cfg.colors))
                    self.assertEqual(pngio.read_png(dst)[:2], (size, size))

    def test_refind_tile_fill_preserves_a_visible_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "tile.png"
            pal = colors.build_palette()
            for style in config.SELECTIONS:
                for pct in (-1, 0, 55, 100):
                    with self.subTest(style=style, transparency=pct):
                        refind._write_selection_tile(dst, 64, style, pal, transparency=pct)
                        w, h, rows = pngio.read_png(dst)
                        self.assertEqual((w, h), (64, 64))
                        self.assertEqual(rows[32][32*4+3], refind.tile_alpha(style, pct))
                        self.assertEqual(max(max(row[3::4]) for row in rows), 255)

    def test_frame_bundle_materializes_solid_fill(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = config.parse("[theme]\npreset = cut-paper\nresolution = 960x540", base_dir=root)
            archive = bundles.export_bundle(cfg, root/"poster.bootloom")
            result, _ = bundles.import_bundle(archive, root/"incoming")
            self.assertEqual((result.frame, result.selection), ("poster", "slash"))
            self.assertEqual((result.base_dir/result.wallpaper).read_bytes(),
                             build.collect_wallpapers(cfg)[0].read_bytes())

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_actual_frame_and_font_contrast(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in presets.FRAMED_PACKS:
                with self.subTest(name=name):
                    cfg = config.parse(f"[theme]\npreset = {name}\nresolution = 960x540", base_dir=root)
                    result = build.build(cfg, root/name, root=tmp, bootloader="grub", want_rows=True,
                                         only_icons={"ubuntu"}, compress_level=1, log=lambda *a: None)
                    g, pal = result.layout, result.palettes[0]
                    self.assertEqual(result.warnings, [])
                    theme = (result.out/"theme.txt").read_text()
                    self.assertIn('file = "panel.png"', theme.rsplit("+ image", 1)[-1])
                    component = theme.split("+ boot_menu {", 1)[1].split("}", 1)[0]
                    height_line = next(line for line in component.splitlines() if line.strip().startswith("height ="))
                    viewport = int(height_line.split("=")[1])
                    self.assertEqual(viewport - 2*g.item.pad, g.menu.h)
                    ink = colors.selection_ink(cfg.selection, pal)
                    self.assertIn(f'selected_item_color = "{colors.hexs(ink)}"', theme)
                    width = g.menu.w - g.scroll_w - g.item.pad
                    height = g.item.h + 2*g.item.pad
                    for prefix in (("select", "item") if g.menu.use_cards else ("select",)):
                        self.assertIn(f'"{prefix}_*.png"', theme)
                        for side in ("n", "s"):
                            edge = pngio.png_size(result.out / f"{prefix}_{side}.png")[1]
                            self.assertLessEqual(edge, g.item.pad)
                            shown = (viewport + g.item.sp - 2*g.item.pad - 2*edge) // g.item.pitch
                            self.assertEqual(shown, g.menu.rows)
                        rgba = preview._nine(result.out, prefix, width, height)
                        color, target = (ink, 4.5) if prefix == "select" else (pal.text, 7.0)
                        for row in rgba[g.item.pad:-g.item.pad]:
                            pixel = row[4*(width//2):4*(width//2)+4]
                            self.assertEqual(pixel[3], 255)
                            self.assertGreaterEqual(colors.contrast(color, pixel[:3]), target)
                    preview.render(result, cfg, root/"menu.png", selected=5)
                    self.assertEqual(pngio.png_size(root/"menu.png"), (960,540))
