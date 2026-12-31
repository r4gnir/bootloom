"""Offline integration coverage for the visual catalog and the source-only checkout."""
import csv
import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from test_all import ROOT, build, bundles, config, iconpacks, icons, layouts, pngio, presets, preview, setUpModule
from bootloom import artwork


class DesignTests(unittest.TestCase):
    def test_wallpaper_catalog_matches_lossless_masters(self):
        items = artwork.catalog()
        self.assertEqual(len(items), 117)
        self.assertEqual(len({item["original_rgb_sha256"] for item in items.values()}), len(items))
        uhd = {key for key, item in items.items() if item["folder"]}
        self.assertEqual(len(uhd), 90)
        self.assertEqual(len({items[key]["category"] for key in uhd}), 13)
        self.assertTrue(uhd.isdisjoint({"kaleidoscope", "monsoon"}))
        expected = {artwork.ROOT / item["folder"] / (key + ".png") for key, item in items.items()}
        expected.update(artwork.ROOT / "thumbs" / (key + ".png") for key in items.keys() - uhd)
        self.assertEqual(set(artwork.ROOT.rglob("*.png")), expected)
        for key, item in items.items():
            with self.subTest(key=key):
                cfg = config.parse("[theme]\nwallpaper = builtin:" + key)
                self.assertEqual(config.parse(config.dump(cfg)).wallpaper, cfg.wallpaper)
                master, = build.collect_wallpapers(cfg)
                self.assertEqual(master, artwork.ROOT / item["folder"] / (key + ".png"))
                self.assertEqual(hashlib.sha256(master.read_bytes()).hexdigest(), item["png_sha256"])
                if key in uhd:
                    self.assertFalse(item["thumbnail_sha256"])
                    self.assertLessEqual(master.stat().st_size, artwork.MAX_ARTWORK_BYTES)
                    with master.open("rb") as stream:
                        self.assertEqual(pngio.parse_header(stream.read(33)), (3840, 2160, 8, 2))
                    continue
                self.assertEqual(pngio.parse_header(artwork.thumbnail_bytes(key)[:33])[:2], (288, 162))
                w, h, rows = pngio.iter_png_rows(master)
                self.assertEqual((w, h), (1672, 941))
                digest = hashlib.sha256()
                for row in rows:
                    del row[3::4]
                    digest.update(row)
                self.assertEqual(digest.hexdigest(), item["original_rgb_sha256"])

    def test_4k_sample_without_external_tools(self):
        with patch.object(artwork.shutil, "which", return_value=None):
            data = artwork.thumbnail_bytes("halcyon")
        self.assertEqual(pngio.parse_header(data[:33])[:2], (288, 162))

    def test_4k_wallpaper_export_includes_notice_for_large_masters(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = config.Config(base_dir=root, wallpaper="builtin:halcyon")
            master = artwork.image("halcyon")
            self.assertGreater(master.stat().st_size, 8 * 1024 * 1024)
            path = bundles.export_bundle(cfg, root / "halcyon.bootloom", {})
            with zipfile.ZipFile(path) as zf:
                self.assertEqual(zf.read("assets/wallpaper.png"), master.read_bytes())
                self.assertIn(b"Halcyon", zf.read("CREDITS.txt"))
                self.assertIn((artwork.ROOT / "LICENSE").read_bytes(), zf.read("CREDITS.txt"))

    def test_wallpaper_export_reimport_retains_notice_and_just_one_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = config.Config(base_dir=root, wallpaper="builtin:skywell")
            for i in range(2):
                path = bundles.export_bundle(cfg, root / f"{i}.bootloom", {"credits": "Test creator"})
                with zipfile.ZipFile(path) as zf:
                    self.assertEqual([p for p in zf.namelist() if p.endswith(".png")], ["assets/wallpaper.png"])
                    self.assertEqual(zf.read("assets/wallpaper.png"), artwork.image("skywell").read_bytes())
                    credits = zf.read("CREDITS.txt")
                    self.assertIn(b"Test creator", credits)
                    self.assertIn(b"Skywell", credits)
                    self.assertIn((artwork.ROOT / "LICENSE").read_bytes(), credits)
                cfg, _ = bundles.import_bundle(path, root / f"copy{i}")

    def test_wallpaper_allowlist_rejects_paths_links_and_missing_files(self):
        catalog = artwork.catalog()
        with tempfile.TemporaryDirectory() as tmp, patch.object(artwork, "ROOT", Path(tmp)), \
                patch.object(artwork, "catalog", return_value=catalog):
            for key in ("unknown", "../fiber-optic", "skywell.png", "skywell", "/tmp/x"):
                with self.assertRaises(build.BuildError):
                    build.collect_wallpapers(config.Config(wallpaper="builtin:" + key))
            (Path(tmp) / "thumbs").symlink_to(ROOT / "artwork/thumbs", target_is_directory=True)
            with self.assertRaises(build.BuildError):
                artwork.thumbnail_bytes("skywell")
            (Path(tmp) / "y2k").symlink_to(ROOT / "artwork/y2k", target_is_directory=True)
            with self.assertRaises(build.BuildError):
                artwork.image("ice-cube")

    def test_bundled_notices_match_reviewed_sources(self):
        expected = set()
        for group in ("fonts", "iconpacks"):
            with (ROOT / group / "MANIFEST.tsv").open(encoding="utf-8", newline="") as manifest:
                for row in csv.DictReader(manifest, delimiter="\t"):
                    expected.add(f"{group}/{row['key']}/LICENSE")
        self.assertEqual(len(expected), 45)
        expected.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "iconpacks").glob("*/COPYING.txt"))
        with (ROOT / "ASSET_SOURCES.tsv").open(encoding="utf-8", newline="") as manifest:
            for row in csv.DictReader(manifest, delimiter="\t"):
                name = row["notice"]
                self.assertIn(name, expected)
                expected.remove(name)
                path = ROOT / name
                data = path.read_bytes()
                # Compare to the reviewed Git blob without depending on Git or a checkout.
                blob = b"blob %d\0" % len(data) + data
                self.assertEqual(hashlib.sha1(blob, usedforsecurity=False).hexdigest(), row["git_blob"], name)
                self.assertRegex(row["notice_source"], r"^https://github\.com/.+/blob/[0-9a-f]{40}/")
                self.assertTrue(row["asset_source"].startswith(("Ubuntu 24.04 ", "https://github.com/")))
                if name.startswith("iconpacks/"):
                    self.assertIn(row["asset_source"], (path.parent / "SOURCE.txt").read_text(encoding="utf-8"))
        self.assertFalse(expected, expected)

    def test_replacement_icons_and_terms_in_catalog(self):
        packs = iconpacks.bundled_manifest()
        self.assertEqual(len(packs), 27)
        self.assertEqual(sum(info["icon_count"] for info in packs.values()), 2033)
        self.assertNotIn("minegrub-world", iconpacks.REPOS)
        sources = ROOT / "iconpacks" / "sources"
        with (sources / "bootloom/slots.tsv").open(encoding="utf-8", newline="") as f:
            slots = dict(csv.reader(f, delimiter="\t"))
        self.assertEqual(set(slots), {"refind-nord", "refind-dracula", "refind-minimal", "minegrub",
                                      "refind-gruvbox", "refind2k", "liquid-glass", "marathon-bold", "papirus"})
        for key, stems in slots.items():
            pack = packs[key]
            self.assertEqual({p.stem for p in pack["dir"].glob("*.png")}, set(stems.split()), key)
            if key != "papirus":
                self.assertEqual(pack["license"], "MIT AND Unlicense")
                notice = (pack["dir"] / "LICENSE").read_bytes()
                for source in ("bootloom", "font-logos"):
                    self.assertIn((sources / source / "LICENSE").read_bytes().strip(), notice)

    def test_bundled_gpl_and_vector_sources(self):
        packs = iconpacks.bundled_manifest()
        self.assertEqual({key for key, info in packs.items() if info["license"] == "GPL-3.0"},
                         {"tela-color", "whitesur", "elegant-light", "elegant-dark", "argon-mono", "papirus"})
        root = ROOT / "iconpacks" / "sources"
        for name in ("rebuild.py", "glyphs.txt", "slots.tsv", "LICENSE"):
            self.assertTrue((root / "bootloom" / name).is_file(), name)
        expected = {path.relative_to(root).as_posix()
                    for folder in ("tela", "elegant", "argon", "papirus", "font-logos")
                    for path in (root / folder).rglob("*") if path.is_file()}
        self.assertEqual(len(expected), 236)
        changed = set()
        with (root / "FILES.tsv").open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                name = row["path"]
                self.assertIn(name, expected)
                expected.remove(name)
                path = root / name
                self.assertFalse(path.is_symlink(), name)
                data = path.read_bytes()
                blob = b"blob %d\0" % len(data) + data
                self.assertEqual(hashlib.sha1(blob, usedforsecurity=False).hexdigest(), row["git_blob"], name)
                self.assertRegex(row["revision"], r"^[0-9a-f]{40}$")
                if row["git_blob"] != row["upstream_blob"]:
                    changed.add(name)
        self.assertFalse(expected, expected)
        self.assertEqual(changed, {f"font-logos/{name}.svg"
                                   for name in ("alpine", "devuan", "ubuntu", "ubuntu-inverse")})

    def test_optional_downloads_identify_the_running_version(self):
        from bootloom import __version__, wallpapers
        for downloader in (iconpacks, wallpapers):
            self.assertEqual(downloader.USER_AGENT, f"bootloom/{__version__}")

    def test_logo_index_and_derivatives(self):
        self.assertGreaterEqual(len(iconpacks.OS_CLASSES), 145)
        for name in iconpacks.logo_items():
            path = iconpacks.logo_for({}, name)
            self.assertIsNotNone(path, name)
            self.assertTrue(all(pngio.png_size(path)), name)
        # A pack that only has the parent distribution is missing the requested logo.
        fake = {"ubuntu": Path("wrong"), "arch": Path("wrong"), "fedora": Path("wrong")}
        for name in ("popos", "cachyos", "os_endeavouros", "almalinux", "rocky"):
            self.assertIsNone(iconpacks._lookup(fake, name))
            self.assertTrue(iconpacks.logo_for(fake, name).is_file())
        self.assertEqual(iconpacks.logo_for({"os_win": "win"}, "windows11"), "win")
        self.assertEqual(iconpacks.logo_for({"macosx": "mac"}, "os_mac"), "mac")

    def test_style_selection_matches_rendered_menu_and_explorer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            distinct = set()
            for style in iconpacks.LOGO_STYLES:
                names = {"ubuntu", "windows", "submenu", "cachyos"}
                icons.write_icons(root, style, (255,)*3, (225,)*3, (0,)*3, only_names=names, target_size=36)
                for name in names:
                    sample = root / "explorer.png"
                    sample.write_bytes(iconpacks.pack_icon_bytes("builtin", name, icon_style=style, tile=36))
                    self.assertEqual(pngio.read_png(sample), pngio.read_png(root / (name + ".png")), name)
                self.assertNotEqual(pngio.read_png(root / "ubuntu.png"), pngio.read_png(root / "submenu.png"))
                distinct.add(hashlib.sha256((root / "ubuntu.png").read_bytes()).hexdigest())
            self.assertEqual(len(distinct), len(iconpacks.LOGO_STYLES))

    def test_source_checkout_without_art_or_config(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bundles, "REPO_ROOT", Path(tmp)):
            with patch.object(bundles, "repo_themes_dir", side_effect=AssertionError("Unexpected lookup")):
                cfg = bundles.initial_design(tmp)
            self.assertEqual(cfg.wallpaper, "builtin:solid")
            neutral = build.collect_wallpapers(cfg)[0]
            self.assertEqual(pngio.png_size(neutral), (960, 540))
            w, h, rows = pngio.read_png(neutral)
            self.assertEqual(len(rows), h)
            self.assertTrue(all(row == bytes((32, 32, 32, 255)) * w for row in rows))
            for old in ("copper", *presets.FRAMED_PACKS):
                legacy = config.Config(wallpaper="builtin:" + old, base_dir=Path(tmp))
                self.assertEqual(build.collect_wallpapers(legacy), [neutral])
            self.assertFalse(list(Path(tmp).iterdir()))
            archive = bundles.export_bundle(cfg, Path(tmp) / "starter.bootloom")
            with zipfile.ZipFile(archive) as zf:
                self.assertIn("assets/wallpaper.png", zf.namelist())
            imported, _ = bundles.import_bundle(archive, Path(tmp) / "applied")
            self.assertTrue((imported.base_dir / imported.wallpaper).is_file())

    def test_layouts_and_scroll_selection(self):
        self.assertEqual(preview.sample_start(5, 6, 3), 3)
        self.assertEqual(preview.sample_start(0, 6, 3), 0)
        self.assertNotEqual(preview.SAMPLE[0][1], preview.SAMPLE[1][1])
        for key in ("rail", "editorial", "cinematic", "dashboard", "showcase", "blueprint"):
            for style in config.PROGRESS_STYLES:
                for w, h in ((1280,720), (1920,1080), (2560,1440), (3840,2160), (1920,1200)):
                    layout = layouts.compute(config.Config(layout=key, progress_style=style), w, h)
                    self.assertEqual(layout.menu.h, layout.menu.rows * layout.item.pitch)
                    self.assertLessEqual(layout.x0 + layout.pw, w)
                    self.assertLessEqual(layout.y0 + layout.ph, h)
                    self.assertLessEqual(layout.menu.x + layout.menu.w, layout.pw)
                    self.assertLessEqual(layout.menu.y + layout.menu.h, layout.ph)
                    self.assertGreaterEqual(layout.y0, 0)
                    if key == "cinematic" and layout.title:
                        self.assertLess(layout.title.x + layout.title.w, layout.menu.x)
                    if key == "editorial":
                        self.assertEqual(layouts.pos_expr(layout, 0, 0)[0], str(layout.x0))

    def test_all_shipped_themes_and_presets_satisfy_title_allowlist(self):
        for name, spec in presets.STARTER_PACKS.items():
            title = spec.get("title", "")
            self.assertRegex(title, config.SAFE_TITLE_RE, f"preset {name!r}: {title!r}")
        themes = bundles.list_local_themes(builtin_only=True)
        self.assertEqual(len(themes), 30)
        for t in themes:
            cfg = bundles.read_grub_appearance(t["dir"])
            self.assertRegex(cfg.title, config.SAFE_TITLE_RE, f"theme {t['slug']!r}: {cfg.title!r}")
        self.assertRegex(config.Config().title, config.SAFE_TITLE_RE)
        self.assertEqual(config.normalize_legacy_title("Select Operating System"), "Select System")
        self.assertEqual(len(config.normalize_legacy_title("A" * 40)), config.TITLE_MAX_LEN)
