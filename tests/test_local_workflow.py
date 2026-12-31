"""Offline Studio and fake-root checks. Run in a disposable guest."""
import base64
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from test_all import (HAVE_MKFONT, bootloaders, build, bundles, config, installer, limine_backend,
                      make_png, pngio, preview, setUpModule, studio, wallpapers)


def gray_jpeg():
    """One 8x8 gray block with a one-symbol DC table and an end-of-block code."""
    return (b"\xff\xd8\xff\xdb\0\x43\0" + bytes([1]) * 64
            + b"\xff\xc0\0\x0b\x08\0\x08\0\x08\x01\x01\x11\0"
            + b"\xff\xc4\0\x26\0\x01" + bytes(16) + b"\x10\x01" + bytes(16)
            + b"\xff\xda\0\x08\x01\x01\0\0\x3f\0\x3f\xff\xd9")


class LocalWorkflow(unittest.TestCase):
    def test_qemu_waits_for_the_requested_menu_frame(self):
        from bootloom import qemu_preview

        header = b"P6\n2 1\n255\n"
        menu = header + b"\0\0\0\xff\xff\xff"
        frames = [b"P6\n1 2\n255\n" + menu[-6:], header + bytes(6), header + b"\0",
                  header + b"\0\0\0\x01\x01\x01", menu, menu]
        with tempfile.TemporaryDirectory() as tmp, patch.object(qemu_preview.time, "sleep"):
            path = Path(tmp) / "capture.ppm"
            monitor = Mock()
            monitor.cmd.side_effect = lambda cmd: path.write_bytes(frames.pop(0))
            qemu_preview._wait_for_frame(monitor, path, "2x1")
            self.assertEqual(frames, [])
            self.assertEqual(path.read_bytes(), menu)
            for data in (header + bytes(6), header + b"\0", b"invalid", None):
                with self.subTest(data=data):
                    monitor.cmd.side_effect = lambda cmd: path.write_bytes(data) if data else None
                    with self.assertRaisesRegex(qemu_preview.QemuPreviewError, "No stable GRUB"):
                        qemu_preview._wait_for_frame(monitor, path, "2x1", timeout=0)

    def test_cancelled_studio_response_closes_the_connection(self):
        handler = studio.make_handler(None)
        for failure in (BrokenPipeError, ConnectionResetError):
            for where in ("headers", "body"):
                with self.subTest(where=where, failure=failure):
                    response = Mock(close_connection=False)
                    write = response.end_headers if where == "headers" else response.wfile.write
                    write.side_effect = failure
                    handler._send_json(response, {"ok": True})
                    self.assertTrue(response.close_connection)
                    response.send_response.assert_called_once_with(200)
        response = Mock()
        response.wfile.write.side_effect = OSError("unrelated I/O error")
        with self.assertRaisesRegex(OSError, "unrelated"):
            handler._send_json(response, {})

    def test_studio_refuses_root_before_creating_state(self):
        with patch.object(studio.os, "geteuid", return_value=0), patch.object(studio, "StudioState") as state:
            with self.assertRaisesRegex(PermissionError, "regular user"):
                studio.start_server(port=0)
            state.assert_not_called()

    def test_review_commands_only_for_system_root(self):
        for backend in ("grub", "refind", "limine"):
            conf = Path("my theme.conf")
            dry = studio._review_commands(backend, conf, "/")
            self.assertIn("sudo ./bootloom install", dry["command"])
            self.assertNotIn("--yes", dry["command"])
            self.assertEqual(dry["command"], f"sudo ./bootloom install --bootloader {backend} --conf 'my theme.conf'")
            self.assertEqual(dry["dry_command"], dry["command"][5:] + " --dry-run")
            self.assertEqual(dry["restore_command"], f"sudo ./bootloom uninstall --bootloader {backend}")
            self.assertEqual(dry["recovery_command"], "sudo ./bootloom recover --dry-run" if backend == "grub" else "")
            self.assertFalse(any(studio._review_commands(backend, conf, self.root).values()))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.wall = self.base / "background.png"
        make_png(self.wall, 40, 24, lambda *_: (240, 245, 250))
        self.root = self.base / "fixture"
        self.root.mkdir()
        self.conf = self.base / "theme.conf"
        self.conf.write_text("[theme]\nresolution=480x270\nwallpaper=background.png\n")

    def test_detection_survives_protected_grub_scripts_and_efi_directories(self):
        defaults = self.root / "etc/default/grub"
        defaults.parent.mkdir(parents=True)
        defaults.write_text("GRUB_TIMEOUT=5\n")
        cfg = self.root / "boot/grub/grub.cfg"
        cfg.parent.mkdir(parents=True)
        cfg.write_text("menuentry 'Linux' { true; }\n")
        (self.root / "proc").mkdir()
        (self.root / "proc/mounts").write_text("/dev/vda1 /boot/efi vfat rw 0 0\n")
        for folder in ("etc/grub.d", "boot/efi"):
            private = self.root / folder
            private.mkdir(mode=0)
            self.addCleanup(private.chmod, 0o700)
        health = studio._unprivileged_health_checks(str(self.root), "grub")
        self.assertIsNone(health["lock_enabled"])
        report = bootloaders.detect(self.root)
        self.assertEqual(report.active.id, "grub")
        self.assertIn("Detection is incomplete", report.message)
        with self.assertRaisesRegex(installer.InstallError, "verify all EFI storage"):
            installer._resolve(opts={"root": str(self.root)})

    def test_secure_boot_state_and_loader_specific_guidance(self):
        probe = bootloaders.detect_mod
        self.assertEqual(probe.secure_boot(self.root), "off")
        folder = self.root / "sys/firmware/efi/efivars"
        folder.mkdir(parents=True)
        guid = "8be4df61-93ca-11d2-aa0d-00e098032b8c"
        (folder / "SecureBoot-irrelevant").write_bytes(bytes(5))
        self.assertEqual(probe.secure_boot(self.root), "unknown")
        (folder / ("BootCurrent-" + guid)).write_bytes(bytes(6))
        self.assertEqual(probe.secure_boot(self.root), "unsupported")
        state = folder / ("SecureBoot-" + guid)
        for value, expected in ((b"", "unknown"), (bytes(4), "unknown"), (bytes([2])*5, "unknown"),
                                (bytes(5), "off"), (bytes(4) + b"\x01", "on")):
            state.write_bytes(value)
            self.assertEqual(probe.secure_boot(self.root), expected)
        for loader, word in (("refind", "drivers"), ("grub", "modules"), ("limine", "checksum")):
            health = studio._unprivileged_health_checks(str(self.root), loader)
            self.assertEqual(health["secure_boot"], "on")
            self.assertTrue(any(word in item["detail"] and item["status"] == (
                "fail" if loader == "limine" else "warn") for item in health["checks"]))

    def test_limine_preserves_config_when_secure_boot_is_on_or_unreadable(self):
        conf = self.root / "boot/limine/limine.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("/Linux\n    protocol: linux\n")
        (conf.parent / "limine-bios.sys").write_bytes(b"LIM")
        cfg = config.Config(bootloader="limine", wallpaper="background.png",
                            resolution="320x180", base_dir=self.base).validate()
        backend = limine_backend.BACKEND
        for state in ("on", "unknown"):
            with patch.object(bootloaders.detect_mod, "secure_boot", return_value=state):
                for dry_run in (True, False):
                    opts = dict(root=str(self.root), dry_run=dry_run)
                    for action in (lambda: backend.install(cfg, opts, ask=False),
                                   lambda: backend.apply(cfg, opts), lambda: backend.uninstall(opts)):
                        with self.assertRaisesRegex(installer.InstallError, "enrolled configuration"):
                            action()
        self.assertEqual(conf.read_text(), "/Linux\n    protocol: linux\n")
        self.assertFalse((conf.parent / "themes").exists())
        self.assertFalse((self.root / "etc/bootloom").exists())

    def test_limine_plan_and_install_point_to_the_same_asset(self):
        for suffix, name in (("png", "background.png"), ("jpg", "background.jpg"), ("JPEG", "background.jpg")):
            with self.subTest(ext=suffix):
                root = self.root / suffix
                conf = root / "boot/limine/limine.conf"
                conf.parent.mkdir(parents=True)
                original = "timeout: 21\n/Ubuntu\n    protocol: linux\n"
                conf.write_text(original)
                (conf.parent / "limine-bios.sys").write_bytes(b"LIM")
                wp = self.wall.with_suffix("." + suffix)
                if suffix != "png":
                    wp.write_bytes(gray_jpeg())
                cfg = config.Config(bootloader="limine", wallpaper=wp.name,
                                    min_opacity=25, resolution="320x180", base_dir=self.base).validate()
                plan = limine_backend.BACKEND.dry_run_plan(cfg, root=str(root))
                self.assertEqual(conf.read_text(), original)
                dst = root / plan["theme_dir"].lstrip("/")
                self.assertFalse(dst.exists())
                installer.install(cfg, dict(root=str(root)), log=lambda *a: None, ask=False)
                snippet = (dst / "limine.theme.conf").read_text()
                self.assertEqual(plan["config_block"], snippet)
                self.assertIn(snippet, conf.read_text())
                uri = limine_backend.BACKEND.resolve_paths(root=str(root))["boot_uri"]
                for text in (plan["config_block"], snippet, conf.read_text()):
                    self.assertEqual([line for line in text.splitlines() if line.startswith("wallpaper:")],
                                     [f"wallpaper: {uri}/{name}"])
                self.assertIn("timeout: 21", conf.read_text())
                if suffix == "png":
                    self.assertEqual(pngio.png_size(dst / name), (320, 180))
                else:
                    self.assertEqual((dst / name).read_bytes(), wp.read_bytes())

    def test_grub_entry_preflight_distinguishes_titles_rules_and_indexes(self):
        def entry(title, kind="menuentry"):
            return dict(title=title, top_level=True, kind=kind)

        entries = [entry("Linux"), entry("Windows (on disk 1)"), entry("Advanced", "submenu")]
        for change in (
            dict(default_entry="Windows (on disk 1)", hide_entries={"Windows": True}),
            dict(default_entry="1", hide_entries={"Linux": True}),
            dict(default_entry="Linux", names={"Linux": "My OS"}),
            dict(default_entry="Linux", names={"Windows": "Linux"}),
            dict(default_entry="Advanced"),
            dict(remember_last=True, names={"Windows": "Work"}),
        ):
            with self.subTest(change=change), self.assertRaises(config.ConfigError):
                studio._check_entry_rules(config.Config(**change), entries)
        with self.assertRaisesRegex(config.ConfigError, "duplicate"):
            studio._check_entry_rules(config.Config(default_entry="Linux"), entries + [entry("Linux")])
        studio._check_entry_rules(config.Config(default_entry="Linux", hide_entries={"Lin": True}), entries)
        studio._check_entry_rules(config.Config(default_entry="1", names={"Windows": "Work"}), entries)

    def test_review_checks_visible_grub_titles_including_renames(self):
        layout = Mock(scroll_w=8, menu=Mock(w=100), item=Mock(pad=4, icon=16, space=2))
        built = Mock(layout=layout, pf2={"main": Mock(width=lambda text: len(text) * 5)})
        cfg = config.Config()
        entries = [{"title": "Long OS name (disk 1)"}, {"title": "Linux"}]
        self.assertEqual(studio._clipped_title(cfg, entries, built), "Long OS name (disk 1)")
        cfg.names = {"Long OS name": "OS"}
        self.assertEqual(studio._clipped_title(cfg, entries, built), "")
        cfg.names["Linux"] = "Development environment"
        self.assertEqual(studio._clipped_title(cfg, entries, built), "Development environment")
        cfg.hide_entries["Linux"] = True
        self.assertEqual(studio._clipped_title(cfg, entries, built), "")

    def test_studio_scroll_and_token_on_every_available_loader(self):
        server, state = studio.start_server(self.conf, port=0, root=str(self.root))
        self.addCleanup(state.close)
        self.addCleanup(server.server_close)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        self.assertEqual(server.server_address[0], "127.0.0.1")

        def request(path, payload=None, token=True, status=200):
            conn = http.client.HTTPConnection(*server.server_address, timeout=60)
            try:
                headers = {"Content-Type": "application/json"}
                if token:
                    headers["X-Bootloom-Token"] = state.token
                if payload is None:
                    conn.request("GET", path)
                else:
                    conn.request("POST", path, json.dumps(payload), headers)
                response = conn.getresponse()
                raw = response.read()
                self.assertEqual(response.status, status, raw[:150])
                binary = response.getheader("Content-Type") in ("image/png", "font/ttf", "font/otf")
                return raw if path == "/" or binary else json.loads(raw)
            finally:
                conn.close()

        html = request("/")
        for control in ("longMenu", "dropzone", "fileUpload", "btnChooseWall", "wallCollectionLabel",
                        "wallCategory", "builtinWallSelect", "builtinWallGrid", "prevWalls", "nextWalls",
                        "repoSelect", "btnBrowseWalls", "wallSearch", "pngOnly", "wallGrid"):
            self.assertIn(f'id="{control}"'.encode(), html)
        self.assertLess(html.index(b'id="dropzone"'), html.index(b'id="wallCollectionLabel"'))
        self.assertLess(html.index(b'id="builtinWallGrid"'), html.index(b'id="repoSelect"'))
        for removed in (b"localWallSelect", b"f_wallpaper", b"localWallAssets", b"localWallChips",
                        b"fitChecksCard", b"fitCheckText"):
            self.assertNotIn(removed, html)
        meta = request("/api/meta")
        from bootloom import fonts
        for face in meta["fonts"]:
            key = face["key"]
            self.assertEqual(request("/api/font-sample?key=" + key), fonts.face_path(key).read_bytes())
        for key in ("", "..%2Ftheme.conf", "system:Sans", "unknown"):
            request("/api/font-sample?key=" + key, status=404)
        with patch.object(fonts, "face_path", return_value=Mock(suffix=".ttf", is_symlink=lambda: True)):
            request("/api/font-sample?key=mock", status=404)
        request("/api/preview", {}, token=False, status=403)
        original = self.conf.read_bytes()
        for change in (dict(names={"Work": ""}), dict(names={"bad=key": "OS"}),
                       dict(hide_entries={"Linux": "false"}), dict(timeout=-1), dict(timeout=1.5),
                       dict(remember_last="false"), dict(blur_radius=41), dict(panel_shadow=33),
                       dict(title="X" * 15), dict(title="Bad<Title"),
                       dict(default_entry="Linux", hide_entries={"Linux": True})):
            with self.subTest(change=change):
                for route in ("/api/save", "/api/dry-run"):
                    result = request(route, {"config": dict(bootloader="grub", **change)}, status=400)
                    self.assertIn("error", result)
                self.assertEqual(original, self.conf.read_bytes())
        for loader in bootloaders.SUPPORTED_LOADERS:
            # Inactive GRUB rules must never change the native loader's policy.
            draft = dict(bootloader=loader, timeout=3600, panel_radius=39, panel_shadow=31,
                         panel_border=8, min_opacity=0, blur_radius=39, font_scale=1.237)
            if loader != "grub":
                draft.update(default_entry="Linux", hide_entries={"Linux": True})
            request("/api/save", {"config": draft})
            saved = request("/api/config")["config"]
            self.assertEqual({key: saved[key] for key in draft}, draft)
        self.assertIn("background.png", meta["local_wallpapers"])
        catalog = {item["key"]: item["category"] for item in meta["builtin_wallpapers"]}
        self.assertEqual(len(catalog), 117)
        self.assertEqual(catalog["halcyon"], "ASCII Typography")
        self.assertEqual(catalog["ice-cube"], "Y2K")
        self.assertEqual(catalog["skywell"], "Bootloom Originals")
        url = "/api/design-sample?kind=wallpaper&key="
        # Cover all packaged thumbnails and one on-demand preview without requiring FFmpeg.
        samples = {request(url + key) for key, category in catalog.items()
                   if category == "Bootloom Originals" or key == "ice-cube"}
        self.assertEqual(len(samples), 28)
        for data in samples:
            self.assertEqual(pngio.parse_header(data[:33])[:2], (288, 162))
        for bad in ("..%2Fbackground", "solid", "unknown", "skywell.png"):
            request(url + bad, status=404)
        custom = {"filename": "skywell.png", "data_b64": base64.b64encode(self.wall.read_bytes()).decode()}
        request("/api/upload-wallpaper", custom, token=False, status=403)
        uploaded = request("/api/upload-wallpaper", custom)
        self.assertEqual(uploaded["path"], "walls/skywell.png")
        self.assertIn(uploaded["path"], uploaded["local_wallpapers"])
        self.assertEqual((self.base / uploaded["path"]).read_bytes(), self.wall.read_bytes())
        for value in ("builtin:skywell", "builtin:halcyon", uploaded["path"], "builtin:solid"):
            request("/api/save", {"config": {"wallpaper": value, "resolution": "480x270"}})
            self.assertEqual(request("/api/config")["config"]["wallpaper"], value)
        for loader in bootloaders.SUPPORTED_LOADERS:
            with self.subTest(loader=loader):
                if loader == "grub" and not HAVE_MKFONT:
                    self.skipTest("GRUB preview requires grub-mkfont")
                cfg = dict(bootloader=loader, resolution="480x270", title="X" * 14)
                payload = dict(config=cfg, fast=False, long_menu=True)
                first = request("/api/preview", dict(payload, selected=0))
                self.assertEqual(first["generated_file"], {
                    "grub": "theme.txt", "refind": "theme.conf", "limine": "limine.theme.conf",
                }[loader])
                last = request("/api/preview", dict(payload, selected=9999))
                count = len(meta["refind_samples" if loader == "refind" else "sample_entries"])
                count += len(meta["extra_samples"])
                self.assertEqual(last["bootloader"], loader)
                self.assertEqual(first["menu_box"]["start"], 0)
                box = last["menu_box"]
                self.assertEqual(box["horizontal"], loader == "refind")
                self.assertGreater(box["start"], 0)
                self.assertEqual(box["start"] + box["rows"], count)
                self.assertLessEqual(box["x"] + box["w"], 1.00001)
                self.assertLessEqual(box["y"] + box["h"], 1.00001)
                self.assertGreater(box["pitch"], 0)
                self.assertNotEqual(first["image_b64"], last["image_b64"])
                self.assertEqual(pngio.parse_header(base64.b64decode(last["image_b64"])[:33])[:2], (480, 270))
                self.assertEqual(first["theme_txt"], last["theme_txt"])
                cfg["wallpaper"] = "builtin:skywell"
                art = request("/api/preview", dict(payload, selected=0))
                self.assertIn("builtin:skywell", art["conf_text"])
                self.assertNotEqual(art["image_b64"], first["image_b64"])
                cfg["wallpaper"] = uploaded["path"]
                self.assertEqual(request("/api/preview", dict(payload, selected=0))["image_b64"],
                                 first["image_b64"])
        self.assertEqual(list(self.root.iterdir()), [])

        legacy = self.root / "etc/onepiece-grub"
        legacy.mkdir(parents=True)
        menu = self.root / "boot/grub/grub.cfg"
        menu.parent.mkdir(parents=True)
        menu.write_text("menuentry 'Linux' { linux /vmlinuz }\n")
        draft = dict(bootloader="grub", title="Still editable", resolution="480x270", wallpaper="background.png")
        request("/api/save", {"config": draft})
        blocked = request("/api/dry-run", {"config": draft})
        self.assertTrue(blocked["saved"])
        self.assertIn("/etc/onepiece-grub", blocked["blocked"])
        for key in ("command", "dry_command", "recovery_command", "restore_command"):
            self.assertEqual(blocked[key], "")
        self.assertEqual(menu.read_text(), "menuentry 'Linux' { linux /vmlinuz }\n")
        self.assertTrue(legacy.is_dir())
        self.assertIn("Still editable", self.conf.read_text())

    def test_limine_review_reuses_the_rendered_wallpaper_and_transparency(self):
        conf = self.root / "boot/limine/limine.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("/Linux\n    protocol: linux\n")
        (conf.parent / "limine-bios.sys").write_bytes(b"LIM")
        server, state = studio.start_server(self.conf, port=0, root=str(self.root))
        self.addCleanup(state.close)
        self.addCleanup(server.server_close)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        backend = limine_backend.BACKEND
        cfg = dict(bootloader="limine", resolution="720p", wallpaper="background.png", min_opacity=25)
        with patch.object(backend, "build", wraps=backend.build) as build:
            conn = http.client.HTTPConnection(*server.server_address, timeout=60)
            try:
                conn.request("POST", "/api/dry-run", json.dumps(dict(config=cfg)),
                             {"Content-Type": "application/json", "X-Bootloom-Token": state.token})
                response = conn.getresponse()
                review = json.loads(response.read())
                self.assertEqual(response.status, 200, review.get("error"))
            finally:
                conn.close()
            self.assertEqual(build.call_count, 1)
        self.assertEqual(conf.read_text(), "/Linux\n    protocol: linux\n")
        self.assertFalse((conf.parent / "themes").exists())
        result = backend.build(config.Config(base_dir=self.base, **cfg), self.base / "actual",
                               root=str(self.root), log=lambda *_: None)
        self.assertEqual(review["config_block"], (result.out / "limine.theme.conf").read_text())

    def test_limine_transparency_matches_preview_opacity(self):
        for opacity in (0, 40, 90, 100):
            cfg = config.Config(bootloader="limine", base_dir=self.base, resolution="320x180",
                                min_opacity=opacity)
            result = limine_backend.BACKEND.build(cfg, self.base / str(opacity), log=lambda *_: None)
            lines = (result.out / "limine.theme.conf").read_text().splitlines()
            background = next(line.split()[1] for line in lines if line.startswith("term_background:"))
            self.assertEqual(len(background), 8)
            self.assertAlmostEqual(1 - int(background[:2], 16) / 255, result.layout.background_alpha)
            self.assertGreaterEqual(result.layout.background_alpha, opacity / 100 - 1 / 255)
            self.assertGreaterEqual(result.layout.background_alpha, 0x88 / 255)
            self.assertEqual(result.info["palette"][0]["opacity"], round(result.layout.background_alpha * 100))

    def test_refind_tile_transparency_roundtrip_and_native_files(self):
        key = "refind_tile_transparency"
        self.assertNotIn(key, config.dump(config.Config()))
        for bad in (-2, 101, 1.25, True):
            with self.assertRaises(config.ConfigError):
                studio._dict_to_cfg({key: bad}, self.base)
        for pct in (0, 43, 100):
            cfg = config.Config(bootloader="refind", base_dir=self.base, resolution="320x180",
                                refind_tile_transparency=pct)
            self.assertEqual(config.parse(config.dump(cfg, appearance=True)).refind_tile_transparency, pct)
            result = studio.refind_mod.BACKEND.build(cfg, self.base / str(pct), only_icons=set(), log=lambda *_: None)
            self.assertEqual(result.info["tile_transparency"], pct)
            for size in ("big", "small"):
                w, h, rows = pngio.read_png(result.out / f"selection_{size}.png")
                self.assertEqual(rows[h//2][4*(w//2)+3], round(255 * (100 - pct) / 100))
                self.assertEqual(max(rows[h//2][3::4]), 255)

    def test_selection_reuses_build_and_wallpaper_edits_invalidate_it(self):
        state = studio.StudioState(self.conf, self.base, root=str(self.root))
        self.addCleanup(state.close)
        cfg = config.Config(bootloader="limine", base_dir=self.base, resolution="320x180")
        backend = limine_backend.BACKEND
        first = state.preview_build(backend, cfg, set())
        self.assertIs(first, state.preview_build(backend, cfg, set()))
        before = bytes(first.rows[0])
        make_png(self.wall, 40, 24, lambda *_: (4, 5, 6))
        second = state.preview_build(backend, cfg, set())
        self.assertNotEqual(before, second.rows[0])
        self.assertFalse(first.out.exists())
        cfg.font_scale = 1.3
        edited = state.preview_build(backend, cfg, set())
        self.assertEqual(edited.layout.font_scale, 2)
        self.assertIn("term_font_scale: 2x2", (edited.out / "limine.theme.conf").read_text())
        for width in (360, 400, 440):
            cfg.resolution = f"{width}x240"
            state.preview_build(backend, cfg, set())
        self.assertEqual(len(state._bg_cache), 3)
        self.assertEqual(len(list(Path(state._cache_dir.name).glob("*.png"))), 3)
        self.assertTrue(self.wall.exists())

    def test_jpeg_conversion_is_only_used_for_display(self):
        state = studio.StudioState(self.conf, self.base, root=str(self.root))
        self.addCleanup(state.close)
        (self.base / "gray.jpg").write_bytes(gray_jpeg())
        cfg = config.Config(bootloader="limine", base_dir=self.base, resolution="320x180", wallpaper="gray.jpg")

        def convert(src, dest):
            make_png(dest, 8, 8, lambda x, y: (128, 128, 128) if y == 0 else (16, 16, 16))
            return dest

        with patch.object(wallpapers, "convert_to_png", side_effect=convert):
            result = state.preview_build(limine_backend.BACKEND, cfg, set())
            cli = build.build(cfg, self.base / "cli", root=str(self.root), log=lambda *a: None)
            preview.load_jpeg_preview(cli, self.base)
            self.assertEqual(cli.rows, result.rows)
        self.assertEqual(result.rows[0][:4], b"\x80\x80\x80\xff")
        self.assertIn("/background.jpg", (result.out / "limine.theme.conf").read_text())

    def test_rejects_invalid_jpeg_before_conversion_or_export(self):
        state = studio.StudioState(self.conf, self.base, root=str(self.root))
        self.addCleanup(state.close)
        cfg = config.Config(base_dir=self.base, wallpaper="bad.jpg", resolution="320x180")
        oversized = gray_jpeg().replace(b"\x08\0\x08\0\x08\x01", b"\x08\xff\xff\xff\xff\x01")
        for data in (b"\xff\xd8", oversized):
            (self.base / "bad.jpg").write_bytes(data)
            with patch.object(wallpapers, "convert_to_png") as convert:
                with self.assertRaises(build.BuildError):
                    state.preview_build(limine_backend.BACKEND, cfg, set())
                convert.assert_not_called()
            with self.assertRaises(bundles.BundleError):
                bundles.export_bundle(cfg, self.base / "bad.zip")
            self.assertFalse((self.base / "bad.zip").exists())

    def test_reduced_preview_preserves_aspect_ratio(self):
        self.assertEqual(preview.fast_size(3840, 2160), (960, 540))
        self.assertEqual(preview.fast_size(1920, 1200), (960, 600))
        with patch.object(config, "MIN_H", 480):
            self.assertEqual(preview.fast_size(3840, 1080), (1707, 480))

    def test_blend_clips_edges_without_changing_alpha(self):
        rows = [bytearray([10, 20, 30, 40] * 3)]
        preview._fill(rows, -1, 0, 3, 1, (90, 100, 110), 3, 1, alpha=0.5)
        self.assertEqual(rows[0], bytes([50, 60, 70, 40] * 2 + [10, 20, 30, 40]))
        preview._over(rows, -1, 0, [bytes([240, 255, 150, 255] * 2)], 2, 1, 3, 1)
        self.assertEqual(rows[0], bytes([240, 255, 150, 40, 50, 60, 70, 40, 10, 20, 30, 40]))
        self.assertEqual(preview._fit_cells("Very long title", 7), "Very...")

    def test_binary_uploads_icons_inspect_id_and_refind_doctor(self):
        srv, state = studio.start_server(self.conf, port=0, root=str(self.root))
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close(), state.close(), thread.join(5)))
        port = srv.server_address[1]

        def req_raw(path, data=b"", headers=None, method="POST", status=200):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
            try:
                hdrs = {"X-Bootloom-Token": state.token}
                if headers:
                    hdrs.update(headers)
                conn.request(method, path, body=data, headers=hdrs)
                resp = conn.getresponse()
                raw = resp.read()
                self.assertEqual(resp.status, status, raw[:200])
                return json.loads(raw)
            finally:
                conn.close()

        # Raw binary wallpaper upload
        png_data = self.wall.read_bytes()
        up = req_raw("/api/upload-wallpaper", png_data, {
            "Content-Type": "application/octet-stream",
            "X-Bootloom-Filename": "fast.png",
        })
        self.assertEqual(up["path"], "walls/fast.png")
        self.assertEqual((up["width"], up["height"], up["format"]), (40, 24, "png"))
        self.assertEqual((self.base / up["path"]).read_bytes(), png_data)

        # Custom icon upload (raw binary) + validation + remove
        tiny = self.base / "ic.png"
        make_png(tiny, 32, 32, lambda *_: (100, 150, 200))
        ic_res = req_raw("/api/upload-icon", tiny.read_bytes(), {
            "Content-Type": "application/octet-stream",
            "X-Bootloom-Icon-Class": "ubuntu",
            "X-Bootloom-Filename": "ubuntu.png",
        })
        self.assertEqual((ic_res["cls"], ic_res["path"], ic_res["width"], ic_res["height"]),
                         ("ubuntu", "custom_icons/ubuntu.png", 32, 32))
        self.assertTrue(ic_res["thumb_b64"])
        req_raw("/api/upload-icon", tiny.read_bytes(), {
            "Content-Type": "application/octet-stream",
            "X-Bootloom-Icon-Class": "BAD/CLASS",
        }, status=400)
        req_raw("/api/remove-icon", json.dumps({"cls": "ubuntu"}).encode(),
                {"Content-Type": "application/json"})

        # Explicit keep timeout & default save cleanly
        keep_save = req_raw("/api/save", json.dumps({"config": {
            "bootloader": "grub", "timeout": None, "default_entry": "keep", "resolution": "480x270",
        }}).encode(), {"Content-Type": "application/json"})
        self.assertIn("timeout = keep", keep_save["conf_text"])
        self.assertIn("default_entry = keep", keep_save["conf_text"])

        # Bundle inspect_id reuse + overwrite user theme (refuse builtin)
        cfg = config.Config(base_dir=self.base, wallpaper="background.png", title="Test Pack")
        bpath = self.base / "demo.bootloom"
        bundles.export_bundle(cfg, bpath, {"name": "My Demo"})
        b64 = base64.b64encode(bpath.read_bytes()).decode()
        insp = req_raw("/api/bundles/inspect", json.dumps({"zip_b64": b64, "apply": False}).encode(),
                       {"Content-Type": "application/json"})
        self.assertTrue(insp["inspect_id"])
        self.assertFalse(insp["conflict"]["exists"])
        saved_lib = req_raw("/api/bundles/inspect", json.dumps({
            "inspect_id": insp["inspect_id"], "apply": True, "save_to_library": True, "name": "My Demo",
        }).encode(), {"Content-Type": "application/json"})
        self.assertTrue(any(t["slug"] == "my-demo" for t in saved_lib["themes"]))
        req_raw("/api/bundles/inspect", json.dumps({
            "inspect_id": insp["inspect_id"], "save_to_library": True, "name": "My Demo", "overwrite": False,
        }).encode(), {"Content-Type": "application/json"}, status=400)
        over = req_raw("/api/bundles/inspect", json.dumps({
            "inspect_id": insp["inspect_id"], "save_to_library": True, "name": "My Demo", "overwrite": True,
        }).encode(), {"Content-Type": "application/json"})
        self.assertTrue(over["conflict"]["exists"])
        req_raw("/api/bundles/inspect", json.dumps({
            "inspect_id": insp["inspect_id"], "save_to_library": True, "name": "sundial", "overwrite": True,
        }).encode(), {"Content-Type": "application/json"}, status=400)

        # rEFInd doctor checks every required asset cleanly (no leaked loop var bug)
        from bootloom.bootloaders import refind as ref_mod
        efir = self.root / "refind_root"
        esp = efir / "boot/efi"
        rcfg = esp / "EFI/refind/refind.conf"
        tdir = esp / "EFI/refind/themes/bootloom"
        (tdir / "icons").mkdir(parents=True)
        (efir / "etc/bootloom").mkdir(parents=True)
        (efir / "etc/bootloom/refind.json").write_text(json.dumps({
            "bootloader": "refind", "cfg_file": "/boot/efi/EFI/refind/refind.conf",
            "theme_dst": "/boot/efi/EFI/refind/themes/bootloom",
        }))
        rcfg.write_text("include themes/bootloom/theme.conf\n")
        (tdir / "theme.conf").write_text("# rEFInd theme\n")
        (tdir / "icons/os_linux.png").write_bytes(b"png")
        for fname in ("font.png", "selection_big.png", "selection_small.png"):
            (tdir / fname).write_bytes(b"png")
        mounts = efir / "proc/mounts"
        mounts.parent.mkdir(parents=True)
        mounts.write_text("/dev/vda1 /boot/efi vfat rw 0 0\n")
        logs = []
        ok = ref_mod.BACKEND.doctor(dict(root=str(efir), esp="/boot/efi"), log=logs.append)
        self.assertTrue(ok, "\n".join(logs))
        (tdir / "font.png").unlink()
        logs2 = []
        self.assertFalse(ref_mod.BACKEND.doctor(dict(root=str(efir), esp="/boot/efi"), log=logs2.append))
        self.assertTrue(any("font.png" in ln and "[!!]" in ln for ln in logs2), logs2)
