"""Installation transaction fault injection, always against a temporary root."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_all import HAVE_MKFONT, config, installer, make_png, setUpModule


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.logs = []
        self.priv = installer.Priv(str(self.root), log=self.logs.append)
        self.record = self.root / installer.JOURNAL.lstrip("/")

    def test_root_is_only_a_parent_and_never_a_destination(self):
        self.priv.write("/top", "value")
        self.assertEqual(self.priv.read("/top"), b"value")
        with self.assertRaises(installer.InstallError):
            self.priv.write("/", "invalid")
        self.assertEqual(self.priv.read("/top"), b"value")

    def test_backup_map_precedes_changes_and_does_not_include_file_contents(self):
        priv = self.priv
        dst = "/boot/grub/themes/bootloom"
        priv.write(dst + "/old", "keep")
        priv.write("/etc/default/grub", "original", 0o640)
        with self.assertRaisesRegex(RuntimeError, "abort"):
            with priv.transaction("grub", [dst, "/etc/default/grub"]):
                self.assertEqual(self.record.stat().st_mode & 0o777, 0o600)
                move = priv._move

                def check_before_move(src, target):
                    if src == dst:
                        changes = json.loads(self.record.read_bytes())["changes"]
                        self.assertEqual(changes[-1], {"path": dst, "backup": target})
                    move(src, target)

                with patch.object(priv, "_move", side_effect=check_before_move):
                    priv.write("/etc/default/grub", "new contents")
                    priv.remove(dst, tree=True)
                    priv.write("/created", "created contents")
                raw = self.record.read_text()
                self.assertNotIn("contents", raw)
                self.assertNotIn("original", raw)
                changes = json.loads(raw)["changes"]
                self.assertEqual(priv.read(changes[0]["backup"]), b"original")
                self.assertIsNone(changes[-1]["backup"])
                raise RuntimeError("abort")
        self.assertEqual(priv.read(dst + "/old"), b"keep")
        self.assertEqual(priv.read("/etc/default/grub"), b"original")
        self.assertEqual(priv.file_mode("/etc/default/grub"), 0o640)
        self.assertFalse(priv.exists("/created"))
        self.assertFalse(self.record.exists())

    def test_interrupted_install_blocks_new_writers_and_reports_originals(self):
        class Interruption(Exception):
            pass

        priv = self.priv
        cfg = "/boot/limine/limine.conf"
        priv.write(cfg, "/Linux\n")
        with patch.object(priv, "_rollback", side_effect=Interruption), self.assertRaises(Interruption):
            with priv.transaction("limine", [cfg]):
                priv.write(cfg, "changed")
                raise OSError("injected failure")
        journal = self.record.read_bytes()
        backup = json.loads(journal)["changes"][0]["backup"]
        self.assertEqual(priv.read(backup), b"/Linux\n")
        opts = {"root": str(self.root)}
        self.assertFalse(installer.doctor(opts, log=self.logs.append))
        self.assertIn(backup, "\n".join(self.logs))
        for loader in ("grub", "limine", "refind"):
            with self.subTest(loader=loader), self.assertRaisesRegex(installer.InstallError, "Pending"):
                installer.install(config.Config(), dict(opts, bootloader=loader), ask=False)
        self.assertEqual(self.record.read_bytes(), journal)
        self.assertEqual(priv.read(cfg), b"changed")

    def test_failed_journal_update_never_publishes_unrecorded_write(self):
        priv = self.priv
        priv.write("/a", "original")
        with self.assertRaisesRegex(OSError, "disk full"):
            with priv.transaction():
                priv.write("/b", "temporary")
                with patch.object(priv, "_journal", side_effect=OSError("disk full")):
                    priv.write("/a", "changed")
        self.assertFalse(priv.exists("/b"))
        self.assertEqual(priv.read("/a"), b"original")
        self.assertFalse(self.record.exists())

    def test_interrupted_cleanup_distinguished_from_interrupted_install(self):
        priv = self.priv
        priv.write("/a", "before")
        with patch.object(priv, "_discard", side_effect=OSError("cleanup failed")), self.assertRaises(OSError):
            with priv.transaction("refind"):
                priv.write("/a", "after")
        self.assertEqual(json.loads(self.record.read_bytes())["status"], "committed")
        self.assertEqual(priv.read("/a"), b"after")
        self.assertFalse(installer.doctor(dict(root=str(self.root)), log=self.logs.append))
        self.assertIn("Changes committed", "\n".join(self.logs))

    def test_regeneration_is_covered_and_operating_concurrently_is_blocked(self):
        path = "/boot/grub/grub.cfg"
        priv = self.priv
        priv.write(path, "original")
        with self.assertRaisesRegex(RuntimeError, "late failure"):
            with priv.transaction("grub"):
                with self.assertRaises(installer.InstallError):
                    with installer.Priv(str(self.root), log=self.logs.append).transaction():
                        self.fail("concurrent writer")
                installer._regen(priv, False, "grub-mkconfig", path, {})
                Path(priv.path(path)).write_text("regenerated")
                raise RuntimeError("late failure")
        self.assertEqual(priv.read(path), b"original")
        self.assertFalse(self.record.exists())

    def test_symlinked_parents_and_stale_reads_are_rejected(self):
        priv = self.priv
        (self.root / "other").mkdir()
        (self.root / "link").symlink_to(self.root / "other")
        with self.assertRaises(installer.InstallError):
            priv.write("/link/settings", "wrong")
        self.assertFalse(priv.exists("/other/settings"))
        self.assertIsNone(priv.read("/settings"))
        (self.root / "settings").write_text("external change")
        with self.assertRaisesRegex(installer.InstallError, "changed during preparation"):
            with priv.transaction():
                self.fail("stale read")
        self.assertFalse(self.record.exists())

    def test_each_backend_restores_original_files_on_late_failure(self):
        make_png(self.root / "wall.png", 160, 90, lambda x, y: (20, 30, 40))
        cfg = config.Config(wallpaper="wall.png", base_dir=self.root, resolution="160x90")
        configs = {
            "grub": ("/boot/grub/grub.cfg", "menuentry 'Rescue' { true }\n"),
            "limine": ("/boot/limine/limine.conf", "timeout: 27\n/Rescue\n    protocol: linux\n"),
            "refind": ("/boot/efi/EFI/refind/refind.conf", "timeout 27\ndefault_selection Rescue\n"),
        }

        def snapshot(root):
            return {p.relative_to(root): (p.read_bytes(), p.stat().st_mode) for p in root.rglob("*") if p.is_file()}

        write = installer.Priv.write
        for loader, (path, original) in configs.items():
            with self.subTest(loader=loader):
                if loader == "grub" and not HAVE_MKFONT:
                    self.skipTest("grub-mkfont not installed")
                root = self.root / loader
                priv = installer.Priv(str(root), log=self.logs.append)
                priv.write(path, original, 0o640)
                if loader == "grub":
                    priv.write("/etc/default/grub", "GRUB_TIMEOUT=27\nGRUB_DEFAULT=Rescue\n", 0o640)
                    priv.write("/etc/os-release", "ID=debian\n")
                elif loader == "refind":
                    priv.write("/proc/mounts", "/dev/vda1 /boot/efi vfat rw 0 0\n")
                before = snapshot(root)

                def fail_after_state(instance, dest, data, mode=0o644):
                    write(instance, dest, data, mode)
                    if dest == installer.state_path(loader):
                        record = json.loads(instance.read(installer.JOURNAL))
                        self.assertEqual(record["bootloader"], loader)
                        raise OSError("injected state failure")

                with patch.object(installer.Priv, "write", fail_after_state), self.assertRaisesRegex(
                        OSError, "injected state failure"):
                    installer.install(cfg, dict(root=str(root), bootloader=loader), log=self.logs.append, ask=False)
                self.assertEqual(snapshot(root), before)
