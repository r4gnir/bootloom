"""Regression checks for installer invariants. Use only isolated fixtures."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_all import HAVE_MKFONT, bootloaders, colors, config, installer, load_patcher, make_png, setUpModule
from bootloom import cli
from bootloom.bootloaders import limine, probe, refind


class BootSafety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.priv = installer.Priv(str(self.root), log=lambda *_: None)

    def test_merged_sbin_uses_only_checked_canonical_helper(self):
        local = self.root / "usr/local"
        (local / "bin").mkdir(parents=True)
        (local / "sbin").symlink_to("bin")
        installer.check_grub_files(self.priv, {})
        self.assertEqual(self.priv.patcher, "/usr/local/bin/bootloom-patch")
        with self.assertRaisesRegex(installer.InstallError, "location changed"):
            installer.check_grub_files(self.priv, {"patcher": True})
        (local / "bin/bootloom-patch").symlink_to("unrelated")
        with self.assertRaisesRegex(installer.InstallError, "linked"):
            installer.check_grub_files(self.priv, {})
        (local / "sbin").unlink()
        (local / "sbin").symlink_to("elsewhere")
        with self.assertRaisesRegex(installer.InstallError, "linked"):
            installer.check_grub_files(self.priv, {})

    def test_saved_default_diagnostics_ignore_comments_but_keep_active_settings(self):
        self.assertFalse(installer._uses_saved_default(
            "#GRUB_SAVEDEFAULT=true\n GRUB_DEFAULT=0 # GRUB_DEFAULT=saved\n"))
        for setting in ("GRUB_SAVEDEFAULT=true", 'export GRUB_SAVEDEFAULT="true" # enabled',
                        "GRUB_DEFAULT='saved'", "GRUB_SAVEDEFAULT=true;"):
            self.assertTrue(installer._uses_saved_default(setting), setting)
        for text in ("GRUB_SAVEDEFAULT=true\nGRUB_DEFAULT=0",
                     "GRUB_DEFAULT=saved\nGRUB_SAVEDEFAULT=false",
                     "GRUB_DEFAULT=saved\nGRUB_DEFAULT=$fallback",
                     "GRUB_DEFAULT=saved\nif false; then GRUB_DEFAULT=0; fi"):
            self.assertTrue(installer._uses_saved_default(text), text)

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_inherited_saved_default_blocked_until_explicit_fixed_choice(self):
        self.priv.write("/etc/os-release", "ID=debian\n")
        inherited = "GRUB_DEFAULT='saved'\nGRUB_SAVEDEFAULT=true\n"
        self.priv.write("/etc/default/grub", inherited)
        self.priv.write("/boot/grub/grub.cfg", "menuentry 'Linux' { true }\n")
        mounts = self.root / "mounts"
        opts = dict(root=str(self.root), mounts_file=str(mounts), bootloader="grub")
        cfg = config.Config(wallpaper="builtin:solid", resolution="160x90", base_dir=self.root)
        for device, fs in (("/dev/vda2", "zfs"), ("/dev/vda2", "f2fs"),
                           ("/dev/mapper/lv", "ext4"), ("/dev/vda2", "btrfs")):
            mounts.write_text(f"{device} /boot {fs} rw 0 0\n")
            with self.subTest(fs=fs), self.assertRaisesRegex(installer.InstallError, "Unsafe saved"):
                installer.install(cfg, opts, log=self.priv.log, ask=False)
            self.assertEqual(self.priv.read("/etc/default/grub"), inherited.encode())
            self.assertFalse(self.priv.exists(installer.state_path("grub")))
        config.set_option(cfg, "default_entry", "0")
        installer.install(cfg, opts, log=self.priv.log, ask=False)
        installed = self.priv.read("/etc/default/grub").decode()
        self.assertTrue(installed.startswith(inherited))
        self.assertIn("GRUB_DEFAULT=0", installed)
        self.assertIn("GRUB_SAVEDEFAULT=false", installed)
        self.assertFalse(installer._uses_saved_default(installed))
        installer.apply(opts, cfg=cfg, log=self.priv.log)
        self.priv.write("/etc/default/grub", installed + "GRUB_DEFAULT=saved\n")
        with self.assertRaisesRegex(installer.InstallError, "Unsafe saved"):
            installer.apply(opts, cfg=cfg, log=self.priv.log)
        self.priv.write("/etc/default/grub", installed)
        installer.uninstall(opts, log=self.priv.log)
        self.assertEqual(self.priv.read("/etc/default/grub"), inherited.encode())

    def test_missing_and_failed_checker_preserve_original(self):
        helper = load_patcher()
        cfg, plan = self.root / "grub.cfg", self.root / "plan.json"
        original = "menuentry 'Linux' { true }\n"
        cfg.write_text(original)
        plan.write_text(json.dumps(dict(cfg=str(cfg), names={"Linux": "Other"}, check="ignored")))
        with patch.object(helper, "find_tool", return_value=None):
            self.assertEqual(helper.main(["--config", str(plan)]), 4)
            self.assertEqual(helper.main(["--config", str(plan), "--verify"]), 4)
        self.assertEqual(cfg.read_text(), original)
        with patch.object(helper, "script_check", return_value=False):
            self.assertEqual(helper.main(["--config", str(plan)]), 4)
        self.assertEqual(cfg.read_text(), original)

    def test_unchanged_default_identity(self):
        helper = load_patcher()
        text = ("menuentry 'First' --id main { true }\n"
                "submenu 'Advanced' $menuentry_id_option 'advanced-id' {\n"
                " menuentry 'Beta' --id=b { true }\n"
                " menuentry 'Recovery' --id r { true }\n}\n"
                "menuentry 'Memory' { true }\n")
        for default, hide in (("0", "First"), ("main", "First"), ("1>0", "Beta"),
                              ("1>1", "First"), ("1>1", "Beta"), ("advanced-id>r", "Advanced"),
                              ("Advanced>Recovery", "Recovery"), ("saved", "Memory"),
                              ("missing", "Memory"), ("advanced-id>b", "Beta")):
            with self.subTest(default=default, hide=hide), self.assertRaises(ValueError):
                helper.patch_text(text, {}, False, hide=[hide], default_entry=default)
        for default in ("0", "1>0", "advanced-id>r", "Advanced>Beta", "main"):
            out, _ = helper.patch_text(text, {}, False, hide=["Memory"], default_entry=default)
            self.assertIn("bootloom hidden: Memory", out)

    def test_denied_dry_read_never_escalates(self):
        self.priv.dry = True
        with patch.object(Path, "read_bytes", side_effect=PermissionError), patch.object(self.priv, "_sudo") as run:
            self.assertIsNone(self.priv.read("/denied"))
            self.assertIn("/denied", self.priv.unknown)
            run.assert_not_called()

    def test_inaccessible_theme_is_unknown_during_review_and_blocked_on_write(self):
        folder = self.root / "boot/grub2"
        folder.mkdir(parents=True)
        protected = "/boot/grub2/themes/bootloom"
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o700)
        self.priv.dry = True
        with patch.object(self.priv, "_sudo") as run:
            installer.check_theme(self.priv, protected, {})
            self.assertIn(protected, self.priv.unknown)
            self.priv.dry = False
            with self.assertRaisesRegex(installer.InstallError, "protected theme directory"):
                installer.check_theme(self.priv, protected, {})
            run.assert_not_called()

    def test_restricted_esp_preserves_detection_but_blocks_writes(self):
        esp = self.root / "boot/efi"
        (esp / "EFI/refind").mkdir(parents=True)
        (esp / "EFI/refind/refind.conf").write_text("timeout 10\n")
        (self.root / "proc").mkdir()
        (self.root / "proc/mounts").write_text("/dev/vda1 /boot/efi vfat rw 0 0\n")
        cfg = self.root / "boot/grub/grub.cfg"
        cfg.parent.mkdir()
        cfg.write_text("menuentry 'Test' { true; }\n")
        searchable = probe.searchable
        with patch.object(probe, "searchable", lambda p: False if Path(p) == esp else searchable(p)):
            report = bootloaders.detect(self.root)
            self.assertEqual(report.active.id, "grub")
            self.assertEqual(report.esps[0]["mountpoint"], "/boot/efi")
            self.assertIn("Detection is incomplete", report.message)
            with self.assertRaisesRegex(installer.InstallError, "verify all EFI storage"):
                installer._resolve(opts=dict(root=self.root))
            backend, _ = installer._resolve(opts=dict(root=self.root, dry_run=True))
            self.assertEqual(backend.id, "grub")

    def test_apply_reads_configuration_without_install_overrides(self):
        path = self.root / "theme.conf"
        path.write_text("[theme]\nresolution=720p\n[boot]\nbootloader=limine\n")
        args = cli.build_parser().parse_args(["apply", "--conf", str(path), "--root", str(self.root)])
        with patch.object(installer, "apply") as apply:
            cli.cmd_apply(args)
        self.assertEqual(apply.call_args.kwargs["cfg"].bootloader, "limine")

    def test_visual_changes_keep_the_machine_boot_policy(self):
        cfg = config.Config()
        pal = colors.build_palette(cfg.colors, cfg.mode, cfg.accent or None, cfg.min_opacity / 100)

        def settings():
            return (installer.managed_block("/boot/grub/themes/bootloom/theme.txt", (1920, 1080), cfg),
                    refind._theme_conf_text(cfg, pal, 128, 48, "background.png"),
                    limine.BACKEND.managed_block(cfg, pal, "background.png", "boot():/test", (1920, 1080)))

        grub, ref, lim = settings()
        for key in ("GRUB_DEFAULT", "GRUB_TIMEOUT", "GRUB_DISABLE_RECOVERY", "GRUB_SAVEDEFAULT"):
            self.assertNotIn(key, grub)
        for key in ("timeout ", "default_selection ", "showtools ", "hideui "):
            self.assertNotIn(key, ref)
        for key in ("timeout:", "default_entry:", "remember_last_entry:", "editor_enabled:"):
            self.assertNotIn(key, lim)
        config.set_option(cfg, "timeout", "10")
        config.set_option(cfg, "default_entry", "0")
        grub, ref, lim = settings()
        self.assertIn("GRUB_TIMEOUT=10", grub)
        self.assertIn("GRUB_DEFAULT=0", grub)
        self.assertIn("default_selection 1", ref)
        self.assertIn("timeout: 10", lim)
        self.assertIn("default_entry: 1", lim)
        self.assertNotIn("explicit_boot", config.dump(cfg))

    def test_inherited_grub_default_protected_when_hiding_entries(self):
        helper = load_patcher()
        menu = "menuentry 'Linux' { true }\nmenuentry 'Rescue' { true }\n"
        for default in ("1", "Rescue", "$saved_entry"):
            with self.subTest(default=default), self.assertRaises(ValueError):
                helper.patch_text(f'set default="{default}"\n' + menu, {}, False, hide=["Rescue"])

    def test_regenerated_default_protected_even_with_a_nonzero_saved_plan(self):
        helper = load_patcher()
        menu = ('set default="Rescue"\n' + "menuentry 'Linux' { true }\n"
                "menuentry 'Other' { true }\nmenuentry 'Rescue' { true }\n")
        for names, hide in (({}, ["Rescue"]), ({"Rescue": "Fallback"}, [])):
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, "default"):
                helper.patch_text(menu, names, False, hide=hide, default_entry="1")

    def test_configuration_newlines_survive_repeated_theming_and_removal(self):
        block = refind.BACKEND.managed_block()
        for ending in ("", "\n", "\r\n", "\n\n", "\r\n\r\n"):
            for settings in ("GRUB_TIMEOUT=9", "timeout 9", ""):
                original = settings + ending
                once = installer.with_block(original, block)
                self.assertEqual(installer.with_block(once, block), once)
                self.assertEqual(installer.without_block(once), original)
                self.assertEqual(installer.without_block(original), original)
            raw = "timeout: 9\r\n/Arch Linux\r\n    protocol: linux\n  //Rescue # keep" + ending
            for mode, symbol in (("default", ""), ("ascii-badge", "OS"), ("cp437", "*"),
                                 ("pixel-glyph", "linux")):
                cfg = config.Config(limine_icons=mode, limine_symbol=symbol, limine_scope="same")
                once = limine.format_limine_entries(raw, cfg)
                self.assertEqual(limine.format_limine_entries(once, cfg), once)
                self.assertEqual(limine.strip_orig_tags(once), raw)
        added = installer.with_block("timeout 7", block) + "showtools reboot\n"
        self.assertEqual(installer.without_block(added), "timeout 7\nshowtools reboot\n")

    def test_damaged_markers_do_not_consume_a_user_entry(self):
        for broken in (installer.BEGIN, installer.END, installer.BEGIN + "\n" + installer.BEGIN + "\n" + installer.END):
            with self.assertRaises(installer.InstallError):
                installer.with_block(broken, "new")
            with self.assertRaises(installer.InstallError):
                installer.without_block(broken)
        with self.assertRaises(ValueError):
            limine.strip_orig_tags("# bootloom-orig: /Linux\n/Rescue\n")

    def test_unowned_grub_script_blocks_replacement(self):
        self.priv.write(installer.SCRIPT_MAIN, "# existing script\n")
        with self.assertRaisesRegex(installer.InstallError, "Untracked"):
            installer.check_grub_files(self.priv, {})
        self.assertEqual(self.priv.read(installer.SCRIPT_MAIN), b"# existing script\n")

    def test_rename_only_preserves_default_path_and_rejects_collisions(self):
        helper = load_patcher()
        menu = ("menuentry 'Linux' --id linux-id { true }\n"
                "submenu 'Advanced' --id tools {\n"
                " menuentry 'Recovery (safe)' --id rescue { true }\n"
                " menuentry 'Other' { true }\n}\n"
                "menuentry 'Windows' { true }\n")
        for default, names in (
                ("Linux", {"Linux": "Work"}),
                ("Advanced>0", {"Advanced": "Tools"}),
                ("1>Recovery (safe)", {"Recovery": "Rescue"}),
                ("tools>Recovery (safe)", {"Other": "Recovery (safe)"}),
                ("linux-id", {"Windows": "linux-id"}),
                ("saved", {"Linux": "Work"})):
            with self.subTest(default=default, names=names), self.assertRaises(ValueError):
                helper.patch_text(menu, names, False, default_entry=default)
        for default in ("linux-id", "0", "1>0", "tools>rescue", "Windows"):
            with self.subTest(default=default):
                changed, count = helper.patch_text(menu, {"Linux": "Work", "Advanced": "Tools",
                                                         "Recovery": "Rescue"}, False, default_entry=default)
                self.assertEqual(count, 3)
                self.assertIn("'Rescue (safe)' --id rescue", changed)

    def test_rename_only_rejection_keeps_generated_configuration_intact(self):
        helper = load_patcher()
        cfg, plan = self.root / "grub.cfg", self.root / "plan.json"
        original = ('set default="${next_entry}"\nset default="Second OS"\n'
                    "menuentry 'First' { true }\nmenuentry 'Second OS' { true }\n")
        cfg.write_text(original)
        for default in ("Second OS", "0"):
            plan.write_text(json.dumps(dict(cfg=str(cfg), default_entry=default, names={"Second OS": "Work"})))
            with self.subTest(default=default), patch.object(helper, "install") as replace:
                self.assertEqual(helper.main(["--config", str(plan)]), 5)
                replace.assert_not_called()
                self.assertEqual(cfg.read_text(), original)

    def test_failed_replacement_rolls_back_tree_and_files(self):
        src = self.root / "built"
        src.mkdir()
        (src / "theme.txt").write_text("new")
        dst = "/fixture/themes/bootloom"
        self.priv.write("/fixture/settings", "old")
        self.priv.write(dst + "/theme.txt", "old")
        with self.assertRaises(installer.InstallError):
            with self.priv.transaction():
                self.priv.copytree(src, dst)
                self.priv.write("/fixture/settings", "new")
                self.priv.write("/fixture/new", "new")
                self.assertEqual(self.priv.read(dst + "/theme.txt"), b"new")
                raise installer.InstallError("regeneration failed")
        self.assertEqual(self.priv.read(dst + "/theme.txt"), b"old")
        self.assertEqual(self.priv.read("/fixture/settings"), b"old")
        self.assertFalse(self.priv.exists("/fixture/new"))
        self.assertFalse(list(self.root.rglob("*bootloom-backup*")))

    def test_state_isolation_and_legacy_ownership(self):
        self.priv.write("/etc/bootloom/state.json", json.dumps({"bootloader": "limine"}))
        opts = dict(root=str(self.root), bootloader="refind")
        with self.assertRaises(installer.InstallError):
            installer.uninstall(opts)
        self.assertIsNone(installer.load_state(self.priv, "refind"))
        self.priv.write(installer.state_path("grub"), json.dumps({"family": "debian"}))
        with self.assertRaises(installer.InstallError):
            installer.load_state(self.priv)
        self.assertEqual(installer.read_state(self.priv)["bootloader"], "grub")
        self.assertEqual(installer.load_state(self.priv, "limine")["bootloader"], "limine")

    def test_unknown_loader_and_timeout_need_owner_decision(self):
        cfg = config.Config(timeout=0)
        with self.assertRaises(installer.InstallError):
            installer.install(cfg, dict(root=str(self.root)), ask=False)
        with self.assertRaises(installer.InstallError):
            installer.confirm_timeout(cfg, {"yes": True}, False, lambda *_: None)
        installer.confirm_timeout(cfg, {"allow_zero_timeout": True}, False, lambda *_: None)
        installer.confirm_timeout(cfg, {"dry_run": True}, False, lambda *_: None)

    def test_manual_target_cannot_override_detection(self):
        root = str(self.root)
        cfg = config.Config(bootloader="grub")
        with self.assertRaisesRegex(installer.InstallError, "No bootloader detected"):
            installer.install(cfg, dict(root=root), ask=False)
        self.priv.write("/boot/limine/limine.conf", "/Linux\n")
        for override in (None, "grub"):
            with self.subTest(override=override), self.assertRaisesRegex(
                    installer.InstallError, "Detected Limine, requested GRUB2"):
                installer.install(cfg if not override else config.Config(),
                                  dict(root=root, bootloader=override, yes=True), ask=False)
        self.assertEqual(bootloaders.resolve_backend(cfg, root=root, preview=True)[0].id, "grub")
        self.assertEqual(bootloaders.resolve_backend(cfg, override="limine", root=root)[0].id, "limine")
        self.assertFalse((self.root / "etc").exists())
        self.assertEqual(self.priv.read("/boot/limine/limine.conf"), b"/Linux\n")

    def test_unsupported_loader_blocks_manual_target(self):
        self.priv.write("/boot/syslinux/syslinux.cfg", "DEFAULT linux\n")
        with self.assertRaisesRegex(installer.InstallError, "SYSLINUX"):
            installer.install(config.Config(), dict(root=str(self.root), bootloader="grub"), ask=False)

    def test_ambiguous_on_disk_loaders_allow_only_preview(self):
        root = str(self.root)
        self.priv.write("/boot/grub/grub.cfg", "menuentry 'Linux' { true }\n")
        self.priv.write("/boot/efi/EFI/refind/refind.conf", "timeout 10\n")
        self.priv.write("/boot/limine/limine.conf", "/Linux\n")
        report = bootloaders.detect(root)
        self.assertIsNone(report.active)
        self.assertIn("multiple on-disk", report.ambiguity)
        for loader in bootloaders.SUPPORTED_LOADERS:
            with self.subTest(loader=loader), self.assertRaisesRegex(installer.InstallError, "Ambiguous"):
                installer.install(config.Config(), dict(root=root, bootloader=loader, yes=True), ask=False)
            self.assertEqual(bootloaders.resolve_backend(root=root, override=loader, preview=True)[0].id, loader)
        self.assertFalse((self.root / "etc").exists())

    def test_blocked_cli_install_preserves_local_configuration(self):
        from bootloom import cli

        path = self.root / "theme.conf"
        original = b"[theme]\nwallpaper = existing.png\n"
        path.write_bytes(original)
        self.priv.write("/boot/grub/grub.cfg", "menuentry 'Linux' { true }\n")
        self.priv.write("/boot/limine/limine.conf", "/Linux\n")
        rc = cli.main(["install", "--yes", "--conf", str(path), "--root", str(self.root),
                       "--wallpaper", str(self.root / "replacement.png")])
        self.assertEqual(rc, 2)
        self.assertEqual(path.read_bytes(), original)

    def test_efi_runtime_conflict_cannot_be_outvoted_by_files(self):
        root = str(self.root)
        self.priv.write("/boot/grub/grub.cfg", "menuentry 'Linux' { true }\n")
        self.priv.write("/boot/limine/limine.conf", "/Linux\n")
        evidence = dict(loader_info="Limine", boot_current=1, boot_paths=["/EFI/grub/grubx64.efi"])
        with patch.object(bootloaders.detect_mod, "read_efi_vars", return_value=evidence):
            with self.assertRaisesRegex(installer.InstallError, "conflicting EFI"):
                installer.install(config.Config(), dict(root=root, bootloader="grub"), ask=False)
            evidence["boot_paths"] = []
            self.assertEqual(bootloaders.resolve_backend(root=root)[0].id, "limine")

    @unittest.skipUnless(HAVE_MKFONT, "grub-mkfont not installed")
    def test_alternate_grub_directory_matches_plan_apply_and_uninstall(self):
        self.priv.write("/etc/os-release", "ID=debian\n")
        self.priv.write("/etc/default/grub", "GRUB_DEFAULT=0\n")
        target = "/boot/grub2/grub.cfg"
        self.priv.write(target, "menuentry 'Linux' { true }\n")
        make_png(self.root / "w.png", 160, 90, lambda x, y: (30, 30, 90))
        cfg = config.parse("[theme]\nwallpaper=w.png\nresolution=160x90\n", base_dir=self.root)
        opts = dict(root=str(self.root), grub_cfg=target)
        backend = bootloaders.get_backends()["grub"]
        plan = backend.dry_run_plan(cfg, root=opts["root"])
        self.assertEqual(plan["theme_dir"], "/boot/grub2/themes/bootloom")
        installer.install(cfg, opts, log=self.priv.log, ask=False)
        self.assertTrue(self.priv.exists(plan["theme_dir"] + "/theme.txt"))
        backend.apply(cfg, opts, log=self.priv.log)
        installer.uninstall(dict(root=opts["root"]), log=self.priv.log)
        self.assertFalse(self.priv.exists(plan["theme_dir"]))
        self.assertEqual(self.priv.read(target), b"menuentry 'Linux' { true }\n")

    def test_grub_theme_rejects_unmanaged_destinations(self):
        with self.assertRaisesRegex(installer.InstallError, "configuration path"):
            installer.grub_theme_dir("fedora", "/boot/efi/EFI/fedora/grub.cfg")

    def test_duplicate_grub_configs_and_stale_defaults_block_writes(self):
        root = str(self.root)
        self.priv.write("/etc/default/grub", "GRUB_TIMEOUT=10\n")
        with self.assertRaisesRegex(installer.InstallError, "No matching GRUB"):
            installer.install(config.Config(), dict(root=root), ask=False)
        for name in ("grub", "grub2"):
            self.priv.write(f"/boot/{name}/grub.cfg", "menuentry 'Linux' { true }\n")
        with self.assertRaisesRegex(installer.InstallError, "Ambiguous GRUB"):
            installer.install(config.Config(), dict(root=root, bootloader="grub"), ask=False)

    def test_install_requires_one_matching_efi_configuration(self):
        for backend, suffix in (("refind", "EFI/refind/refind.conf"), ("limine", "limine/limine.conf")):
            root = str(self.root / backend)
            priv = installer.Priv(root, log=lambda *_: None)
            for mount in ("/boot/efi", "/efi"):
                priv.write(f"{mount}/{suffix}", "# original\n")
            priv.write("/proc/mounts", "/dev/vda1 /boot/efi vfat rw 0 0\n/dev/vdb1 /efi vfat rw 0 0\n")
            with self.subTest(backend=backend), self.assertRaisesRegex(installer.InstallError, "Ambiguous"):
                installer.install(config.Config(), dict(root=root, bootloader=backend), ask=False)
            for esp in ("/absent", "/efi/..", "efi"):
                with self.assertRaisesRegex(installer.InstallError, "EFI partition"):
                    installer.install(config.Config(), dict(root=root, esp=esp), ask=False)
            selected, report = bootloaders.resolve_backend(root=root, esp="/efi")
            self.assertEqual(bootloaders.checked_config(report, root, "/efi"), f"/efi/{suffix}")
            self.assertEqual(selected.resolve_paths(root=root, esp="/efi")["cfg_file"], f"/efi/{suffix}")
            self.assertFalse(priv.exists("/etc/bootloom"))

    def test_efi_folder_without_a_mounted_partition_is_preview_only(self):
        root = str(self.root)
        self.priv.write("/boot/efi/EFI/refind/refind.conf", "timeout 10\n")
        with self.assertRaisesRegex(installer.InstallError, "mounted EFI partition"):
            installer.install(config.Config(), dict(root=root, esp="/boot/efi"), ask=False)
        self.assertEqual(bootloaders.resolve_backend(root=root, preview=True)[0].id, "refind")

    def test_stale_installation_record_cannot_override_detection(self):
        self.priv.write("/boot/limine/limine.conf", "/Linux\n")
        self.priv.write(installer.state_path("grub"), json.dumps({"bootloader": "grub"}))
        opts = dict(root=str(self.root), bootloader="grub")
        for action in (installer.apply, installer.uninstall):
            with self.subTest(action=action), self.assertRaisesRegex(installer.InstallError, "Detected Limine"):
                action(opts)
        with self.assertRaisesRegex(installer.InstallError, "Detected Limine"):
            installer.set_password(config.Config(), opts, remove=True)
        self.assertTrue(self.priv.exists(installer.state_path("grub")))

    def test_set_password_checks_conflicts_and_patcher_handles_keep(self):
        self.priv.write("/boot/grub/grub.cfg", "menuentry 'Linux' { linux /vmlinuz }\n")
        self.priv.write("/etc/onepiece-grub/state", "legacy")
        with self.assertRaisesRegex(installer.GrubConflict, "onepiece-grub"):
            installer.set_password(config.Config(), dict(root=str(self.root), bootloader="grub"))
        helper = load_patcher()
        menu = "set default=\"0\"\nmenuentry 'Linux' { true }\nmenuentry 'Rescue' { true }\n"
        out, changed = helper.patch_text(menu, {}, False, hide=["Rescue"], default_entry="keep")
        self.assertEqual(changed, 1)
        self.assertIn("# bootloom hidden: Rescue", out)
        with self.assertRaisesRegex(ValueError, "default"):
            helper.patch_text(menu, {}, False, hide=["Linux"], default_entry="keep")

    def test_inherited_default_scans_grub_d_dropins(self):
        self.priv.write("/etc/default/grub.d/90-saved.cfg", "GRUB_SAVEDEFAULT=true\n")
        self.priv.write("/proc/mounts", "/dev/vda1 /boot btrfs rw 0 0\n")
        with self.assertRaisesRegex(installer.InstallError, "Unsafe saved GRUB default"):
            installer._check_inherited_default(
                self.priv, dict(mounts_file=self.priv.path("/proc/mounts")),
                "/boot/grub/grub.cfg", "GRUB_DEFAULT=0\n",
            )
