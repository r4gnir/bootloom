"""Offline checks for the shared output and wallpaper writers."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_all import bootloaders, build, config, setUpModule, wallpapers


class SafeOutputs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "output"
        self.out.mkdir()

    @staticmethod
    def render(stage):
        (stage / "build.json").write_text("{}")
        (stage / "asset").write_text("generated")
        return SimpleNamespace(pf2={})

    def test_all_builders_refuse_foreign_directories_and_symlinks(self):
        (self.out / "build.json").write_text('{"bootloader": "grub"}')
        original = self.out / "user-file"
        original.write_bytes(b"keep")
        link = self.root / "alias"
        link.symlink_to(self.out)
        for backend in bootloaders.get_backends().values():
            for dest in (self.out, link, link / "nested", original, self.out / ".."):
                with self.subTest(backend=backend.id, dest=dest), self.assertRaises(build.BuildError):
                    backend.build(config.Config(), dest, root=str(self.root))
                self.assertEqual(original.read_bytes(), b"keep")
        self.assertFalse((self.out / "nested").exists())

    def test_rebuild_only_unmodified_output(self):
        for _ in range(2):
            self.assertEqual(build.publish(self.out, self.render).out, self.out)
        (self.out / "asset").write_text("rewritten")
        with self.assertRaises(build.BuildError):
            build.publish(self.out, self.render)
        self.assertEqual((self.out / "asset").read_text(), "rewritten")
        (self.out / "asset").write_text("generated")
        (self.out / "extra").mkdir()
        with self.assertRaises(build.BuildError):
            build.publish(self.out, self.render)
        self.assertTrue((self.out / "extra").is_dir())

    def test_failed_render_publication_and_concurrent_edit_preserve_original(self):
        build.publish(self.out, self.render)

        def fail(stage):
            (stage / "partial").touch()
            raise OSError("disk full")

        def edit(stage):
            (self.out / "new").write_text("keep")
            return self.render(stage)

        rename = Path.rename

        def fail_publish(src, dst):
            if src.parent.name.startswith(".bootloom-build-"):
                raise OSError("publish failed")
            return rename(src, dst)

        with self.assertRaises(OSError):
            build.publish(self.out, fail)
        with patch.object(Path, "rename", fail_publish), self.assertRaises(OSError):
            build.publish(self.out, self.render)
        with self.assertRaises(build.BuildError):
            build.publish(self.out, edit)
        self.assertEqual((self.out / "new").read_text(), "keep")
        self.assertEqual((self.out / "asset").read_text(), "generated")
        self.assertEqual(list(self.root.iterdir()), [self.out])

    def test_upload_and_converter_never_clobber_siblings(self):
        png = b"\x89PNG\r\n\x1a\nfixture"
        (self.out / "wall.jpg").write_bytes(b"original")
        (self.out / "wall.png").symlink_to(self.out / "wall.jpg")
        first = wallpapers.save_image(png, self.out, "../wall.png")
        self.assertEqual(first.name, "wall-1.png")

        def convert(cmd, **kwargs):
            target = Path(cmd[-1])
            self.assertFalse(target.exists())
            target.write_bytes(png)
            return SimpleNamespace(returncode=0)

        with patch.object(wallpapers.shutil, "which", return_value="magick"), \
                patch.object(wallpapers.subprocess, "run", side_effect=convert):
            second = wallpapers.save_image(b"\xff\xd8jpg", self.out, "wall.jpg", to_png=True)
        self.assertEqual(second.name, "wall-2.png")
        self.assertEqual((self.out / "wall.jpg").read_bytes(), b"original")
        self.assertTrue((self.out / "wall.png").is_symlink())
        self.assertEqual(first.read_bytes(), second.read_bytes())
