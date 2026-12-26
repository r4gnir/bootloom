"""Shipped GRUB designs, Studio selections and the one-command installer."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import re
from pathlib import Path
import shlex
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_all import build, bundles, config, draw, installer, layouts, pngio, setUpModule, studio
from bootloom import artwork, cli, github


class GrubCollection(unittest.TestCase):
    def test_complete_catalog(self):
        entries = bundles.list_local_themes(builtin_only=True)
        self.assertEqual(len(entries), 30)
        gallery = (bundles.repo_themes_dir() / "README.md").read_text(encoding="utf-8")
        prefix = github.install_command("aphelion").removesuffix("aphelion")
        self.assertIn("--proto =https", prefix)
        self.assertIn(github.LAUNCHER_SHA256, prefix)
        blocks = re.findall(r"^## [^\n]+\n(.*?)(?=^## |\Z)", gallery, re.S | re.M)
        themes = [block for block in blocks if "/preview.png" in block]
        self.assertEqual(len(themes), 30)
        for block, item in zip(themes, sorted(entries, key=lambda t: t["slug"])):
            slug = item["slug"]
            preview, folded = block.split("<details>")
            self.assertIn(f"{slug}/preview.png", preview)
            self.assertIn("\n" + github.shortcut(slug) + "\n", preview)
            self.assertNotIn("sh -c ", preview)
            self.assertIn("\n" + prefix + slug + "\n", folded.split("</details>")[0])
            self.assertIn("</details>", folded)
        self.assertNotIn("gh api", gallery)
        listing = io.StringIO()
        with redirect_stdout(listing):
            self.assertEqual(cli.main(["theme", "list"]), 0)
        online = io.StringIO()
        with redirect_stdout(online):
            self.assertEqual(cli.main(["theme", "list", "--github"]), 0)
        styles, opacity, highlights, categories = set(), set(), set(), set()
        with tempfile.TemporaryDirectory() as tmp:
            for item in entries:
                slug = item["slug"]
                with self.subTest(theme=slug):
                    self.assertEqual(item["bootloader"], "grub")
                    command = f"./bootloom theme install {slug}"
                    self.assertIn(command, listing.getvalue())
                    self.assertEqual(github.install_command(slug), prefix + slug)
                    self.assertIn(github.install_command(slug), online.getvalue())
                    index = bundles.REPO_ROOT / "installer" / "themes" / (slug + ".json")
                    selection = json.loads(index.read_text(encoding="utf-8"))
                    assets = selection["files"]
                    self.assertTrue(all((bundles.REPO_ROOT / p).exists() for p in assets))
                    self.assertEqual([p for p in assets if p.startswith("artwork/")],
                                     [artwork.image(slug).relative_to(bundles.REPO_ROOT).as_posix()])
                    self.assertIn(f'{slug}/preview.png', gallery)
                    self.assertEqual(pngio.png_size(item["dir"] / "preview.png"), (1280, 720))
                    cfg = bundles.apply_theme_entry(item, tmp)
                    if cfg.icon_style == "none" and cfg.layout != "split":
                        self.assertIsNone(selection["icons"])
                    else:
                        self.assertTrue(selection["icons"])
                    self.assertEqual((cfg.colors, cfg.mode, cfg.accent), ("auto", "auto", ""))
                    self.assertEqual(cfg.wallpaper, f"builtin:{slug}")
                    self.assertEqual(pngio.png_size(build.collect_wallpapers(cfg)[0]), (3840, 2160))
                    self.assertIn(item["mode"], ("light", "dark"))
                    self.assertTrue(cfg.min_opacity <= item["preview_opacity"] <= 100)
                    styles.add((cfg.layout, cfg.panel_style, cfg.frame, cfg.selection))
                    opacity.add(cfg.min_opacity)
                    highlights.add(cfg.selection)
                    categories.add(artwork.catalog()[slug]["category"])
                    for size in ((1280, 720), (1920, 1080), (1920, 1200), (3840, 2160)):
                        g = layouts.compute(cfg, *size)
                        self.assertTrue(0 <= g.x0 <= g.W - g.pw and 0 <= g.y0 <= g.H - g.ph)
                        self.assertGreaterEqual(g.menu.rows, 3)
                        self.assertLessEqual(g.menu.y + g.menu.h, g.bar.y if g.bar else g.ph)
            self.assertFalse(list(Path(tmp).iterdir()), "a built-in theme should not copy assets")
        self.assertEqual(len(styles), len(entries))
        self.assertEqual(len(opacity), len(entries))
        self.assertEqual(len({item["preview_opacity"] for item in entries}), len(entries))
        self.assertEqual(highlights, set(config.SELECTIONS))
        self.assertEqual(categories, {row["category"] for row in artwork.catalog().values() if row["folder"]})

    def test_gallery_preview_does_not_scan_imported_archives(self):
        with patch.object(bundles, "list_local_themes") as scan:
            item = bundles.find_local_theme("faultline")
            self.assertEqual(item["slug"], "faultline")
            self.assertTrue(bundles.read_theme_preview_bytes(item).startswith(b"\x89PNG"))
            self.assertIsNone(bundles.find_local_theme("../faultline"))
            scan.assert_not_called()

    def test_studio_command_uses_local_preferences_without_saving(self):
        with tempfile.TemporaryDirectory() as tmp:
            conf = Path(tmp) / "my settings.conf"
            original = "[theme]\nresolution=2k\n[boot]\ntimeout=17\ndefault_entry=2\n[names]\nUbuntu=Work\n"
            conf.write_text(original)
            state = SimpleNamespace(conf_path=conf, base_dir=Path(tmp), root="/")
            themes = studio._themes_payload(state)
            entry = next(t for t in themes if t["slug"] == "lunar-lounge")
            self.assertEqual(entry["github_command"], github.install_command("lunar-lounge"))
            argv = shlex.split(entry["install_command"])
            self.assertEqual(argv, ["./bootloom", "theme", "install", "lunar-lounge", "--conf", str(conf)])
            with patch.object(installer, "install") as install, redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(argv[1:] + ["--dry-run"]), 0)
                cfg, opts = install.call_args.args
                self.assertTrue(opts["dry_run"])
                self.assertEqual((cfg.bootloader, opts["bootloader"]), ("grub", "grub"))
                self.assertEqual((cfg.layout, cfg.selection, cfg.wallpaper), ("dock", "pill", "builtin:lunar-lounge"))
                self.assertEqual((cfg.timeout, cfg.default_entry, cfg.resolution), (17, "2", "2k"))
                self.assertEqual(cfg.names, {"Ubuntu": "Work"})
            self.assertEqual(conf.read_text(), original)
            state.root = tmp
            self.assertFalse(any(t["install_command"] or t["github_command"] for t in studio._themes_payload(state)))

    def test_unrecognized_and_non_grub_targets_are_blocked(self):
        with patch.object(installer, "install") as install, redirect_stderr(io.StringIO()):
            for target in ("unknown", "../sundial", "/tmp/theme", "https://example.com/themes/sundial",
                           "https://github.com/r4gnir/bootloom/tree/main/themes/../sundial"):
                self.assertEqual(cli.main(["theme", "install", target, "--yes"]), 2)
            install.assert_not_called()
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            root = Path(tmp)
            cfg = root / "boot/limine/limine.conf"
            cfg.parent.mkdir(parents=True)
            cfg.write_text("/Linux\n    protocol: linux\n")
            (cfg.parent / "limine-bios.sys").write_bytes(b"LIM")
            with patch.object(installer, "install_grub") as install:
                self.assertEqual(cli.main(["theme", "install", "sundial", "--root", tmp, "--yes"]), 2)
                install.assert_not_called()
            self.assertFalse((root / "etc/bootloom").exists())

    def test_square_frame_keeps_its_translucent_interior(self):
        fill, border = (18, 21, 9, 173), (199, 240, 76, 255)
        for radius in (0, 1):
            rows = draw.rounded_rect(32, 18, radius, fill, border, 2)
            self.assertEqual(rows[0][40:44], bytes(border))
            self.assertEqual(rows[-1][40:44], bytes(border))
            self.assertEqual(rows[8][40:44], bytes(fill))
