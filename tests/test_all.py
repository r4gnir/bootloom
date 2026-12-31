"""Unit tests. Run:  python3 -m unittest discover -s tests -v
Tests that need GRUB's grub-mkfont are skipped when it is not installed."""
from contextlib import ExitStack
from unittest.mock import patch
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import random
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from bootloom import (bootloaders, build, bundles, colors, config, cp437, distro, draw, fonts, iconpacks, icons,  # noqa: E402
                      installer, layouts, password, pngio, presets, preview, studio, wallpapers)
from bootloom.bootloaders import limine as limine_backend  # noqa: E402

HAVE_MKFONT = fonts.find_mkfont() is not None
config.MIN_W, config.MIN_H = 100, 60      # allow tiny fixture screens


def setUpModule():
    """Keep default probes, user libraries and caches inside the test fixtures."""
    ctx = ExitStack()
    unittest.addModuleCleanup(ctx.close)
    td = ctx.enter_context(tempfile.TemporaryDirectory())
    ctx.enter_context(patch.dict(os.environ, {"XDG_DATA_HOME": td, "XDG_CACHE_HOME": td, "HOME": td}))
    ctx.enter_context(patch.object(distro, "detect_resolution", return_value=(1920, 1080)))
    read_os = distro.read_os_release
    ctx.enter_context(patch.object(distro, "read_os_release",
                                   lambda root="/": read_os(td if str(root) == "/" else root)))
    detect = bootloaders.detect
    ctx.enter_context(patch.object(bootloaders, "detect", lambda root="/", mounts_file=None:
                                   detect(td if str(root) == "/" else root, mounts_file)))


