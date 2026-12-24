"""Portable design format and non-destructive import regression tests."""
import io
import json
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from test_all import bootloaders, build, bundles, config, iconpacks, make_png, setUpModule


class AppearanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        make_png(self.base / "wall.png", 12, 8, lambda *_: (52, 28, 14))
        self.cfg = config.Config(base_dir=self.base, wallpaper="wall.png", layout="split",
                                 bootloader="limine", timeout=0, resolution="4k", lock_user="private",
                                 names={"OS": "Secret"}, hide_entries={"Private": True})

    def test_download_and_export_keep_applicable_notices(self):
        tar = io.BytesIO()
        with tarfile.open(fileobj=tar, mode="w:gz") as source:
            for name, data in (("COPYING", b"artist credits"), ("other/LICENSE", b"unrelated"),
                               ("LICENSE.md", b"collection"), ("chosen/LICENCE.txt", b"theme" * 2000),
                               ("chosen/icons/linux.png", (self.base / "wall.png").read_bytes())):
                info = tarfile.TarInfo("repo-main/" + name)
                info.size = len(data)
                source.addfile(info, io.BytesIO(data))
        tar.seek(0)
        with patch("urllib.request.urlopen", return_value=tar):
            pack = iconpacks.download_pack("example/pack/chosen/icons", dest_root=self.base / "iconpacks")
        self.cfg.icon_pack = pack["key"]
        with patch.object(iconpacks, "find_pack_dir", return_value=Path(pack["dir"])):
            path = bundles.export_bundle(self.cfg, self.base / "theme.bootloom")
        with zipfile.ZipFile(path) as archive:
            folder = "assets/iconpacks/" + pack["key"] + "/"
            self.assertEqual(archive.read(folder + "LICENSE"), b"collection\n\n" + b"theme" * 2000)
            self.assertEqual(archive.read(folder + "COPYING.txt"), b"artist credits")

    def test_v3_archive_is_appearance_only(self):
        path = bundles.export_bundle(self.cfg, self.base / "theme.bootloom")
        with zipfile.ZipFile(path) as archive:
            man = json.loads(archive.read("manifest.json"))
            self.assertEqual(man["format_version"], 3)
            self.assertNotIn("bootloader", man)
            self.assertNotIn("theme.conf", archive.namelist())
            self.assertIn("LICENSE.txt", archive.namelist())
            self.assertIn("CREDITS.txt", archive.namelist())
            data = archive.read("appearance.conf").decode()
            for key in ("resolution", "[boot]", "[security]", "Secret", "Private", "timeout"):
                self.assertNotIn(key, data)
        cfg, _ = bundles.import_bundle(path, self.base / "import")
        self.assertEqual(cfg.layout, "split")
        self.assertEqual(cfg.timeout, config.Config().timeout)

    def legacy(self, text, manifest=None):
        path = self.base / "legacy.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("theme.conf", text)
            z.writestr("manifest.json", json.dumps(manifest or {"format_version": 2}))
            z.write(self.base / "wall.png", "wall.png")
        return path

    def test_legacy_import_discards_boot_policy(self):
        design, path = bundles.import_bundle(self.legacy(config.dump(self.cfg)), self.base / "new")
        self.assertNotIn("Secret", path.read_text())
        local = config.Config(resolution="720p", bootloader="grub", timeout=12, lock_user="me")
        merged = config.with_appearance(local, design)
        self.assertEqual(merged.resolution, "720p")
        self.assertEqual(merged.bootloader, "grub")
        self.assertEqual(merged.timeout, 12)
        self.assertEqual(merged.lock_user, "me")
        self.assertEqual(merged.layout, "split")
        self.assertFalse(merged.hide_entries)

    def test_bad_metadata_or_assets_never_publish(self):
        for design, manifest in (("[theme]\nwallpaper=../wall.png", {}),
                                 ("[theme]\nwallpaper=wall.png\nfont=../font.ttf", {}),
                                 ("[theme]\nwallpaper=wall.png", {"format_version": 99}),
                                 ("[theme]\nwallpaper=wall.png", {"license": []})):
            with self.assertRaises(bundles.BundleError):
                bundles.import_bundle(self.legacy(design, manifest), self.base / "bad")
            self.assertFalse((self.base / "bad").exists())

    def test_collision_preserves_existing_content(self):
        self.cfg.icon_map = {"ubuntu": "wall.png"}
        lib = self.base / "library"
        bundles.save_theme_to_library(self.cfg, lib, {"name": "Demo"})
        with self.assertRaises(bundles.BundleError):
            bundles.save_theme_to_library(self.cfg, lib, {"name": "Demo"})
        work = self.base / "work"
        (work / "custom_icons").mkdir(parents=True)
        old = work / "custom_icons/ubuntu.png"
        old.write_bytes(b"old")
        cfg = bundles.apply_theme_entry(bundles.read_theme_manifest(lib / "demo"), work)
        self.assertEqual(old.read_bytes(), b"old")
        self.assertEqual((work / cfg.icon_map["ubuntu"]).read_bytes(), (self.base / "wall.png").read_bytes())

    def test_export_limits_are_import_limits_and_keep_previous_archive(self):
        path = bundles.export_bundle(self.cfg, self.base / "theme.bootloom")
        original = path.read_bytes()
        for obj, key in ((bundles, "MAX_MEMBERS"), (bundles, "MAX_BUNDLE_BYTES"),
                         (bundles, "MAX_NOTICE_BYTES"), (build, "MAX_IMAGE_BYTES")):
            with self.subTest(key=key), patch.object(obj, key, 1):
                with self.assertRaises(bundles.BundleError):
                    bundles.export_bundle(self.cfg, path)
                with self.assertRaises(bundles.BundleError):
                    bundles.import_bundle(path, self.base / "invalid")
                self.assertFalse((self.base / "invalid").exists())
                self.assertEqual(path.read_bytes(), original)

    def test_duplicate_names_and_bad_images_never_publish(self):
        folder = self.base / "walls"
        folder.mkdir()
        for name in ("Wall.png", "wall.png"):
            (folder / name).write_bytes((self.base / "wall.png").read_bytes())
        self.cfg.wallpaper = "walls"
        archive = self.base / "bad.zip"
        with self.assertRaises(bundles.BundleError):
            bundles.export_bundle(self.cfg, archive)
        self.cfg.wallpaper = "wall.png"
        with self.assertRaises(bundles.BundleError):
            bundles.export_bundle(self.cfg, archive, preview_png=b"\x89PNG\r\n\x1a\n")
        (self.base / "bad.png").write_bytes(b"broken")
        self.cfg.icon_map = {"linux": "bad.png"}
        with self.assertRaises(bundles.BundleError):
            bundles.export_bundle(self.cfg, archive)
        self.assertFalse(archive.exists())

    def test_fresh_workspace_keeps_local_policy_for_every_backend(self):
        self.cfg.icon_map = {"linux": "wall.png"}
        archive = bundles.export_bundle(self.cfg, self.base / "portable.zip")
        for loader in bootloaders.SUPPORTED_LOADERS:
            with self.subTest(loader=loader):
                dest = self.base / loader
                current = config.Config(bootloader=loader, base_dir=dest, timeout=19, default_entry="2",
                                        resolution="720p", names={"Linux": "Work"}, lock_user="local")
                design = bundles.apply_theme_entry({"archive_path": archive}, dest)
                merged = config.with_appearance(current, design)
                self.assertEqual((merged.bootloader, merged.timeout, merged.default_entry, merged.lock_user),
                                 (loader, 19, "2", "local"))
                self.assertEqual(merged.resolution, "720p")
                self.assertEqual(merged.names, current.names)
                self.assertEqual(build.collect_wallpapers(merged)[0].read_bytes(), (self.base / "wall.png").read_bytes())
                self.assertTrue((dest / merged.icon_map["linux"]).is_file())

    def test_single_pack_lookup_avoids_gallery_scan(self):
        with patch.object(iconpacks, "available", side_effect=AssertionError("unrelated scan")):
            self.assertTrue(iconpacks.find_pack_dir("tela-color").is_dir())
