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


class GrubSwitchTests(unittest.TestCase):
    def setUp(self):
        from bootloom import grub_recovery
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.logs = []
        self.priv = installer.Priv(str(self.root), log=self.logs.append)
        self.opts = dict(root=str(self.root), bootloader="grub", yes=True)
        self.menu = "/boot/grub/grub.cfg"
        self.theme = "/boot/grub/themes/bootloom"
        self.backup = grub_recovery
        self.priv.write("/etc/os-release", "ID=debian\n")
        self.priv.write(self.menu, "menuentry 'Previous' { true }\n", 0o600)
        self.priv.write("/etc/default/grub", 'GRUB_THEME="/boot/grub/themes/other/theme.txt"\n', 0o640)
        self.priv.write("/boot/grub/themes/other/theme.txt", "keep me")
        self.cfg = config.Config(wallpaper="builtin:solid", base_dir=self.root, resolution="320x180")

    def install(self, **kwargs):
        installer.install(self.cfg, dict(self.opts, **kwargs), log=self.logs.append, ask=False)

    def snapshot(self):
        return {str(p.relative_to(self.root)): (p.read_bytes(), p.stat().st_mode)
                for p in self.root.rglob("*") if p.is_file()}

    def recover(self, dry=False):
        self.backup.recover(dict(self.opts, dry_run=dry), log=self.logs.append, ask=False)

    def test_block_legacy_before_render_and_report_in_studio(self):
        from bootloom import studio
        for path, contents in [
                ("/etc/onepiece-grub/install.json", "{}"),
                ("/etc/grub.d/41_onepiece_actions", "#!/bin/sh"),
                ("/etc/kernel/postrm.d/zzz-onepiece-patch", "#!/bin/sh"),
                ("/etc/default/grub.d/theme.cfg", "export GRUB_THEME=/other"),
                ("/etc/bootloom/gallery/verified", "active")]:
            with self.subTest(path=path):
                self.priv.write(path, contents, 0o755)
                before = self.snapshot()
                with patch.object(installer.build, "build_grub") as render:
                    for dry_run in (True, False):
                        with self.assertRaises(installer.GrubConflict):
                            self.install(dry_run=dry_run)
                    render.assert_not_called()
                health = studio._unprivileged_health_checks(str(self.root), "grub")
                self.assertTrue(any(c["status"] == "fail" and "blocked" in c["title"] for c in health["checks"]))
                self.assertEqual(before, self.snapshot())
                self.priv.remove(path)
                if path.endswith(("install.json", "verified")):
                    Path(self.priv.path(path)).parent.rmdir()
        self.priv.write("/etc/default/grub", "# >>> onepiece-grub >>>\n")
        with self.assertRaisesRegex(installer.GrubConflict, "onepiece"):
            self.install()

    def test_generated_menu_checks(self):
        from bootloom import grub_guard
        good = "set theme=($root)/boot/grub/themes/bootloom/theme.txt\nmenuentry 'Linux' {\n linux /vmlinuz\n}\n"
        self.assertFalse(grub_guard.menu_problem(good))
        self.assertIn("theme", grub_guard.menu_problem(good + "set theme=/other/theme.txt\n"))
        self.assertIn("theme", grub_guard.menu_problem(good.replace("theme.txt", "theme.txt.old")))
        self.assertFalse(grub_guard.menu_problem(good + 'menuentry "Restart" { reboot }\n'
                                                        'menuentry "Restart to firmware" { fwsetup }\n'))
        self.assertIn("Restart", grub_guard.menu_problem(good + 'menuentry "Restart" { reboot }\n' * 2))
        self.assertIn("No OS", grub_guard.menu_problem(good.replace("linux /vmlinuz", "reboot")))
        self.assertIn("No OS", grub_guard.menu_problem(good.replace(
            "linux /vmlinuz", "linux16 /boot/memtest86+.bin\n configfile /boot/grub/custom.cfg")))
        self.assertFalse(grub_guard.menu_problem(good.replace("linux /vmlinuz", "blscfg")))

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_recovery_point_requires_confirmation_and_survives_an_aborted_uninstall(self):
        self.install()
        before = self.snapshot()
        with patch("builtins.input", return_value="n"), self.assertRaisesRegex(installer.InstallError, "cancelled"):
            self.backup.recover(dict(self.opts, yes=False), log=self.logs.append)
        self.assertEqual(before, self.snapshot())
        installer.uninstall(dict(self.opts, dry_run=True), log=self.logs.append)
        self.assertTrue(any("removes the previous GRUB recovery point" in msg for msg in self.logs))
        self.assertEqual(before, self.snapshot())
        with patch.object(installer, "_regen", side_effect=OSError("fault")), self.assertRaises(OSError):
            installer.uninstall(self.opts, log=self.logs.append)
        self.assertEqual(before, self.snapshot())
        installer.uninstall(self.opts, log=self.logs.append)
        self.assertFalse(self.backup.available(self.priv))

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_backup_verification_precedes_live_changes(self):
        before = self.snapshot()
        with patch.object(self.backup, "_archive_digest", return_value="corrupt"), \
                patch.object(installer.Priv, "copytree") as publish, \
                self.assertRaisesRegex(installer.InstallError, "Invalid GRUB recovery point"):
            self.install()
        publish.assert_not_called()
        self.assertEqual(before, self.snapshot())

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_first_install_recover_preview_and_restore_exact_menu(self):
        before = self.snapshot()
        self.install(dry_run=True)
        self.assertEqual(before, self.snapshot())
        self.install(lock=True, password_value="fixture password")
        for name in (self.backup.RECORD, self.backup.ARCHIVE):
            self.assertEqual(self.priv.file_mode(name), 0o600)
        installed = self.snapshot()
        self.recover(dry=True)
        self.assertEqual(installed, self.snapshot())
        with patch.object(installer, "_regen", side_effect=AssertionError("must not regenerate")):
            self.recover()
        self.assertFalse(self.priv.exists(self.theme))
        before["etc/default/grub.bak-bootloom"] = before["etc/default/grub"]
        self.assertEqual(before, self.snapshot())
        with self.assertRaisesRegex(installer.InstallError, "No retained"):
            self.recover()

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_reinstall_recovers_previous_theme_even_after_failed_restore(self):
        self.install()
        first = self.snapshot()
        self.cfg.title = "Second design"
        self.install()
        second = self.snapshot()
        self.assertNotEqual(first, second)
        write = installer.Priv.write

        def interrupt(priv, path, data, mode=0o644):
            write(priv, path, data, mode)
            if path == self.menu:
                raise OSError("fault after menu replacement")

        with patch.object(installer.Priv, "write", interrupt), self.assertRaises(OSError):
            self.recover()
        self.assertEqual(self.snapshot(), second)
        self.recover()
        for path in (self.backup.ARCHIVE, self.backup.RECORD):
            first.pop(path.lstrip("/"))
        self.assertEqual(self.snapshot(), first)

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_failed_switch_preserves_the_existing_recovery_point(self):
        self.install()
        before = self.snapshot()
        with patch.object(self.backup, "seal", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.install()
        self.assertEqual(before, self.snapshot())
        self.recover()

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_recovery_refuses_drift_tampering_and_links(self):
        self.install()
        for name in (self.menu, installer.DEFAULT_GRUB, self.theme + "/theme.txt",
                     self.backup.ARCHIVE, self.backup.RECORD):
            original = self.priv.read(name)
            mode = self.priv.file_mode(name)
            self.priv.write(name, original + b"changed", mode)
            changed = self.snapshot()
            for dry in (False, True):
                with self.subTest(name=name, dry=dry), self.assertRaises(installer.InstallError):
                    self.recover(dry)
                self.assertEqual(self.snapshot(), changed)
            self.priv.write(name, original, mode)
        archive = Path(self.priv.path(self.backup.ARCHIVE))
        archive.rename(archive.with_suffix(".old"))
        archive.symlink_to(archive.with_suffix(".old"))
        with self.assertRaisesRegex(installer.InstallError, "linked"):
            self.recover()

    def test_grub_guard_fstab_bls_and_protected_state_dir(self):
        import os
        from bootloom import grub_guard
        root = self.root / "guard_fix"
        (root / "etc").mkdir(parents=True)
        (root / "proc").mkdir(parents=True)
        (root / "etc/fstab").write_text("/dev/sda1 /boot ext4 defaults 0 2\n")
        (root / "proc/mounts").write_text("/dev/sda2 / ext4 rw 0 0\n")
        priv = installer.Priv(str(root), dry=True, log=lambda *_: None)
        probs = grub_guard.boot_mount_problems(priv)
        self.assertTrue(any("/boot" in p for p in probs), probs)
        (root / "proc/mounts").write_text("/dev/sda2 / ext4 rw 0 0\n/dev/sda1 /boot ext4 rw 0 0\n")
        self.assertEqual(grub_guard.boot_mount_problems(priv), [])
        # Linux exposes /proc/mounts as a symlink to self/mounts.
        self_mounts = root / "proc/self"
        self_mounts.mkdir()
        (self_mounts / "mounts").write_text("/dev/sda2 / ext4 rw 0 0\n/dev/sda1 /boot ext4 rw 0 0\n")
        (root / "proc/mounts").unlink()
        (root / "proc/mounts").symlink_to("self/mounts")
        self.assertEqual(grub_guard.boot_mount_problems(priv), [])

        bls_cfg = "set theme=($root)/boot/grub/themes/bootloom/theme.txt\nblscfg\n"
        self.assertIn("/boot/loader/entries", grub_guard.menu_problem(bls_cfg, priv=priv))
        entries = root / "boot/loader/entries"
        entries.mkdir(parents=True)
        (entries / "linux.conf").write_text("title Linux\nlinux /vmlinuz-linux\n")
        self.assertIn("No usable BLS", grub_guard.menu_problem(bls_cfg, priv=priv))
        (root / "boot/vmlinuz-linux").write_bytes(b"kernel")
        self.assertEqual(grub_guard.menu_problem(bls_cfg, priv=priv), "")
        # Single-partition installs (e.g. Fedora Cloud btrfs) reference /boot/vmlinuz-... directly.
        (entries / "linux.conf").write_text("title Fedora\nlinux /boot/vmlinuz-linux\n")
        self.assertEqual(grub_guard.menu_problem(bls_cfg, priv=priv), "")
        # Arbitrary paths outside /boot must never satisfy the BLS kernel check.
        (root / "etc/passwd").write_text("root:x:0:0::/root:/bin/sh\n")
        (entries / "linux.conf").write_text("title Bad\nlinux /etc/passwd\n")
        self.assertIn("No usable BLS", grub_guard.menu_problem(bls_cfg, priv=priv))

        if os.geteuid() != 0:
            secret_dir = root / "etc/bootloom"
            secret_dir.mkdir(mode=0o700)
            (secret_dir / "install.json").write_text("{}")
            os.chmod(secret_dir, 0o000)
            try:
                dry_priv = installer.Priv(str(root), dry=True, log=lambda *_: None)
                self.assertEqual(dry_priv.stat_kind("/etc/bootloom/install.json"), "unknown")
                self.assertIn("/etc/bootloom/install.json", dry_priv.unknown)
                grub_guard.conflicts(dry_priv)
                self.assertIn("/etc/bootloom", dry_priv.unknown)
            finally:
                os.chmod(secret_dir, 0o700)