def load_patcher():
    loader = importlib.machinery.SourceFileLoader("patcher", str(ROOT / "helpers" / "bootloom-patch"))
    spec = importlib.util.spec_from_loader("patcher", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def make_png(path, w, h, fn):
    rows = []
    for y in range(h):
        row = bytearray()
        for x in range(w):
            row += bytes(fn(x, y)) + b"\xff"
        rows.append(bytes(row))
    pngio.write_png(path, w, h, rows)


class FakeStats:
    def __init__(self, lo, hi, luma, hue=None):
        self.lo, self.hi, self.mean_luma, self.hue = lo, hi, luma, hue

    def extremes(self):
        return self.lo, self.hi


class PngTests(unittest.TestCase):
    def test_roundtrip_and_size(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.png"
            make_png(p, 13, 7, lambda x, y: (x * 10, y * 20, 5))
            self.assertEqual(pngio.png_size(p), (13, 7))
            w, h, rows = pngio.read_png(p)
            self.assertEqual((w, h), (13, 7))
            self.assertEqual(tuple(rows[3][4 * 4:4 * 4 + 3]), (40, 60, 5))

    def test_rejects_garbage(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.png"
            p.write_bytes(b"not a png at all")
            with self.assertRaises(pngio.PngError):
                pngio.read_png(p)

    def test_resize_cover_dimensions(self):
        rows = [bytes([i % 256, 0, 0, 255] * 40) for i in range(30)]
        out = pngio.resize_cover(40, 30, rows, 64, 36)
        self.assertEqual((len(out), len(out[0])), (36, 64 * 4))


class ColorTests(unittest.TestCase):
    def test_contrast_guarantee_for_every_palette(self):
        rnd = random.Random(7)
        for name in ["auto"] + list(colors.COLOR_CHOICES[1:]):
            for mode in ("auto", "dark", "light"):
                for _ in range(40):
                    lo = tuple(rnd.randrange(256) for _ in range(3))
                    hi = tuple(max(c, rnd.randrange(256)) for c in lo)
                    st = FakeStats(lo, hi, rnd.random(), rnd.choice([None, rnd.random()]))
                    p = colors.build_palette(name, mode, None, rnd.choice([0.5, 0.9]), st)
                    c = p.worst_case_contrasts(lo, hi)
                    self.assertGreaterEqual(c["text"], 6.99, (name, mode, c))
                    self.assertGreaterEqual(c["dim"], 4.49, (name, mode, c))
                    self.assertGreaterEqual(c["accent"], 4.49, (name, mode, c))
                    sel = colors.contrast(p.sel_text, colors.blend(p.sel_fill, 0.94, p.panel))
                    self.assertGreaterEqual(sel, 4.5, (name, mode))

    def test_dark_image_gets_light_text_and_light_image_dark_text(self):
        dark = colors.build_palette("auto", "auto", None, 0.9, FakeStats((0, 0, 20), (30, 30, 80), 0.1, 0.6))
        light = colors.build_palette("auto", "auto", None, 0.9, FakeStats((200, 210, 230), (255, 255, 255), 0.9, 0.6))
        self.assertEqual(dark.mode, "dark")
        self.assertGreater(colors.luminance(dark.text), 0.6)
        self.assertEqual(light.mode, "light")
        self.assertLess(colors.luminance(light.text), 0.2)

    def test_family_preset_follows_wallpaper_exact_variant_does_not(self):
        light_img = FakeStats((200, 200, 200), (255, 255, 255), 0.9)
        self.assertEqual(colors.build_palette("nord", "auto", None, 0.9, light_img).name, "nord-light")
        self.assertEqual(colors.build_palette("nord-dark", "auto", None, 0.9, light_img).name, "nord-dark")

    def test_unknown_image_forces_safe_opacity(self):
        p = colors.build_palette("auto", "dark", None, 0.0, colors.unknown_stats())
        lo, hi = (0, 0, 0), (255, 255, 255)
        self.assertGreaterEqual(p.worst_case_contrasts(lo, hi)["text"], 6.99)

    def test_console_color_choice(self):
        self.assertIsNone(colors.console_color((10, 10, 30)))            # dark: GRUB's light gray is fine
        self.assertIsNone(colors.console_color(None))
        for bg in ((150, 200, 255), (255, 200, 120), (240, 240, 240)):
            name = colors.console_color(bg)
            self.assertIsNotNone(name)
            self.assertGreaterEqual(colors.contrast(colors.GRUB_COLORS[name], bg), 4.5, bg)

    def test_hex_parsing(self):
        self.assertEqual(colors.parse_hex("#0a0B0c"), (10, 11, 12))
        with self.assertRaises(ValueError):
            colors.parse_hex("red")


class ConfigTests(unittest.TestCase):
    def test_defaults_and_overrides(self):
        c = config.parse("[theme]\nlayout = left\nfont_scale = 1.2\ndividers = no\n[names]\nUbuntu = Going Merry\n")
        self.assertEqual((c.layout, c.font_scale, c.dividers), ("left", 1.2, False))
        self.assertEqual(c.names, {"Ubuntu": "Going Merry"})
        self.assertEqual(config.parse(config.dump(c)).names, c.names)

    def test_rejects_bad_values(self):
        bad = ["[theme]\nlayout = zzz", '[theme]\ntitle = a"b', "[theme]\nnope = 1", "[names]\nx = it's",
               "[theme]\nmin_opacity = abc", "[theme]\nresolution = 12x12", "[theme]\nfont_scale = 3",
               "[theme]\naccent = red", "[icons]\nBad/Name = x.png", "[mystery]\na = b"]
        for text in bad:
            with self.assertRaises(config.ConfigError, msg=text):
                config.parse(text)

    def test_hash_and_semicolon_survive_in_text(self):
        c = config.parse("[theme]\nfooter = Crew #1; go\ntitle = Crew_1: ok-2.0\n")
        self.assertEqual(c.footer, "Crew #1; go")
        self.assertEqual(c.title, "Crew_1: ok-2.0")
        for bad_title in ("Crew #1; go", "123456789012345", "Cafe\u00e9", "a<b"):
            with self.assertRaises(config.ConfigError, msg=bad_title):
                config.parse(f"[theme]\ntitle = {bad_title}\n")

    def test_set_option(self):
        c = config.Config()
        config.set_option(c, "selection", "stripe")
        self.assertEqual(c.selection, "stripe")
        with self.assertRaises(config.ConfigError):
            config.set_option(c, "selection", "bogus")


class LayoutTests(unittest.TestCase):
    RES = [(1920, 1080), (3840, 2160), (1280, 720), (1920, 1200), (1366, 768)]

    def test_geometry_is_consistent_everywhere(self):
        for lay in config.LAYOUTS:
            for scale in (0.8, 1.0, 1.4):
                for W, H in self.RES:
                    cfg = config.Config(layout=lay, font_scale=scale).validate()
                    L = layouts.compute(cfg, W, H)
                    it = L.item
                    self.assertGreaterEqual(it.sp, 2 * it.pad, (lay, W, H))      # rows never overlap
                    self.assertEqual(L.menu.h, L.menu.rows * it.pitch)
                    self.assertLessEqual(L.menu.y + L.menu.h, L.ph, (lay, W, H, scale))
                    if L.bar:
                        self.assertGreaterEqual(L.bar.y, L.menu.y + L.menu.h - it.sp, (lay, W, H, scale))
                        self.assertLessEqual(L.bar.y + L.bar.h, L.ph)
                    if L.foot:
                        self.assertLessEqual(L.foot.y, L.ph)
                    self.assertLessEqual(L.pw, W)
                    self.assertLessEqual(L.ph, H)
                    self.assertGreaterEqual(L.menu.rows, 3)

    def test_options_remove_elements(self):
        cfg = config.Config(title="", footer="none", progress_bar=False).validate()
        L = layouts.compute(cfg, 1920, 1080)
        self.assertIsNone(L.title)
        self.assertIsNone(L.foot)
        self.assertIsNone(L.bar)
        self.assertEqual(L.divs, [])

    def test_font_sizes_scale_with_resolution(self):
        cfg = config.Config().validate()
        a, b = layouts.font_sizes(cfg, 1920, 1080), layouts.font_sizes(cfg, 3840, 2160)
        self.assertEqual(tuple(2 * v for v in a), b)


class DrawAndIconTests(unittest.TestCase):
    def test_selection_styles_write_nine_slices(self):
        for style in config.SELECTIONS:
            with tempfile.TemporaryDirectory() as d:
                draw.write_selection(Path(d), style, 12, (255, 200, 0, 255), (100, 50, 0, 240), 2, 5)
                names = sorted(p.name for p in Path(d).iterdir())
                self.assertEqual(names, sorted(f"select_{s}.png" for s in
                                               "nw n ne w c e sw s se".split()))

    def test_icon_styles(self):
        for style in icons.STYLES:
            with tempfile.TemporaryDirectory() as d:
                icons.write_icons(Path(d), style, (240, 240, 240), (255, 150, 0), (0, 0, 0))
                if style == "none":
                    self.assertFalse((Path(d) / "ubuntu.png").is_file())
                else:
                    self.assertTrue((Path(d) / "ubuntu.png").is_file())
                    self.assertEqual(pngio.png_size(Path(d) / "windows.png"), (64, 64))

    def test_custom_icon_validation(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            make_png(d / "mine.png", 32, 32, lambda x, y: (255, 0, 0))
            icons.write_icons(d / "out", "outline", (255,) * 3, (255, 0, 0), (0, 0, 0), {"windows": "mine.png"}, d)
            self.assertEqual((d / "out" / "windows.png").read_bytes(), (d / "mine.png").read_bytes())
            (d / "bad.png").write_bytes(b"nope")
            with self.assertRaises(ValueError):
                icons.write_icons(d / "o2", "outline", (255,) * 3, (255, 0, 0), (0, 0, 0), {"windows": "bad.png"}, d)
            with self.assertRaises(ValueError):
                icons.write_icons(d / "o3", "outline", (255,) * 3, (255, 0, 0), (0, 0, 0), {"windows": "missing.png"}, d)


class FontManifestTests(unittest.TestCase):
    def test_missing_freetype_has_actionable_hint(self):
        with patch.object(fonts, "find_mkfont", return_value="grub-mkfont"), \
                patch.object(fonts.subprocess, "run") as run:
            run.return_value.returncode = 127
            run.return_value.stderr = "error while loading shared libraries: libfreetype.so.6"
            with self.assertRaisesRegex(fonts.FontError, "freetype2"):
                fonts.make_pf2("regular.ttf", 18, "unused.pf2")
            run.assert_called_once()

    def test_bundled_fonts_match_manifest_checksums(self):
        import csv
        expected = set()
        with open(ROOT / "fonts" / "MANIFEST.tsv", newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                family = ROOT / "fonts" / r["key"]
                for face in ("regular", "bold"):
                    digest = r["sha256_" + face]
                    if digest == "-":
                        self.assertEqual(face, "bold")
                        self.assertEqual(r["bytes_" + face], "-")
                        continue
                    p = family / f"{face.title()}.{r['ext']}"
                    expected.add(p)
                    self.assertEqual(p.stat().st_size, int(r["bytes_" + face]), str(p))
                    self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), digest, str(p))
                self.assertTrue((family / "LICENSE").read_bytes().strip(), r["key"])
                self.assertIn("https://", (family / "SOURCE.txt").read_text(encoding="utf-8"), r["key"])
        self.assertEqual(expected, {p for p in (ROOT / "fonts").glob("*/*")
                                    if p.suffix.lower() in (".otf", ".ttf")})

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_every_bundled_font_converts_and_has_ascii(self):
        with tempfile.TemporaryDirectory() as d:
            for key in fonts.bundled():
                out = Path(d) / f"{key}.pf2"
                name = fonts.make_pf2(fonts.face_path(key), 24, out)
                self.assertEqual(fonts.PF2(out).name, name)
                fonts.verify(out)

    def test_resolve_errors(self):
        with self.assertRaises(fonts.FontError):
            fonts.resolve("no-such-font")


@unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def wallpaper(self, name, size, fn):
        p = self.d / name
        make_png(p, size[0], size[1], fn)
        return p

    def test_build_all_layouts_theme_text_rules(self):
        wp = self.wallpaper("w.png", (480, 270), lambda x, y: (40 + x // 8, 20, 80))
        for lay in config.LAYOUTS:
            cfg = config.parse(f"[theme]\nlayout={lay}\nwallpaper={wp}\nresolution=480x270\n")
            res = build.build(cfg, self.d / lay, log=lambda *a: None)
            txt = (self.d / lay / "theme.txt").read_text()
            blocks = [ln for ln in txt.splitlines() if ln.startswith("+")]
            self.assertTrue(blocks[-1].startswith("+ image"), "panel must be the last component")
            for key in ('terminal-width: "100%"', 'terminal-height: "100%"', 'terminal-border: "0"'):
                self.assertIn(key, txt)
            for pf in ("main", "small", "title"):
                self.assertIn(res.fonts[{"main": "main", "small": "small", "title": "title"}[pf]], txt)
            self.assertTrue((self.d / lay / "icons" / "ubuntu.png").is_file())

    def test_default_menu_fits_versioned_kernel_title(self):
        cfg = config.Config().validate()
        title = "Fedora Linux (6.19.10-300.fc44.x86_64) 44 (Cloud Edition)"
        regular, _ = fonts.resolve(cfg.font, cfg.base_dir)
        for W, H in ((1280, 720), (1920, 1080), (2560, 1440), (3840, 2160), (1920, 1200)):
            layout = layouts.compute(cfg, W, H)
            output = self.d / f"font-{W}-{H}.pf2"
            fonts.cached_pf2(regular, layout.sizes[0], output, None)
            item = layout.item
            width = layout.menu.w - item.icon - item.space - 2 * item.pad
            self.assertLessEqual(fonts.PF2(output).width(title), width, (W, H))

    def test_light_wallpaper_gives_dark_text_theme(self):
        wp = self.wallpaper("light.png", (480, 270), lambda x, y: (230, 235, 245))
        cfg = config.parse(f"[theme]\nwallpaper={wp}\nresolution=480x270\n")
        res = build.build(cfg, self.d / "o", log=lambda *a: None)
        pal = res.palettes[0]
        self.assertEqual(pal.mode, "light")
        self.assertLess(colors.luminance(pal.text), 0.2)

    def test_wallpaper_folder_makes_variants(self):
        wdir = self.d / "walls"
        wdir.mkdir()
        for i in range(3):
            make_png(wdir / f"{i}.png", 160, 90, lambda x, y, i=i: (i * 80, 40, 90))
        cfg = config.parse(f"[theme]\nwallpaper={wdir}\nresolution=160x90\n")
        res = build.build(cfg, self.d / "o", log=lambda *a: None)
        self.assertEqual(res.variants, ["", "variants/02", "variants/03"])
        for v in res.variants:
            self.assertTrue((self.d / "o" / v / "theme.txt").is_file())
            self.assertTrue((self.d / "o" / v / "background.png").is_file())
        info = json.loads((self.d / "o" / "build.json").read_text())
        self.assertEqual(len(info["palette"]), 3)

    def test_wallpaper_is_fitted_to_target_resolution(self):
        wp = self.wallpaper("w.png", (300, 100), lambda x, y: (10, 90, 10))
        cfg = config.parse(f"[theme]\nwallpaper={wp}\nresolution=320x180\n")
        res = build.build(cfg, self.d / "o", log=lambda *a: None)
        self.assertEqual(pngio.png_size(self.d / "o" / "background.png"), (320, 180))
        self.assertTrue(any("scaled" in w for w in res.warnings))

    def test_missing_wallpaper_message(self):
        cfg = config.parse("[theme]\nwallpaper=nope.png\n")
        with self.assertRaises(build.BuildError):
            build.build(cfg, self.d / "o", log=lambda *a: None)

    def test_preview_renders(self):
        wp = self.wallpaper("w.png", (480, 270), lambda x, y: (60, 30, 90))
        cfg = config.parse(f"[theme]\nwallpaper={wp}\nresolution=480x270\n")
        res = build.build(cfg, self.d / "o", log=lambda *a: None, want_rows=True)
        out = self.d / "p.png"
        preview.render(res, cfg, out)
        self.assertEqual(pngio.png_size(out), (480, 270))

    def test_cli_preview_creates_missing_output_directories(self):
        from bootloom import cli
        conf = self.d / "theme.conf"
        conf.write_text("[theme]\nwallpaper=builtin:solid\nresolution=480x270\n")
        out = self.d / "new" / "previews" / "menu.png"
        rc = cli.main(["preview", "--bootloader", "grub", "--conf", str(conf), "--out", str(out)])
        self.assertEqual(rc, 0)
        self.assertEqual(pngio.png_size(out), (480, 270))

    def test_font_checks(self):
        cfg = config.parse("[theme]\nfont = dejavu-sans\nfooter = Café → ok\n")
        wp = self.wallpaper("x.png", (160, 90), lambda x, y: (0, 0, 0))
        cfg.wallpaper = str(wp)
        cfg.resolution = "160x90"
        res = build.build(cfg, self.d / "o", log=lambda *a: None)
        self.assertFalse([w for w in res.warnings if "missing from font" in w])


class PasswordTests(unittest.TestCase):
    def test_hash_format_and_verify(self):
        enc = password.make_hash("correct horse battery", 2000)
        parts = enc.split(".")
        self.assertEqual(parts[:3], ["grub", "pbkdf2", "sha512"])
        self.assertEqual(parts[3], "2000")
        self.assertEqual(len(parts[4]), 128)
        self.assertEqual(len(parts[5]), 128)
        self.assertTrue(password.verify("correct horse battery", enc))
        self.assertFalse(password.verify("wrong password", enc))

    def test_known_vector(self):
        # Salt fixed: result must equal hashlib's PBKDF2-HMAC-SHA512 (what grub-mkpasswd-pbkdf2 computes).
        salt = bytes(range(64))
        enc = password.make_hash("pw-for-test", 1000, salt)
        expect = hashlib.pbkdf2_hmac("sha512", b"pw-for-test", salt, 1000, 64).hex().upper()
        self.assertTrue(enc.endswith("." + expect))

    def test_empty_rejected(self):
        with self.assertRaises(ValueError):
            password.make_hash("")


class PatcherTests(unittest.TestCase):
    CFG = """menuentry 'Ubuntu' --class ubuntu --class gnu-linux $menuentry_id_option 'gnulinux-simple-1' {
submenu 'Advanced options for Ubuntu' $menuentry_id_option 'x' {
\tmenuentry 'Ubuntu, with Linux 6.8.0-45-generic' --class ubuntu {
menuentry 'Windows Boot Manager (on /dev/nvme0n1p1)' --class windows --class os $menuentry_id_option 'osprober-efi-ABCD' {
menuentry "Restart" --class restart { reboot }
menuentry 'It'\\''s mine' --class x {
menuentry 'Locked' --users admin {
"""

    def setUp(self):
        self.p = load_patcher()

    def test_unrestricted_everywhere_except_explicit_users(self):
        new, n = self.p.patch_text(self.CFG, {}, True)
        self.assertEqual(self.p.unrestricted_gaps(new), [])
        self.assertIn("menuentry 'Locked' --users admin {", new)      # explicit --users is left alone
        self.assertIn("menuentry 'It'\\''s mine' --unrestricted --class x {", new)
        self.assertIn('menuentry "Restart" --unrestricted', new)

    def test_rename_keeps_suffix_and_is_idempotent(self):
        names = {"Ubuntu": "Going Merry", "Windows Boot Manager": "Marineford"}
        new, _ = self.p.patch_text(self.CFG, names, False)
        self.assertIn("menuentry 'Going Merry' --class ubuntu", new)
        self.assertIn("'Going Merry, with Linux 6.8.0-45-generic'", new)
        self.assertIn("'Marineford (on /dev/nvme0n1p1)'", new)
        self.assertIn("'Advanced options for Ubuntu'", new)           # not an exact/boundary match
        again, n2 = self.p.patch_text(new, names, False)
        self.assertEqual((again, n2), (new, 0))

    def test_rename_that_contains_the_key_does_not_grow(self):
        names = {"Ubuntu": "Ubuntu (Sunny)"}
        once, _ = self.p.patch_text("menuentry 'Ubuntu' {", names, False)
        twice, _ = self.p.patch_text(once, names, False)
        self.assertEqual(once, twice)

    def test_main_patches_file_atomically_and_keeps_mode(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "grub.cfg"
            cfg.write_text(self.CFG)
            os.chmod(cfg, 0o444)
            conf = Path(d) / "patch.json"
            conf.write_text(json.dumps({"cfg": str(cfg), "names": {"Ubuntu": "Sunny"}, "unrestricted": True}))
            with patch.object(self.p, "script_check", return_value=True) as checked:
                self.assertEqual(self.p.main(["--config", str(conf), "--quiet"]), 0)
                checked.assert_called_once()
                self.assertEqual(checked.call_args.args[0], cfg.read_text())
            text = cfg.read_text()
            self.assertIn("'Sunny'", text)
            self.assertEqual(oct(cfg.stat().st_mode & 0o777), "0o444")

    def test_console_color_inserted_once_into_multiline_entries(self):
        cfg = "set color_normal=blue/black\nmenuentry 'A' --class x {\n\tinsmod ext2\n}\nmenuentry 'B' { true }\n"
        console = self.p.console_setting(cfg)
        self.assertEqual(console, "blue/black")
        once, n = self.p.patch_text(cfg, {}, False, console)
        self.assertIn("{\n\tset color_normal=blue/black\n\tinsmod ext2", once)
        self.assertEqual(once.count("\tset color_normal="), 1)       # single-line entry untouched
        twice, n2 = self.p.patch_text(once, {}, False, console)
        self.assertEqual((twice, n2), (once, 0))

    @unittest.skipUnless(distro.find_command(["grub-script-check", "grub2-script-check"]),
                         "GRUB script checker not installed")
    def test_verify_rejects_unclosed_menu_and_accepts_valid_menu(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "grub.cfg"
            cfg.write_text("menuentry 'A' {\n")
            conf = Path(d) / "patch.json"
            conf.write_text(json.dumps({"cfg": str(cfg), "names": {}, "unrestricted": False}))
            self.assertEqual(self.p.main(["--config", str(conf), "--verify"]), 4)
            self.assertEqual(cfg.read_text(), "menuentry 'A' {\n")
            valid = "menuentry 'A' {\n    true\n}\n"
            cfg.write_text(valid)
            self.assertEqual(self.p.main(["--config", str(conf), "--verify"]), 0)
            self.assertEqual(cfg.read_text(), valid)


class DistroTests(unittest.TestCase):
    def test_detection(self):
        cases = {
            'ID=ubuntu\nID_LIKE=debian': "debian", 'ID=linuxmint\nID_LIKE="ubuntu debian"': "debian",
            'ID=arch': "arch", 'ID=endeavouros\nID_LIKE=arch': "arch", 'ID=fedora': "fedora",
            'ID=rocky\nID_LIKE="rhel centos fedora"': "fedora", 'ID=opensuse-tumbleweed\nID_LIKE="opensuse suse"': "suse",
            'ID=void': "void", 'ID=gentoo': "gentoo", 'ID=mystery\nID_LIKE="debian"': "debian",
            'ID=mystery': None, 'ID=nixos': "unsupported:nixos",
        }
        for text, want in cases.items():
            self.assertEqual(distro.detect(text)[0], want, text)

    def test_every_family_has_required_keys(self):
        for k, f in distro.FAMILIES.items():
            for key in ("label", "cfg", "themes", "mkconfig", "hint"):
                self.assertIn(key, f, k)


class InstallerTests(unittest.TestCase):
    def test_managed_block_roundtrip_leaves_user_lines(self):
        cfg = config.Config().validate()
        original = "GRUB_DEFAULT=0\nGRUB_TERMINAL=console\n"
        blk = installer.managed_block("/boot/grub/themes/bootloom/theme.txt", (1920, 1080), cfg)
        once = installer.with_block(original, blk)
        twice = installer.with_block(once, blk)
        self.assertEqual(once, twice)
        self.assertIn("GRUB_GFXPAYLOAD_LINUX=keep", once)
        self.assertEqual(installer.without_block(once).strip(), original.strip())

    def test_grub_d_script_is_valid_posix_sh(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "41_bootloom"
            p.write_text(installer.grub_d_script())
            res = subprocess.run(["sh", "-n", str(p)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_console_dropin_still_emits_theme_and_explicit_timeout(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            theme = root / "themes/bootloom"
            theme.mkdir(parents=True)
            (root / "grub-mkconfig_lib").write_text(
                'make_system_path_relative_to_its_root() { echo /themes/bootloom; }\n')
            for terminal, timeout in (("console", 6), ("gfxterm", None), ("serial", 0)):
                with self.subTest(terminal=terminal):
                    script = installer.grub_d_script(resolution=(1280, 720), timeout=timeout)
                    env = dict(os.environ, pkgdatadir=d, GRUB_THEME=str(theme / "theme.txt"),
                               GRUB_TERMINAL_OUTPUT=terminal)
                    rendered = subprocess.run(["sh"], input=script, text=True, env=env,
                                              capture_output=True, check=True).stdout
                    self.assertIn("set theme=($root)/themes/bootloom/theme.txt", rendered)
                    terminals = [line for line in rendered.splitlines() if line.startswith("terminal_output")]
                    expected = {"console": ["terminal_output gfxterm"], "gfxterm": [],
                                "serial": ["terminal_output serial gfxterm"]}
                    self.assertEqual(terminals, expected[terminal])
                    self.assertEqual("set timeout=" in rendered, timeout == 6)
                    if timeout == 6:
                        self.assertIn("set gfxmode=1280x720,auto", rendered)
                        self.assertIn("set timeout=6", rendered)
                        self.assertIn("recordfail", rendered)
                        self.assertIn("boot_once", rendered)

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_fake_root_install_dry_run_and_uninstall(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            root = d / "root"
            (root / "etc/default").mkdir(parents=True)
            (root / "etc/os-release").write_text('ID=ubuntu\nID_LIKE=debian\n')
            (root / "etc/default/grub").write_text("GRUB_DEFAULT=0\n")
            (root / "etc/default/grub").chmod(0o640)
            make_png(d / "w.png", 160, 90, lambda x, y: (30, 30, 90))
            cfg = config.parse(f"[theme]\nwallpaper={d / 'w.png'}\nresolution=160x90\n[names]\nUbuntu = Ubuntu Desktop\n",
                               base_dir=d)
            logs = []
            installer.install(cfg, dict(root=str(root), dry_run=True), log=logs.append, ask=False)
            self.assertFalse((root / "boot").exists(), "dry run must not write anything")
            self.assertTrue(any("GRUB_THEME" in line for line in logs))
            (root / "boot/grub").mkdir(parents=True)
            (root / "boot/grub/grub.cfg").write_text("menuentry 'Ubuntu' { true }\n")
            installer.install(cfg, dict(root=str(root), lock=True, password_value="correct horse battery"),
                              log=lambda *a: None, ask=False)
            self.assertTrue((root / "boot/grub/themes/bootloom/theme.txt").is_file())
            for name in ("grub", "grub.bak-bootloom"):
                self.assertEqual((root / "etc/default" / name).stat().st_mode & 0o777, 0o640)
            self.assertEqual(oct((root / "etc/grub.d/01_bootloom_password").stat().st_mode & 0o777), "0o700")
            self.assertIn("password_pbkdf2 admin grub.pbkdf2.sha512.", (root / "etc/grub.d/01_bootloom_password").read_text())
            self.assertNotIn("correct horse", (root / "etc/grub.d/01_bootloom_password").read_text())
            pj = json.loads((root / "etc/bootloom/patch.json").read_text())
            self.assertTrue(pj["unrestricted"])
            self.assertEqual(pj["names"], {"Ubuntu": "Ubuntu Desktop"})
            self.assertTrue((root / "etc/kernel/postinst.d/zzz-bootloom-patch").is_file())
            self.assertTrue(installer.doctor(dict(root=str(root)), log=lambda *a: None) is not None)
            installer.uninstall(dict(root=str(root)), log=lambda *a: None)
            self.assertEqual((root / "etc/default/grub").read_text().strip(), "GRUB_DEFAULT=0")
            self.assertEqual((root / "etc/default/grub").stat().st_mode & 0o777, 0o640)
            for gone in ("boot/grub/themes/bootloom", "etc/grub.d/41_bootloom", "etc/grub.d/01_bootloom_password",
                         "etc/bootloom", "usr/local/sbin/bootloom-patch"):
                self.assertFalse((root / gone).exists(), gone)

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_bright_wallpaper_enables_console_patch(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            root = d / "root"
            (root / "etc/default").mkdir(parents=True)
            (root / "etc/os-release").write_text("ID=arch\n")
            (root / "etc/default/grub").write_text("GRUB_DEFAULT=0\n")
            (root / "boot/grub").mkdir(parents=True)
            (root / "boot/grub/grub.cfg").write_text("menuentry 'Arch' { true }\n")
            make_png(d / "w.png", 160, 90, lambda x, y: (240, 240, 250))
            cfg = config.parse(f"[theme]\nwallpaper={d / 'w.png'}\nresolution=160x90\n", base_dir=d)
            installer.install(cfg, dict(root=str(root)), log=lambda *a: None, ask=False)
            self.assertTrue(json.loads((root / "etc/bootloom/patch.json").read_text())["console"])
            self.assertTrue((root / "usr/local/sbin/bootloom-patch").is_file())

    def test_unknown_distro_errors_when_not_interactive(self):
        with self.assertRaises(installer.InstallError):
            installer.pick_family({}, "ID=weird\n", ask=False)
        with self.assertRaises(installer.InstallError):
            installer.pick_family({}, "ID=nixos\n", ask=False)
        self.assertEqual(installer.pick_family({"distro": "arch"}, "", ask=False)[0], "arch")

    def test_priv_refuses_unexpected_theme_path(self):
        p = installer.Priv("/", dry=True, log=lambda *a: None)
        with self.assertRaises(installer.InstallError):
            p.copytree("/tmp/x", "/etc")


class NewVisualAndPresetTests(unittest.TestCase):
    def test_blur_shadow_cards_and_circular_assets(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            rows = [bytes([((x * 13 + y * 7) % 256), 90, 140, 255] * 1) for y in range(60) for x in range(80)]
            img_rows = [b"".join(rows[y * 80:(y + 1) * 80]) for y in range(60)]
            blurred = draw.box_blur_rows(img_rows, 80, 60, 8)
            self.assertEqual((len(blurred), len(blurred[0])), (60, 80 * 3))
            ext = colors.region_extremes(blurred, 80, 60)
            self.assertLessEqual(ext[0][0], ext[1][0])

            panel = draw.frosted_panel(blurred, 80, 60, 10, (20, 30, 50, 140), (120, 180, 255, 255), 2, shadow=8)
            self.assertEqual((len(panel), len(panel[0])), (60 + 16, (80 + 16) * 4))

            draw.write_item_cards(d, 8, (25, 30, 45, 180), (120, 160, 220, 120), 1)
            self.assertTrue((d / "item_c.png").is_file())
            draw.write_circular_progress(d, 64, (130, 190, 255, 255), (30, 35, 50, 220))
            self.assertTrue((d / "circle_center.png").is_file())
            self.assertTrue((d / "circle_tick.png").is_file())

    def test_external_pywal_and_matugen_palettes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            wal_p = d / "wal.json"
            wal_p.write_text(json.dumps({
                "special": {"background": "#1a1b26", "foreground": "#c0caf5"},
                "colors": {"color0": "#1a1b26", "color4": "#7aa2f7", "color8": "#565f89"},
            }))
            p1 = colors.build_palette(f"pywal:{wal_p}", "auto", None, 0.7, FakeStats((20, 20, 30), (80, 90, 120), 0.2))
            self.assertEqual(p1.name, "pywal")
            self.assertGreaterEqual(p1.worst_case_contrasts((20, 20, 30), (80, 90, 120))["text"], 6.99)

            mat_p = d / "matugen.json"
            mat_p.write_text(json.dumps({
                "colors": {
                    "dark": {"surface": "#141218", "on_surface": "#e6e1e5", "on_surface_variant": "#cac4d0",
                             "primary": "#d0bcff", "primary_container": "#4f378b"},
                    "light": {"surface": "#fef7ff", "on_surface": "#1d1b20", "on_surface_variant": "#49454f",
                              "primary": "#6750a4", "primary_container": "#eaddff"},
                }
            }))
            p2 = colors.build_palette(f"matugen:{mat_p}", "light", None, 0.8, FakeStats((210, 210, 220), (245, 245, 255), 0.9))
            self.assertEqual(p2.mode, "light")
            self.assertGreaterEqual(p2.worst_case_contrasts((210, 210, 220), (245, 245, 255))["text"], 6.99)

    def test_starter_packs_and_resolution_aliases(self):
        for name in presets.STARTER_PACKS:
            c = config.parse(f"[theme]\npreset = {name}\nresolution = 4k\n")
            self.assertEqual(c.preset, name)
            self.assertEqual(c.size(), (3840, 2160))
            dumped = config.parse(config.dump(c))
            self.assertEqual(dumped.layout, c.layout)

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_build_new_layouts_and_starter_packs(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            wp = d / "w.png"
            make_png(wp, 320, 180, lambda x, y: (30 + (x % 40), 40, 70 + (y % 40)))
            for pname in ("frosted-nord", "cyber-cards", "retro-crt", "split-tokyo", "minimal-kanagawa", "macos-dock"):
                cfg = config.parse(f"[theme]\npreset = {pname}\nwallpaper = {wp}\nresolution = 320x180\n", base_dir=d)
                res = build.build(cfg, d / pname, want_rows=True, log=lambda *a: None)
                txt = (d / pname / "theme.txt").read_text()
                blocks = [ln for ln in txt.splitlines() if ln.startswith("+")]
                self.assertTrue(blocks[-1].startswith("+ image"), pname)
                if cfg.layout == "cards":
                    self.assertIn('item_pixmap_style = "item_*.png"', txt)
                if cfg.effective_progress_style() == "circular":
                    self.assertIn("+ circular_progress", txt)
                    self.assertTrue((d / pname / "circle_tick.png").is_file())
                if cfg.layout == "split":
                    self.assertTrue((d / pname / "hero.png").is_file())
                out_p = d / f"{pname}_preview.png"
                preview.render(res, cfg, out_p)
                self.assertEqual(pngio.png_size(out_p), (320, 180))


class BtrfsHideBundleAndStudioTests(unittest.TestCase):
    def test_btrfs_savedefault_guard_and_doctor(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            mounts = d / "mounts"
            mounts.write_text("/dev/nvme0n1p2 / btrfs rw,relatime 0 0\n")
            self.assertEqual(distro.boot_filesystem("/boot/grub", str(mounts))[0], "btrfs")
            cfg = config.parse("[grub]\nremember_last = true\n")
            with self.assertRaises(installer.InstallError):
                installer.check_btrfs_savedefault(cfg, mounts_file=str(mounts))

            mounts.write_text("/dev/nvme0n1p2 / btrfs rw 0 0\n/dev/nvme0n1p1 /boot ext4 rw 0 0\n")
            self.assertEqual(distro.boot_filesystem("/boot/grub", str(mounts))[0], "ext4")
            installer.check_btrfs_savedefault(cfg, mounts_file=str(mounts))

    def test_patcher_hide_entries_and_guards(self):
        p = load_patcher()
        cfg_txt = (
            "menuentry 'Ubuntu' --class ubuntu {\n\tlinux /vmlinuz\n}\n"
            "menuentry 'Memory test (memtest86+)' --class memtest86 { true }\n"
            "submenu 'Advanced options for Ubuntu' {\n\tmenuentry 'Recovery' { true }\n}\n"
        )
        out, changed = p.patch_text(cfg_txt, {}, False, hide=["Memory test"], default_entry="Ubuntu")
        self.assertGreater(changed, 0)
        self.assertNotIn("menuentry 'Memory test", out)
        self.assertIn("# bootloom hidden: Memory test (memtest86+)", out)
        self.assertIn("menuentry 'Ubuntu'", out)
        with self.assertRaises(ValueError):
            p.patch_text(cfg_txt, {}, False, hide=["Ubuntu"], default_entry="Ubuntu")
        with self.assertRaises(ValueError):
            p.patch_text("menuentry 'Only' { true }\n", {}, False, hide=["Only"], default_entry="0")

    def test_bundle_export_import_and_zip_slip_guard(self):
        import zipfile
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            make_png(d / "wall.png", 120, 80, lambda x, y: (20, 50, 90))
            make_png(d / "ico.png", 16, 16, lambda x, y: (255, 255, 0))
            cfg = config.parse(f"[theme]\nwallpaper = wall.png\n[icons]\nwindows = ico.png\n", base_dir=d)
            zpath = d / "out.bootloom"
            cover_p = d / "cover.png"
            make_png(cover_p, 80, 45, lambda x, y: (40, 80, 120))
            cust_pack = d / "iconpacks" / "my-custom"
            cust_pack.mkdir(parents=True)
            make_png(cust_pack / "ubuntu.png", 32, 32, lambda x, y: (230, 90, 30))
            cfg_custom = config.parse(
                f"[theme]\nwallpaper = wall.png\nicon_pack = my-custom\n[icons]\nwindows = ico.png\n",
                base_dir=d,
            )
            bundles.export_bundle(
                cfg_custom, zpath,
                metadata={"name": "Nord Creator", "author": "Tester", "version": "1.2.0", "license": "MIT"},
                preview_png=cover_p,
            )
            imp_dir = d / "imported"
            imp_cfg, conf_p = bundles.import_bundle(zpath, imp_dir)
            self.assertTrue(conf_p.is_file())
            self.assertEqual(imp_cfg.wallpaper, "assets/wallpaper.png")
            self.assertTrue((imp_dir / "assets/icons/windows.png").is_file())
            self.assertTrue((imp_dir / "assets/iconpacks/my-custom/ubuntu.png").is_file())
            self.assertTrue((imp_dir / "preview.png").is_file())
            man = bundles.read_theme_manifest(imp_dir)
            self.assertEqual(man["name"], "Nord Creator")
            self.assertEqual(man["author"], "Tester")
            self.assertEqual(man["version"], "1.2.0")

            ws = d / "buyer_ws"
            ws.mkdir()
            applied_cfg = bundles.apply_imported_theme_assets(imp_dir, imp_cfg, ws)
            self.assertTrue((ws / applied_cfg.wallpaper).is_file())
            self.assertTrue((ws / "iconpacks" / "my-custom" / "ubuntu.png").is_file())

            evil = d / "evil.zip"
            with zipfile.ZipFile(evil, "w") as zf:
                zf.writestr("../../evil.txt", "boom")
            with self.assertRaises(bundles.BundleError):
                bundles.import_bundle(evil, d / "bad_out")

    def test_applying_themes_preserves_imported_wallpapers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / "workspace"
            workspace.mkdir()
            originals = workspace / "walls"
            originals.mkdir()
            make_png(originals / "wallpaper.png", 8, 8, lambda x, y: (0, 255, 0))
            original_bytes = (originals / "wallpaper.png").read_bytes()

            archives = []
            for name, rgb in (("first", (255, 0, 0)), ("second", (0, 0, 255))):
                make_png(root / f"{name}.png", 8, 8, lambda x, y: rgb)
                cfg = config.parse(f"[theme]\nwallpaper = {name}.png\n", base_dir=root)
                archive = root / f"{name}.bootloom"
                bundles.export_bundle(cfg, archive)
                archives.append({"archive_path": archive})

            first, second = (bundles.apply_theme_entry(entry, workspace) for entry in archives)
            self.assertNotEqual(first.wallpaper, second.wallpaper)
            self.assertEqual((workspace / first.wallpaper).read_bytes(), (root / "first.png").read_bytes())
            self.assertEqual((workspace / second.wallpaper).read_bytes(), (root / "second.png").read_bytes())
            self.assertEqual((originals / "wallpaper.png").read_bytes(), original_bytes)
            self.assertEqual(bundles.apply_theme_entry(archives[0], workspace).wallpaper, first.wallpaper)

            source_walls = root / "source-walls"
            source_walls.mkdir()
            for name in ("first.png", "second.png"):
                (source_walls / name).write_bytes((root / name).read_bytes())
            cfg = config.parse("[theme]\nwallpaper = source-walls\n", base_dir=root)
            applied = bundles.apply_imported_theme_assets(root, cfg, workspace)
            self.assertEqual({p.name for p in build.collect_wallpapers(applied)}, {"first.png", "second.png"})
            self.assertIn(applied.wallpaper, studio._list_local_wallpapers(workspace))

    def test_theme_library_skips_malformed_manifests(self):
        import zipfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "themes"
            for name in ("valid", "bad-folder"):
                theme = library / name
                theme.mkdir(parents=True)
                (theme / "theme.conf").write_text("[theme]\n")
            (library / "bad-folder" / "manifest.json").write_text("[]")
            with zipfile.ZipFile(library / "bad-archive.bootloom", "w") as archive:
                archive.writestr("theme.conf", "[theme]\n")
                archive.writestr("manifest.json", '{"tags": 42}')

            with patch.object(bundles, "repo_themes_dir", return_value=root / "repo"), \
                 patch.object(bundles, "user_themes_dir", return_value=root / "user"):
                self.assertEqual([theme["slug"] for theme in bundles.list_local_themes(root)], ["valid"])

    def test_wallpaper_catalog_helpers(self):
        repo, branch = wallpapers.resolve_repo_spec("dharmx-walls")
        self.assertEqual((repo, branch), ("dharmx/walls", "main"))
        with self.assertRaises(wallpapers.WallpaperError):
            wallpapers.download_image("http://example.com/a.png", Path("/tmp"))
        items = [
            {"path": "nord/lake.png", "category": "nord", "ext": ".png", "size": 100},
            {"path": "anime/hero.jpg", "category": "anime", "ext": ".jpg", "size": 100},
        ]
        self.assertEqual(len(wallpapers.filter_wallpapers(items, query="nord", png_only=True)), 1)

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_studio_http_api_and_csrf(self):
        import threading
        import urllib.error
        import urllib.request
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            make_png(d / "background.png", 160, 90, lambda x, y: (40, 60, 100))
            conf_p = d / "theme.conf"
            conf_p.write_text("[theme]\nlayout = box\nresolution = 160x90\nwallpaper = background.png\n")
            fake_root = d / "fake_root"
            (fake_root / "etc").mkdir(parents=True)
            (fake_root / "etc" / "os-release").write_text('ID=ubuntu\nPRETTY_NAME="Ubuntu 24.04 LTS"\n')
            srv, state = studio.start_server(conf_p, port=0, root=str(fake_root))
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            try:
                html = urllib.request.urlopen(base + "/").read().decode("utf-8")
                self.assertIn("Bootloom Studio", html)
                self.assertNotIn("sudo ./bootloom", html)
                self.assertIn('id="copyRestoreCmd" disabled', html)
                self.assertIn('data-theme="light"', html)
                self.assertIn("themeDarkBtn", html)
                self.assertIn("themeLightBtn", html)
                self.assertIn('rel="icon"', html)
                for hex_tok in ("#111111", "#F5F1E8", "#C4FF45", "#202020", "#EAE6DD", "#73736D",
                                "#B4B3AA", "#504F48"):
                    self.assertIn(hex_tok, html)
                for mode in ("light", "dark"):
                    block = html.split(f':root[data-theme="{mode}"] {{', 1)[1].split("}", 1)[0]
                    palette = {name: colors.parse_hex(value) for name, value in
                               re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6});", block)}
                    for bg in ("bg", "bg-well", "bg-deep", "surface"):
                        for ink in ("ink", "muted", "accent-link", "warn", "err", "control-edge"):
                            threshold = 3.0 if ink == "control-edge" else 4.5
                            self.assertGreaterEqual(colors.contrast(palette[ink], palette[bg]), threshold,
                                                    (mode, ink, bg))
                    self.assertGreaterEqual(colors.contrast(palette["accent-ink"], palette["accent"]), 4.5)
                for pid in ("page-setup", "page-studio", "page-themes", "page-review", "page-health"):
                    self.assertIn(pid, html)
                for cls_or_id in ("themes-workspace", "themes-import-rail", "export-compact-bar",
                                  "themeSpotlight", "themesSearch", "data-theme-filter"):
                    self.assertIn(cls_or_id, html)
                self.assertNotIn("page-gallery", html)
                self.assertNotIn("page-packs", html)
                self.assertNotIn("GALLERY_ITEMS", html)
                self.assertIn('id="cat-icons"', html)
                self.assertIn("OS icons identify boot entries.", html)
                self.assertIn("Trademark concern or removal request", html)
                self.assertIn("Before sharing or selling a theme, check asset licenses and trademark terms", html)
                self.assertEqual(html.count('id="iconStyleRow"'), 1)
                self.assertIn('id="previewOS"', html)
                self.assertIn('/api/iconpacks/preview?', html)
                for removed in ("iconPackGrid", "activePackExplorer", "iconItemFilter",
                                "/api/iconpacks/items?", "/api/iconpacks/icon?"):
                    self.assertNotIn(removed, html)
                self.assertIn('data-cat="icons"', html)
                self.assertIn('<span class="cat-label">Fonts</span>', html)
                self.assertIn('<h2 class="cat-h">Fonts</h2>', html)
                self.assertIn('id="detectedBlPill"', html)
                self.assertIn('id="setupDetectedStatus"', html)
                self.assertNotIn('id="setup_bootloader"', html)
                self.assertIn('aria-label="Bootloom home"', html)
                self.assertIn('<svg class="brand-mark"', html)
                self.assertIn('<svg class="brand-wordmark"', html)
                self.assertNotIn("data:image/svg+xml", html)
                self.assertIn('id="keepWallpaperOnPack" checked', html)
                for icon in ("favicon.ico", "favicon.svg"):
                    with urllib.request.urlopen(base + "/" + icon) as response:
                        self.assertEqual(response.status, 204)
                        self.assertEqual(response.read(), b"")
                self.assertIn("stageError", html)
                self.assertIn("btnRetryPreview", html)
                self.assertNotIn("onepiece", html.lower())
                self.assertNotIn("new Function", html)
                self.assertNotIn("https://cdn", html)

                meta = json.loads(urllib.request.urlopen(base + "/api/meta").read().decode("utf-8"))
                self.assertIn("frosted-nord", meta["presets"])
                self.assertIn("pack_specs", meta)
                self.assertIn("last-express", meta["framed_packs"])
                self.assertIn("ticket", meta["selections"])
                self.assertIn("station", meta["frames"])
                for kind, key in (("selection", "ticket"), ("frame", "last-express")):
                    with urllib.request.urlopen(base + f"/api/design-sample?kind={kind}&key={key}") as response:
                        self.assertEqual(response.read(8), pngio.PNG_SIG)

                self.assertGreaterEqual(len(meta.get("sample_entries", [])), 4)
                self.assertEqual(meta["sample_entries"][0]["title"], "Ubuntu")
                self.assertEqual([t for t in meta["themes"] if not t.get("builtin")], [])

                import base64
                import io
                import zipfile

                broken = io.BytesIO()
                with zipfile.ZipFile(broken, "w") as archive:
                    archive.writestr("theme.conf", "[theme]\n")
                    archive.writestr("manifest.json", "[]")
                req_bad = urllib.request.Request(
                    base + "/api/bundles/inspect",
                    data=json.dumps({"zip_b64": base64.b64encode(broken.getvalue()).decode("ascii"),
                                     "save_to_library": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req_bad)
                self.addCleanup(ctx.exception.close)
                self.assertEqual(ctx.exception.code, 400)
                self.assertFalse((d / "themes").exists())

                doc = json.loads(urllib.request.urlopen(base + "/api/doctor").read().decode("utf-8"))
                self.assertIn("checks", doc)
                self.assertIn("Ubuntu 24.04 LTS", doc["report_text"])

                # POST without CSRF token must fail with 403
                req = urllib.request.Request(base + "/api/save", data=b"{}", method="POST")
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req)
                self.addCleanup(ctx.exception.close)
                self.assertEqual(ctx.exception.code, 403)

                # Valid preview + dry-run + export/bundle-inspect calls
                cfg_obj = json.loads(urllib.request.urlopen(base + "/api/config").read().decode("utf-8"))["config"]
                cfg_obj["colors"] = "auto"
                req_preset = urllib.request.Request(
                    base + "/api/preset",
                    data=json.dumps({"config": cfg_obj, "preset": "frosted-nord", "keep_colors": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                    method="POST",
                )
                preset_res = json.loads(urllib.request.urlopen(req_preset).read().decode("utf-8"))["config"]
                self.assertEqual(preset_res["colors"], "auto")
                self.assertEqual(preset_res["layout"], "box")
                for keep in (True, False):
                    req_frame = urllib.request.Request(
                        base + "/api/preset",
                        data=json.dumps({"config": cfg_obj, "preset": "last-express",
                                         "keep_wallpaper": keep, "keep_colors": keep}).encode(),
                        headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token})
                    with urllib.request.urlopen(req_frame) as response:
                        applied = json.load(response)["config"]
                    self.assertEqual(applied["wallpaper"], "background.png" if keep else "builtin:solid")
                    self.assertEqual(applied["colors"], "auto" if keep else "linen-light")
                    self.assertEqual(applied["resolution"], cfg_obj["resolution"])
                    self.assertEqual(applied["selection"], "ticket")

                req2 = urllib.request.Request(
                    base + "/api/preview",
                    data=json.dumps({"config": cfg_obj, "selected": 0, "fast": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                    method="POST",
                )
                prev = json.loads(urllib.request.urlopen(req2).read().decode("utf-8"))
                raw_png = base64.b64decode(prev["image_b64"])
                self.assertEqual(raw_png[:8], pngio.PNG_SIG)
                self.assertIn("menu_box", prev)
                self.assertGreater(prev["menu_box"]["rows"], 0)

                os_req = urllib.request.Request(
                    base + "/api/preview",
                    data=json.dumps({"config": cfg_obj, "sample_os": "fedora", "fast": False}).encode(),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                )
                with urllib.request.urlopen(os_req) as response:
                    sample = json.load(response)
                self.assertNotEqual(sample["image_b64"], prev["image_b64"])
                self.assertEqual(sample["conf_text"], prev["conf_text"])
                before_review = conf_p.read_bytes()
                cfg_obj["timeout"] = 23
                req_dry = urllib.request.Request(
                    base + "/api/dry-run",
                    data=json.dumps({"config": cfg_obj}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                    method="POST",
                )
                dry = json.loads(urllib.request.urlopen(req_dry).read().decode("utf-8"))
                self.assertTrue(dry["fixture_root"])
                for key in ("command", "dry_command", "restore_command"):
                    self.assertEqual(dry[key], "")
                self.assertIn("bootloom", dry["grub_block"])
                self.assertTrue(dry["plan"])
                self.assertFalse(dry["saved"])
                self.assertEqual(before_review, conf_p.read_bytes())
                self.assertNotIn("--yes", dry["command"])
                self.assertNotIn("/api/save", html.split("async function refreshReviewPage()")[1].split("async function loadDoctor()")[0])

                req_exp = urllib.request.Request(
                    base + "/api/export",
                    data=json.dumps({"config": cfg_obj, "metadata": {"name": "Market Pack", "author": "Demo"}}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                    method="POST",
                )
                exp = json.loads(urllib.request.urlopen(req_exp).read().decode("utf-8"))
                self.assertTrue(exp["filename"].endswith(".bootloom"))
                req_ins = urllib.request.Request(
                    base + "/api/bundles/inspect",
                    data=json.dumps({"zip_b64": exp["zip_b64"], "apply": True, "save_to_library": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                    method="POST",
                )
                ins = json.loads(urllib.request.urlopen(req_ins).read().decode("utf-8"))
                self.assertEqual(ins["config"]["layout"], "box")
                self.assertTrue((d / ins["config"]["wallpaper"]).is_file())
                self.assertIn(ins["config"]["wallpaper"], ins["local_wallpapers"])
                user_themes = [t for t in ins["themes"] if not t.get("builtin")]
                self.assertEqual(len(user_themes), 1)
                slug = user_themes[0]["slug"]
                self.assertTrue(user_themes[0]["has_preview"])
                self.assertIn("accent", user_themes[0]["swatches"])
                cov_png = urllib.request.urlopen(f"{base}/api/themes/preview?slug={slug}").read()
                self.assertEqual(cov_png[:8], pngio.PNG_SIG)
                req_del = urllib.request.Request(
                    base + "/api/themes/delete",
                    data=json.dumps({"slug": slug}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                    method="POST",
                )
                del_res = json.loads(urllib.request.urlopen(req_del).read().decode("utf-8"))
                self.assertEqual([t for t in del_res["themes"] if not t.get("builtin")], [])
            finally:
                srv.shutdown()
                srv.server_close()
                state.close()

    def test_repo_builtin_themes_folder_and_archive_support(self):
        import threading
        import urllib.error
        import urllib.request
        from unittest.mock import patch
        self.assertEqual(bundles.writable_themes_dir(bundles.REPO_ROOT), bundles.user_themes_dir())
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertEqual(bundles.writable_themes_dir(d), d / "themes")
            repo_t = d / "repo_themes"
            repo_t.mkdir()
            ws = d / "ws"
            ws.mkdir()
            make_png(ws / "background.png", 160, 90, lambda x, y: (30, 45, 70))
            conf_p = ws / "theme.conf"
            conf_p.write_text("[theme]\nlayout = box\nresolution = 160x90\nwallpaper = background.png\n")

            # 1) Unpacked built-in folder theme in repo themes/
            fold = repo_t / "obsidian-nord"
            fold.mkdir()
            make_png(fold / "wall.png", 160, 90, lambda x, y: (46, 52, 64))
            make_png(fold / "preview.png", 80, 45, lambda x, y: (136, 192, 208))
            (fold / "theme.conf").write_text("[theme]\nlayout = split\ncolors = nord\nwallpaper = wall.png\n")
            (fold / "manifest.json").write_text(json.dumps({
                "name": "Obsidian Nord", "author": "Bootloom", "version": "1.0.0", "license": "MIT",
                "tags": ["nord", "dark"],
            }))

            # 2) Packed .bootloom built-in archive directly inside repo themes/
            src_arc = d / "arc_src"
            src_arc.mkdir()
            make_png(src_arc / "w.png", 160, 90, lambda x, y: (30, 30, 46))
            make_png(src_arc / "cov.png", 80, 45, lambda x, y: (203, 166, 247))
            cfg_arc = config.parse("[theme]\nlayout = dock\ncolors = catppuccin\nwallpaper = w.png\n", base_dir=src_arc)
            bundles.export_bundle(
                cfg_arc, repo_t / "catppuccin-dock.bootloom",
                metadata={"name": "Catppuccin Dock", "author": "Bootloom", "version": "1.0.0", "license": "MIT"},
                preview_png=src_arc / "cov.png",
            )

            fake_root = d / "fake_root"
            (fake_root / "etc").mkdir(parents=True)
            (fake_root / "etc" / "os-release").write_text('ID=ubuntu\nPRETTY_NAME="Ubuntu 24.04 LTS"\n')

            with patch.object(bundles, "repo_themes_dir", return_value=repo_t):
                found = bundles.list_local_themes(ws)
                by_slug = {t["slug"]: t for t in found}
                self.assertIn("obsidian-nord", by_slug)
                self.assertIn("catppuccin-dock", by_slug)
                self.assertTrue(by_slug["obsidian-nord"]["builtin"])
                self.assertTrue(by_slug["catppuccin-dock"]["builtin"])
                self.assertEqual(by_slug["obsidian-nord"]["swatches"]["accent"].upper(), "#88C0D0")

                srv, state = studio.start_server(conf_p, port=0, root=str(fake_root))
                t = threading.Thread(target=srv.serve_forever, daemon=True)
                t.start()
                base = f"http://127.0.0.1:{srv.server_address[1]}"
                try:
                    th_res = json.loads(urllib.request.urlopen(base + "/api/themes").read().decode("utf-8"))
                    slugs = {x["slug"]: x for x in th_res["themes"]}
                    self.assertTrue(slugs["obsidian-nord"]["has_preview"])
                    self.assertTrue(slugs["catppuccin-dock"]["has_preview"])

                    # Preview serves directly from unpacked folder and packed .bootloom archive
                    for sl in ("obsidian-nord", "catppuccin-dock"):
                        png_b = urllib.request.urlopen(f"{base}/api/themes/preview?slug={sl}").read()
                        self.assertEqual(png_b[:8], pngio.PNG_SIG)

                    # Apply unpacked built-in folder theme using relative wall.png
                    req_app1 = urllib.request.Request(
                        base + "/api/themes/apply",
                        data=json.dumps({"slug": "obsidian-nord"}).encode("utf-8"),
                        headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                        method="POST",
                    )
                    app1 = json.loads(urllib.request.urlopen(req_app1).read().decode("utf-8"))
                    self.assertEqual(app1["config"]["layout"], "split")
                    self.assertEqual(app1["config"]["colors"], "nord")
                    self.assertTrue((ws / app1["config"]["wallpaper"]).is_file())

                    # Apply packed .bootloom built-in archive theme
                    req_app2 = urllib.request.Request(
                        base + "/api/themes/apply",
                        data=json.dumps({"slug": "catppuccin-dock", "config": dict(
                            app1["config"], timeout=21, default_entry="Test", bootloader="refind",
                            names={"Windows": "Work"}, hide_entries={"Memory": True})}).encode("utf-8"),
                        headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                        method="POST",
                    )
                    app2 = json.loads(urllib.request.urlopen(req_app2).read().decode("utf-8"))
                    self.assertEqual(app2["config"]["layout"], "dock")
                    for key, value in dict(timeout=21, default_entry="Test", bootloader="refind",
                                           resolution="160x90", names={"Windows": "Work"},
                                           hide_entries={"Memory": True}).items():
                        self.assertEqual(app2["config"][key], value)
                    self.assertEqual(app2["config"]["colors"], "catppuccin")

                    # Built-in repo themes cannot be removed via delete API
                    req_del = urllib.request.Request(
                        base + "/api/themes/delete",
                        data=json.dumps({"slug": "obsidian-nord"}).encode("utf-8"),
                        headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                        method="POST",
                    )
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(req_del)
                    self.addCleanup(ctx.exception.close)
                    self.assertEqual(ctx.exception.code, 400)
                finally:
                    srv.shutdown()
                    srv.server_close()
                    state.close()


def _make_efi_load_option(desc, efi_path):
    """Build synthetic sysfs EFI_LOAD_OPTION (4B efivars attr + LoadOption + FilePath DP + End DP)."""
    import struct
    desc_b = (desc + "\x00").encode("utf-16-le")
    fp_b = (efi_path + "\x00").encode("utf-16-le")
    fp_node = struct.pack("<BBH", 4, 4, 4 + len(fp_b)) + fp_b
    end_node = struct.pack("<BBH", 0x7F, 0xFF, 4)
    dp = fp_node + end_node
    load_opt = struct.pack("<IH", 1, len(dp)) + desc_b + dp
    return struct.pack("<I", 7) + load_opt


class MultiBootloaderTests(unittest.TestCase):
    def test_boot_and_grub_section_and_strict_cp437_validation(self):
        c_old = config.parse("[grub]\ntimeout = 7\nremember_last = false\n")
        self.assertEqual(c_old.timeout, 7)
        dumped = config.dump(c_old)
        self.assertIn("[boot]", dumped)
        self.assertEqual(config.parse(dumped).timeout, 7)

        self.assertEqual([s["hex"] for s in cp437.USER_CP437_SYMBOLS],
                         ["0xAF", "0xF0", "0x24", "0x2A", "0x3E", "0x0E", "0x1A", "0x04"])
        for ok_sym in ("0xAF", "»", "0xF0", "0x24", "$", "0x2A", "0x3E", "0x0E", "♫", "0x1A", "→", "0x04", "♦"):
            c = config.parse(f"[boot]\nbootloader = limine\nlimine_icons = cp437\nlimine_scope = same\nlimine_symbol = {ok_sym}\n")
            self.assertTrue(c.limine_symbol.startswith("0x"))

        for bad_sym in ("0x2F", "/", "■", "0xFF", "invalid"):
            with self.assertRaises(config.ConfigError, msg=bad_sym):
                config.parse(f"[boot]\nlimine_icons = cp437\nlimine_scope = same\nlimine_symbol = {bad_sym}\n")

    def test_detection_efi_runtime_priority_and_unsupported_refusal(self):
        import struct
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "root"
            # Fake both GRUB2 on disk AND rEFInd in ESP + BootCurrent -> rEFInd
            (root / "boot/grub").mkdir(parents=True)
            (root / "boot/grub/grub.cfg").write_text("menuentry 'Ubuntu' { true }\n")
            (root / "etc/default").mkdir(parents=True)
            (root / "etc/default/grub").write_text("GRUB_DEFAULT=0\n")
            (root / "boot/efi/EFI/refind").mkdir(parents=True)
            (root / "boot/efi/EFI/refind/refind.conf").write_text("timeout 10\n")
            (root / "boot/efi/EFI/refind/refind_x64.efi").write_bytes(b"MZ")
            evars = root / "sys/firmware/efi/efivars"
            evars.mkdir(parents=True)
            (evars / "BootCurrent-8be4df61-93ca-11d2-aa0d-00e098032b8c").write_bytes(struct.pack("<IH", 7, 3))
            (evars / "Boot0003-8be4df61-93ca-11d2-aa0d-00e098032b8c").write_bytes(
                _make_efi_load_option("rEFInd Boot Manager", "\\EFI\\refind\\refind_x64.efi")
            )
            (root / "proc").mkdir()
            (root / "proc/mounts").write_text("/dev/nvme0n1p1 /boot/efi vfat rw 0 0\n")

            rep = bootloaders.detect(root=str(root))
            self.assertEqual(rep.firmware, "uefi")
            self.assertTrue(rep.supported)
            self.assertEqual(rep.active.id, "refind")
            self.assertEqual(rep.active.confidence, "runtime-verified")
            self.assertIsNotNone(rep.candidate("grub"))

            # Now test active systemd-boot alongside leftover grub -> unsupported refusal
            root2 = Path(d) / "sd_root"
            (root2 / "boot/grub").mkdir(parents=True)
            (root2 / "boot/grub/grub.cfg").write_text("menuentry 'Ubuntu' { true }\n")
            (root2 / "boot/efi/loader").mkdir(parents=True)
            (root2 / "boot/efi/loader/loader.conf").write_text("default arch.conf\n")
            (root2 / "boot/efi/EFI/systemd").mkdir(parents=True)
            (root2 / "boot/efi/EFI/systemd/systemd-bootx64.efi").write_bytes(b"MZ")
            ev2 = root2 / "sys/firmware/efi/efivars"
            ev2.mkdir(parents=True)
            (ev2 / "LoaderInfo-4a67b082-0a4c-41cf-b6c7-440b29bb8c4f").write_bytes(
                struct.pack("<I", 7) + "systemd-boot 255\x00".encode("utf-16-le")
            )
            (root2 / "proc").mkdir()
            (root2 / "proc/mounts").write_text("/dev/nvme0n1p1 /boot/efi vfat rw 0 0\n")

            rep2 = bootloaders.detect(root=str(root2))
            self.assertFalse(rep2.supported)
            self.assertEqual(rep2.active.id, "systemd-boot")
            self.assertIn("not supported", rep2.message)

            make_png(Path(d) / "w.png", 160, 90, lambda x, y: (20, 40, 80))
            cfg = config.parse(f"[theme]\nwallpaper={Path(d) / 'w.png'}\nresolution=160x90\n")
            with self.assertRaises(build.BuildError) as ctx:
                build.build(cfg, Path(d) / "out", root=str(root2))
            self.assertIn("not supported", str(ctx.exception))
            with self.assertRaises(installer.InstallError) as ctx2:
                installer.install(cfg, dict(root=str(root2), dry_run=True), ask=False)
            self.assertIn("not supported", str(ctx2.exception))

        # Test remaining unsupported detectors: syslinux, clover, opencore, zfsbootmenu, nixos
        with tempfile.TemporaryDirectory() as d:
            for marker_rel, exp_id in (
                ("boot/syslinux/syslinux.cfg", "syslinux"),
                ("boot/grub/menu.lst", "grub-legacy"),
                ("boot/efi/EFI/CLOVER/CLOVERX64.efi", "clover"),
                ("boot/efi/EFI/OC/OpenCore.efi", "opencore"),
                ("boot/efi/EFI/zbm/zfsbootmenu.efi", "zfsbootmenu"),
                ("etc/NIXOS", "nixos"),
            ):
                rt = Path(d) / exp_id
                p = rt / marker_rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("default 0\n")
                r = bootloaders.detect(root=str(rt))
                self.assertEqual(r.active.id, exp_id)
                self.assertFalse(r.supported)
                self.assertIn("not supported", r.message)

    def test_cp437_bitmap_non_colliding_glyphs_and_limine_markers(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            std_bin = fonts.write_cp437_bitmap(d / "std.bin", use_custom_os_glyphs=False).read_bytes()
            cus_bin = fonts.write_cp437_bitmap(d / "cus.bin", use_custom_os_glyphs=True).read_bytes()
            self.assertEqual(len(std_bin), 4096)
            self.assertEqual(len(cus_bin), 4096)
            q_bm = cp437.glyph_bitmap_for_char("?")
            for item in cp437.USER_CP437_SYMBOLS:
                c = item["code"]
                off = c * 16
                self.assertEqual(std_bin[off:off + 16], cus_bin[off:off + 16])
                self.assertTrue(any(cus_bin[off:off + 16]))
                self.assertNotEqual(cp437.glyph_bitmap_for_char(item["char"]), q_bm, item["hex"])
            for slot in cp437.PIXEL_GLYPH_SLOTS:
                c = slot["code"]
                self.assertNotIn(c, cp437.USER_CP437_BY_CODE)
                self.assertTrue(any(cus_bin[c * 16:c * 16 + 16]))
                self.assertNotEqual(cp437.glyph_bitmap_for_char(slot["char"], use_custom_os_glyphs=True), q_bm, slot["key"])

            sample_conf = (
                "# user comment\n"
                "timeout: 5\n\n"
                "/Arch Linux\n"
                "    protocol: linux\n"
                "/Ubuntu\n"
                "    protocol: linux\n"
                "/+Fedora Workstation\n"
                "    //Fedora, Rescue\n"
                "        protocol: linux\n"
                "/CachyOS (6.12)\n"
                "    protocol: linux\n"
                "/Windows Boot Manager (on /dev/nvme0n1p1)\n"
                "    protocol: efi\n"
                "/Restart\n"
                "    protocol: reboot\n"
            )
            cfg_ascii = config.parse(
                "[boot]\nbootloader = limine\nlimine_icons = ascii-badge\nlimine_scope = per-os\n"
            )
            formatted = limine_backend.format_limine_entries(sample_conf, cfg_ascii)
            self.assertIn("/\\/\\\\ Arch Linux", formatted)
            self.assertIn("/(o) Ubuntu", formatted)
            self.assertIn("/+ (f) Fedora Workstation".replace("+ (", "+("), formatted)
            self.assertIn("//(f) Fedora, Rescue", formatted)
            self.assertIn("/>_ CachyOS (6.12)", formatted)
            self.assertIn("/[\\#] Windows Boot Manager (on \\/dev\\/nvme0n1p1)", formatted)
            self.assertIn("/[~] Restart", formatted)
            self.assertEqual(limine_backend.strip_orig_tags(formatted), sample_conf)

            # CP437 Same-for-all: requires explicit choice when unset
            cfg_empty_cp = config.parse("[boot]\nbootloader = limine\nlimine_icons = cp437\nlimine_scope = same\n")
            with self.assertRaises(ValueError):
                limine_backend.validate_limine_markers(cfg_empty_cp)

            cfg_sub = config.parse("[boot]\nbootloader = limine\nlimine_icons = cp437\nlimine_scope = same\nlimine_symbol = 0x1A\n")
            fmt_sub = limine_backend.format_limine_entries(sample_conf, cfg_sub)
            self.assertIn("/→ Ubuntu", fmt_sub)
            self.assertNotIn("\x1a", fmt_sub)

    def test_offline_refind_and_limine_full_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            wp = d / "wall.png"
            make_png(wp, 320, 180, lambda x, y: (20 + (x % 40), 30, 70))

            # 1. rEFInd offline build + preview + install + uninstall
            ref_root = d / "ref_root"
            ref_cfg = ref_root / "boot/efi/EFI/refind/refind.conf"
            ref_cfg.parent.mkdir(parents=True)
            ref_cfg.write_text("# user refind config\ntimeout 20\nmenuentry \"Arch Linux\" { loader /vmlinuz }\n")
            (ref_root / "boot/efi/EFI/refind/refind_x64.efi").write_bytes(b"MZ")
            (ref_root / "proc").mkdir()
            (ref_root / "proc/mounts").write_text("/dev/nvme0n1p1 /boot/efi vfat rw 0 0\n")

            rcfg = config.parse(
                f"[theme]\nwallpaper={wp}\nresolution=320x180\nselection=pill\n[boot]\nbootloader=auto\n",
                base_dir=d,
            )
            built_r = build.build(rcfg, d / "built_r", want_rows=True, root=str(ref_root), log=lambda *a: None)
            self.assertEqual(built_r.bootloader, "refind")
            self.assertTrue((d / "built_r/font.png").is_file())
            self.assertEqual(pngio.png_size(d / "built_r/font.png")[0] % 96, 0)
            self.assertTrue((d / "built_r/selection_big.png").is_file())
            self.assertTrue((d / "built_r/icons/os_ubuntu.png").is_file())
            prev_r = preview.render(built_r, rcfg, d / "prev_r.png")
            self.assertEqual(pngio.png_size(prev_r), (320, 180))

            installer.install(rcfg, dict(root=str(ref_root)), log=lambda *a: None, ask=False)
            self.assertTrue((ref_root / "boot/efi/EFI/refind/themes/bootloom/theme.conf").is_file())
            theme = (ref_root / "boot/efi/EFI/refind/themes/bootloom/theme.conf").read_text()
            self.assertNotIn("default_selection ", theme)
            self.assertNotIn("timeout ", theme)
            self.assertIn("timeout 20", ref_cfg.read_text())
            self.assertIn("include themes/bootloom/theme.conf", ref_cfg.read_text())
            self.assertTrue((ref_root / "boot/efi/EFI/refind/refind.conf.bak-bootloom").is_file())
            installer.uninstall(dict(root=str(ref_root)), log=lambda *a: None)
            self.assertNotIn("bootloom", ref_cfg.read_text())
            self.assertFalse((ref_root / "boot/efi/EFI/refind/themes/bootloom").exists())

            # 2. Limine offline build + preview + install + apply + uninstall
            lim_root = d / "lim_root"
            lim_cfg = lim_root / "boot/limine/limine.conf"
            lim_cfg.parent.mkdir(parents=True)
            lim_orig = ("timeout: 27\ndefault_entry: 2\neditor_enabled: yes\n\n"
                        "/Ubuntu\n    protocol: linux\n/CachyOS\n    protocol: linux\n")
            lim_cfg.write_text(lim_orig)
            lim_cfg.chmod(0o640)
            (lim_root / "boot/limine/limine-bios.sys").write_bytes(b"LIM")

            lcfg = config.parse(
                f"[theme]\nwallpaper={wp}\nresolution=320x180\n"
                f"[boot]\nbootloader=auto\nlimine_icons=pixel-glyph\nlimine_scope=per-os\n",
                base_dir=d,
            )
            built_l = build.build(lcfg, d / "built_l", want_rows=True, root=str(lim_root), log=lambda *a: None)
            self.assertEqual(built_l.bootloader, "limine")
            self.assertEqual((d / "built_l/font.bin").stat().st_size, 4096)
            prev_l = preview.render(built_l, lcfg, d / "prev_l.png")
            self.assertEqual(pngio.png_size(prev_l), (320, 180))

            installer.install(lcfg, dict(root=str(lim_root)), log=lambda *a: None, ask=False)
            installed_txt = lim_cfg.read_text()
            self.assertEqual(lim_cfg.stat().st_mode & 0o777, 0o640)
            for key in ("timeout:", "default_entry:", "editor_enabled:"):
                self.assertEqual(installed_txt.count(key), 1)
            self.assertLess(installed_txt.index("wallpaper:"), installed_txt.index("# bootloom-orig:"))
            self.assertIn("/♥ Ubuntu", installed_txt)
            self.assertIn("/☺ CachyOS", installed_txt)
            # Idempotent re-apply must not double-prefix
            installer.apply(dict(root=str(lim_root)), cfg=lcfg, log=lambda *a: None)
            self.assertNotIn("/♥ ♥", lim_cfg.read_text())
            installer.uninstall(dict(root=str(lim_root)), log=lambda *a: None)
            self.assertEqual(lim_cfg.read_text().strip(), lim_orig.strip())
            self.assertFalse((lim_root / "boot/limine/themes/bootloom").exists())

    def test_studio_multi_bootloader_and_unsupported_checks(self):
        import base64
        import threading
        import urllib.error
        import urllib.request

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            make_png(d / "background.png", 160, 90, lambda x, y: (30, 50, 90))
            conf_p = d / "theme.conf"
            conf_p.write_text("[theme]\nresolution=160x90\nwallpaper=background.png\n[boot]\nbootloader=auto\nlimine_icons=cp437\nlimine_scope=same\n")

            # Case 1: Active Limine fake root (no grub-mkfont needed!)
            lim_root = d / "lim_root"
            (lim_root / "etc").mkdir(parents=True)
            (lim_root / "etc/os-release").write_text('ID=arch\nPRETTY_NAME="Arch Linux"\n')
            (lim_root / "boot/limine").mkdir(parents=True)
            (lim_root / "boot/limine/limine.conf").write_text("/Arch Linux\n    protocol: linux\n")

            srv, state = studio.start_server(conf_p, port=0, root=str(lim_root))
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            try:
                meta = json.loads(urllib.request.urlopen(base + "/api/meta").read().decode("utf-8"))
                self.assertEqual(meta["detection"]["active"]["id"], "limine")
                self.assertEqual(len(meta["limine_cp437_symbols"]), 8)
                self.assertNotIn("0x2F", [x["hex"] for x in meta["limine_cp437_symbols"]])

                cfg_obj = json.loads(urllib.request.urlopen(base + "/api/config").read().decode("utf-8"))["config"]
                # Unset CP437 symbol still renders live preview gracefully with warning
                req_prev = urllib.request.Request(
                    base + "/api/preview",
                    data=json.dumps({"config": cfg_obj, "selected": 0, "fast": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                    method="POST",
                )
                prev = json.loads(urllib.request.urlopen(req_prev).read().decode("utf-8"))
                self.assertEqual(prev["bootloader"], "limine")
                self.assertEqual(base64.b64decode(prev["image_b64"])[:8], pngio.PNG_SIG)
                self.assertTrue(any("CP437" in w for w in prev["warnings"]))

                # Selecting 0xAF builds & runs dry-run cleanly
                cfg_obj["limine_symbol"] = "0xAF"
                req_dry = urllib.request.Request(
                    base + "/api/dry-run",
                    data=json.dumps({"config": cfg_obj}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token},
                    method="POST",
                )
                dry = json.loads(urllib.request.urlopen(req_dry).read().decode("utf-8"))
                self.assertEqual(dry["bootloader"], "limine")
                self.assertIn("font.bin", dry["config_block"])
                # A different target is useful for design, but never for an installation plan.
                other = dict(cfg_obj, bootloader="refind")
                before = conf_p.read_bytes()
                req = urllib.request.Request(
                    base + "/api/dry-run", data=json.dumps({"config": other}).encode(),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state.token})
                with self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(req)
                with error.exception as response:
                    self.assertEqual(response.code, 400)
                    denial = json.load(response)
                    self.assertIn("Detected Limine, requested rEFInd", denial["error"])
                    self.assertNotIn("command", denial)
                self.assertEqual(conf_p.read_bytes(), before)
            finally:
                srv.shutdown()
                srv.server_close()
                state.close()

            # Case 2: Unsupported active bootloader (systemd-boot) blocks preview & dry-run cleanly
            sd_root = d / "sd_root"
            (sd_root / "etc").mkdir(parents=True)
            (sd_root / "etc/os-release").write_text('ID=arch\n')
            (sd_root / "boot/efi/loader").mkdir(parents=True)
            (sd_root / "boot/efi/loader/loader.conf").write_text("default arch.conf\n")

            srv2, state2 = studio.start_server(conf_p, port=0, root=str(sd_root))
            t2 = threading.Thread(target=srv2.serve_forever, daemon=True)
            t2.start()
            base2 = f"http://127.0.0.1:{srv2.server_address[1]}"
            try:
                meta2 = json.loads(urllib.request.urlopen(base2 + "/api/meta").read().decode("utf-8"))
                self.assertFalse(meta2["detection"]["supported"])
                self.assertIn("not supported", meta2["detection"]["message"])
                cfg_obj2 = json.loads(urllib.request.urlopen(base2 + "/api/config").read().decode("utf-8"))["config"]
                req_bad = urllib.request.Request(
                    base2 + "/api/preview",
                    data=json.dumps({"config": cfg_obj2, "selected": 0, "fast": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Bootloom-Token": state2.token},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as hctx:
                    urllib.request.urlopen(req_bad)
                self.addCleanup(hctx.exception.close)
                self.assertEqual(hctx.exception.code, 400)
            finally:
                srv2.shutdown()
                srv2.server_close()
                state2.close()


    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_dry_run_wallpaper_does_not_overwrite_conf(self):
        from bootloom import cli
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            conf_p = d / "theme.conf"
            conf_p.write_text("[theme]\nwallpaper = original.png\n")
            wp = d / "tmp_w.png"
            make_png(wp, 160, 90, lambda x, y: (10, 20, 30))
            root = d / "root"
            (root / "etc/default").mkdir(parents=True)
            (root / "etc/os-release").write_text("ID=ubuntu\nID_LIKE=debian\n")
            (root / "etc/default/grub").write_text("GRUB_DEFAULT=0\n")
            rc = cli.main(["install", "--conf", str(conf_p), "--wallpaper", str(wp), "--dry-run", "--root", str(root)])
            self.assertEqual(rc, 0)
            self.assertIn("original.png", conf_p.read_text())

    def test_bundled_iconpacks_manifest_and_cross_bootloader_rendering(self):
        import csv
        import threading
        import urllib.error
        import urllib.request

        mf = ROOT / "iconpacks" / "MANIFEST.tsv"
        self.assertTrue(mf.is_file())
        packs_checked = 0
        with open(mf, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                key = r["key"]
                pdir = ROOT / "iconpacks" / key
                self.assertTrue((pdir / "LICENSE").read_bytes().strip(), key)
                self.assertIn(r["source_repo"], (pdir / "SOURCE.txt").read_text(encoding="utf-8"), key)
                hash_lines = []
                for png_p in sorted(pdir.glob("*.png")):
                    digest = hashlib.sha256(png_p.read_bytes()).hexdigest()
                    hash_lines.append(f"{png_p.name}:{digest}:{png_p.stat().st_size}")
                self.assertEqual(len(hash_lines), int(r["icon_count"]), key)
                self.assertEqual(hashlib.sha256("\n".join(hash_lines).encode("utf-8")).hexdigest(), r["tree_sha256"], key)
                # Core distros resolve natively from every pack; missing slots fall back cleanly at build time
                for cls in ("arch", "ubuntu", "fedora", "windows", "os_arch", "os_win"):
                    self.assertIsNotNone(iconpacks.resolve_pack_icon(pdir, cls), f"{key}:{cls}")
                if int(r["icon_count"]) >= 45:
                    self.assertIsNotNone(iconpacks.resolve_pack_icon(pdir, "func_shutdown"), f"{key}:func_shutdown")
                packs_checked += 1
        self.assertGreaterEqual(packs_checked, 25)

        # Repo base_dir must never overwrite bundled manifest metadata or categories
        repo_packs = iconpacks.available(base_dir=ROOT)
        self.assertEqual(repo_packs["whitesur"]["source"], "bundled")
        self.assertEqual(repo_packs["whitesur"]["category"], "color")
        self.assertEqual(repo_packs["whitesur"]["license"], "GPL-3.0")
        self.assertTrue(repo_packs["refind-minimal"]["light_bg"])

        # Even compact packs (fallout 25 icons) yield full GRUB2 + rEFInd icon sets via fallback
        with tempfile.TemporaryDirectory() as td:
            icons.write_icons(Path(td) / "g", "tinted", (220, 220, 220), (80, 240, 120), (0, 0, 0), icon_pack="fallout")
            for must in ("arch.png", "ubuntu.png", "windows.png", "shutdown.png", "restart.png", "efi.png"):
                self.assertTrue((Path(td) / "g" / must).is_file(), must)

        # Preserve transparency in premultiplied RGBA scaling
        rows = [bytearray([200, 100, 50, 128, 0, 0, 0, 0] * 4) for _ in range(8)]
        scaled = pngio.resize_rgba_contain(8, 8, rows, 4, 4)
        self.assertEqual(len(scaled), 4)
        self.assertLess(scaled[0][3], 255)

        # Cross-bootloader packs: rEFInd-nord in GRUB2 + GRUB whitesur in rEFInd + Studio preview PNG route
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            wp = d / "bg.png"
            make_png(wp, 320, 180, lambda x, y: (20, 35, 65))

            if HAVE_MKFONT:
                gcfg = config.parse(
                    f"[theme]\nwallpaper={wp}\nresolution=320x180\nicon_pack=refind-nord\nicon_style=brand\n",
                    base_dir=d,
                )
                gres = build.build(gcfg, d / "g_out", want_rows=True, bootloader="grub", log=lambda *a: None)
                self.assertTrue((d / "g_out/icons/windows.png").is_file())
                self.assertTrue((d / "g_out/icons/arch.png").is_file())
                preview.render(gres, gcfg, d / "g_prev.png")
                self.assertEqual(pngio.png_size(d / "g_prev.png"), (320, 180))

            rcfg = config.parse(
                f"[theme]\nwallpaper={wp}\nresolution=320x180\nicon_pack=whitesur\n",
                base_dir=d,
            )
            rres = build.build(rcfg, d / "r_out", want_rows=True, bootloader="refind", log=lambda *a: None)
            self.assertTrue((d / "r_out/icons/os_ubuntu.png").is_file())
            self.assertTrue((d / "r_out/icons/os_win.png").is_file())
            self.assertTrue((d / "r_out/icons/func_shutdown.png").is_file())
            preview.render(rres, rcfg, d / "r_prev.png")
            self.assertEqual(pngio.png_size(d / "r_prev.png"), (320, 180))

            with self.assertRaises(iconpacks.IconPackError):
                iconpacks.resolve_repo_spec("not-a-repo")
            with self.assertRaises(config.ConfigError):
                config.parse("[theme]\nicon_pack=does-not-exist-pack\n")

            conf_p = d / "theme.conf"
            conf_p.write_text("[theme]\nresolution=160x90\nwallpaper=bg.png\nicon_pack=cyberpunk\n")
            srv, state = studio.start_server(conf_p, port=0, root=str(d / "fake_root"))
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            try:
                meta = json.loads(urllib.request.urlopen(base + "/api/meta").read().decode("utf-8"))
                keys = {p["key"] for p in meta["icon_packs"]}
                self.assertIn("whitesur", keys)
                self.assertIn("cyberpunk", keys)
                self.assertIn("builtin", keys)
                strip = urllib.request.urlopen(base + "/api/iconpacks/preview?pack=whitesur").read()
                self.assertEqual(strip[:8], pngio.PNG_SIG)
                items_j = json.loads(urllib.request.urlopen(base + "/api/iconpacks/items?pack=whitesur").read().decode("utf-8"))
                self.assertIn("ubuntu", items_j["items"])
                one_ico = urllib.request.urlopen(base + "/api/iconpacks/icon?pack=whitesur&name=ubuntu").read()
                self.assertEqual(one_ico[:8], pngio.PNG_SIG)
                req_no_tok = urllib.request.Request(
                    base + "/api/iconpacks/download",
                    data=json.dumps({"target": "hyperfluent"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as hctx:
                    urllib.request.urlopen(req_no_tok)
                self.addCleanup(hctx.exception.close)
                self.assertEqual(hctx.exception.code, 403)
            finally:
                srv.shutdown()
                srv.server_close()
                state.close()


if __name__ == "__main__":
    unittest.main()
