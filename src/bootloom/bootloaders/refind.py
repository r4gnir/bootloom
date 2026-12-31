"""rEFInd graphical UEFI boot manager backend."""
import json
import os
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace as NS

from .. import build as build_mod, colors, distro, draw, fonts, iconpacks, icons
from ..colors import hexs, mix
from ..pngio import PngError, read_png, resize_rgba_contain, write_png
from . import Capabilities, probe as detect_mod

# Map rEFInd expected icon filenames -> Bootloom glyph classes / synonyms
REFIND_ICON_MAP = {
    "os_linux": "linux",
    "os_ubuntu": "ubuntu",
    "os_debian": "debian",
    "os_linuxmint": "linuxmint",
    "os_arch": "arch",
    "os_manjaro": "manjaro",
    "os_fedora": "fedora",
    "os_centos": "centos",
    "os_opensuse": "opensuse",
    "os_gentoo": "gentoo",
    "os_void": "void",
    "os_alpine": "alpine",
    "os_nixos": "nixos",
    "os_cachyos": "cachyos",
    "os_endeavouros": "endeavouros",
    "os_kali": "kali",
    "os_elementary": "elementary",
    "os_popos": "popos",
    "os_zorin": "zorin",
    "os_freebsd": "freebsd",
    "os_win": "windows",
    "os_mac": "macos",
    "tool_memtest": "memtest86",
    "func_shutdown": "shutdown",
    "func_reset": "restart",
    "func_firmware": "efi",
    "func_about": "tool",
}

# Keep conventional rEFInd names such as os_win, plus distribution-specific keys.
for _os in sorted(iconpacks.OS_CLASSES):
    REFIND_ICON_MAP.setdefault("os_" + _os, _os)

MENUENTRY_RE = re.compile(r'^\s*menuentry\s+(?:"([^"]+)"|\'([^\']+)\'|(\S+))\s*\{', re.M)


def _guess_cls(title):
    low = title.lower()
    for pat, cls in (
        ("shutdown", "shutdown"), ("power off", "shutdown"), ("poweroff", "shutdown"),
        ("restart", "restart"), ("reboot", "restart"),
        ("firmware", "efi"), ("uefi", "efi"), ("bios", "efi"),
        ("windows", "windows"), ("mac", "macos"), ("darwin", "macos"),
        ("ubuntu", "ubuntu"), ("pop", "popos"), ("mint", "linuxmint"),
        ("arch", "arch"), ("endeavour", "endeavouros"), ("manjaro", "manjaro"),
        ("fedora", "fedora"), ("debian", "debian"), ("kali", "kali"),
        ("opensuse", "opensuse"), ("suse", "opensuse"), ("gentoo", "gentoo"),
        ("void", "void"), ("alpine", "alpine"), ("memtest", "memtest86"),
    ):
        if pat in low:
            return cls
    return "linux"


_ART_TILES = ("keycap", "slash", "ticket", "phosphor", "relic", "cursor", "reticle")


def tile_alpha(style, transparency=-1):
    """Preserve the exact original 8-bit alpha when following the highlight style."""
    if transparency != -1:
        return round(255 * (100 - transparency) / 100)
    if style in _ART_TILES:
        return 255
    return {"pill": 235, "filled": 225, "gradient": 225, "underline": 96, "glow": 68}.get(style, 34)


def _tile_interior(rows, size, border, alpha):
    """Keep the outline of shaped tiles visible, including the diagonal and cutout edges."""
    for y, original in enumerate(rows):
        row = bytearray(original)
        if border <= y < size - border:
            for x in range(border, size - border):
                i = x * 4 + 3
                if (original[i] and original[i - 4 * border] and original[i + 4 * border]
                        and rows[y - border][i] and rows[y + border][i]):
                    row[i] = alpha
        yield row


def _write_selection_tile(out_path, size, style, pal, compress_level=9, *, transparency=-1):
    bw = max(2, size // 32)
    alpha = tile_alpha(style, transparency)
    if style in _ART_TILES:
        # Reuse the row art at native tile height. Stretch the center behind the OS logo.
        r = size // 6
        caps = draw.styled_row(style, r, size, (*pal.panel, 255), (*pal.accent, 255), pal.text, True)
        rows = [row[:4*r] + row[4*r:4*r+4] * (size-2*r) + row[-4*r:] for row in caps]
        if len(rows) < size:
            rows.insert(size//2, rows[size//2])
        if alpha != 255:
            rows = _tile_interior(rows, size, bw, alpha)
    elif style == "pill":
        r = size // 4
        fill, border = (*pal.sel_fill, alpha), (*pal.accent, 255)
        rows = draw.rounded_rect(size, size, r, fill, border, bw)
    elif style in ("filled", "gradient"):
        r = max(8, size // 7)
        fill, border = (*pal.sel_fill, alpha), (*pal.accent, 255)
        rows = draw.rounded_rect(size, size, r, fill, border, bw)
    elif style == "underline":
        r = max(6, size // 8)
        rows = draw.rounded_rect(size, size, r, (*pal.panel, alpha), (*pal.panel, alpha), 0)
        bar_h = max(4, size // 16)
        rows = [bytearray(rw) for rw in rows]
        for y in range(size - bar_h, size):
            for x in range(max(4, r // 2), size - max(4, r // 2)):
                rows[y][x * 4:x * 4 + 4] = bytes((*pal.accent, 255))
        rows = [bytes(rw) for rw in rows]
    else:  # outline | glow | stripe | bracket
        r = max(8, size // 7)
        fill = (*pal.accent, alpha)
        border = (*pal.accent, 255)
        rows = draw.rounded_rect(size, size, r, fill, border, max(2, bw))
    write_png(out_path, size, size, rows, compress_level=compress_level)


def _theme_conf_text(cfg, pal, big_size, small_size, bg_name):
    if cfg.remember_last:
        def_sel = "+"
    elif cfg.default_entry.isdigit():
        def_sel = str(int(cfg.default_entry) + 1)
    else:
        def_sel = cfg.default_entry
    return (
        f"# rEFInd theme generated by bootloom (colors: {pal.name}, mode: {pal.mode}).\n"
        f"banner themes/bootloom/{bg_name}\n"
        f"banner_scale fillscreen\n"
        f"icons_dir themes/bootloom/icons\n"
        f"selection_big themes/bootloom/selection_big.png\n"
        f"selection_small themes/bootloom/selection_small.png\n"
        f"font themes/bootloom/font.png\n"
        f"big_icon_size {big_size}\n"
        f"small_icon_size {small_size}\n"
        + (f"timeout {cfg.timeout}\n" if cfg.write_timeout else "")
        + (f"default_selection {def_sel}\n" if cfg.write_default else "")
    )


class RefindBackend:
    id = "refind"
    name = "rEFInd"
    capabilities = Capabilities(
        id="refind",
        name="rEFInd",
        supports_wallpaper=True,
        supports_icons=True,
        supports_layouts=False,
        supports_fonts=True,
        supports_selection_art=True,
        supports_entry_hide=False,
        supports_entry_rename=False,
        supports_password=False,
        supports_limine_markers=False,
        requires_mkfont=False,
    )

    def resolve_paths(self, root="/", esp=None):
        esps = detect_mod.discover_esps(root=root)
        if esp:
            ep = detect_mod.root_path(root, esp) if str(esp).startswith("/") and os.path.abspath(root) != "/" else Path(esp)
            cands = [{"path": str(ep), "mountpoint": esp, "fstype": "vfat"}]
        else:
            cands = esps

        for e in cands:
            base = Path(e["path"])
            for rel in ("EFI/refind", "EFI/BOOT", "EFI/boot"):
                rdir = base / rel
                cfg_p = rdir / "refind.conf"
                if os.path.isfile(cfg_p):
                    r_abs = os.path.abspath(root or "/")
                    cfg_v = "/" + os.path.relpath(cfg_p, r_abs) if r_abs != "/" else str(cfg_p)
                    dst_v = "/" + os.path.relpath(rdir / "themes/bootloom", r_abs) if r_abs != "/" else str(rdir / "themes/bootloom")
                    return {
                        "esp": e["mountpoint"],
                        "esp_real": str(base),
                        "fstype": e.get("fstype", "vfat"),
                        "refind_dir": str(rdir),
                        "cfg_file": cfg_v,
                        "theme_dst": dst_v,
                    }

        # Fallback standard path even before refind.conf exists (helpful for dry-run UI previews)
        esp_mp = cands[0]["mountpoint"] if cands else "/boot/efi"
        fst = cands[0].get("fstype", "vfat") if cands else "vfat"
        return {
            "esp": esp_mp,
            "esp_real": str(detect_mod.root_path(root, esp_mp)),
            "fstype": fst,
            "refind_dir": str(detect_mod.root_path(root, f"{esp_mp}/EFI/refind")),
            "cfg_file": f"{esp_mp.rstrip('/')}/EFI/refind/refind.conf",
            "theme_dst": f"{esp_mp.rstrip('/')}/EFI/refind/themes/bootloom",
        }

    def list_entries(self, root="/", esp=None):
        paths = self.resolve_paths(root=root, esp=esp)
        cfg_real = detect_mod.root_path(root, paths["cfg_file"])
        out = []
        seen = set()
        if os.access(cfg_real, os.R_OK) and cfg_real.is_file():
            txt = cfg_real.read_text(encoding="utf-8", errors="replace")
            for m in MENUENTRY_RE.finditer(txt):
                title = next(g for g in m.groups() if g is not None).strip()
                if title and title not in seen:
                    seen.add(title)
                    out.append({"id": str(len(out)), "title": title, "cls": _guess_cls(title), "top_level": True})
        esp_p = Path(paths["esp_real"])
        efi_p = esp_p / "EFI"
        if not out and detect_mod.searchable(efi_p):
            for d in sorted(efi_p.iterdir()):
                if not d.is_dir() or d.name.lower() in ("boot", "tools", "refind"):
                    continue
                label = "Windows Boot Manager" if d.name.lower() == "microsoft" else d.name.capitalize()
                if label not in seen:
                    seen.add(label)
                    out.append({"id": str(len(out)), "title": label, "cls": _guess_cls(label), "top_level": True})
        if not out:
            for label, cls in (("Linux", "linux"), ("Ubuntu", "ubuntu"), ("Windows Boot Manager", "windows")):
                out.append({"id": str(len(out)), "title": label, "cls": cls, "top_level": True})
        return out

    def build(self, cfg, out, auto_res=(1920, 1080), log=print, want_rows=False, font_cache=None,
              compress_level=9, only_icons=None, root="/", esp=None):
        return build_mod.publish(out, lambda stage: self._render(
            cfg, stage, auto_res, log, want_rows, compress_level, only_icons, font_cache))

    def _render(self, cfg, out, auto_res, log, want_rows, compress_level, only_icons, font_cache):
        W, H = cfg.size(auto_res)
        u = min(W / 1920, H / 1080)
        big_size = max(48, min(192, int(round(128 * u))))
        small_size = max(24, min(72, int(round(48 * u))))
        wps = build_mod.collect_wallpapers(cfg, auto_res)
        wp = wps[0]
        log(f"[rEFInd 1/1] {wp.name}")
        zone = (0, int(H * 0.25), W, int(H * 0.85))
        bg_name, stats, bg_rows, warnings = build_mod.prepare_wallpaper(
            wp, W, H, out, zone, log, want_rows=want_rows, compress_level=compress_level, sample_from_zone=True,
        )

        backdrop_ext = stats.extremes()
        pal = colors.build_palette(
            cfg.colors, cfg.mode, cfg.accent or None, cfg.min_opacity / 100, stats,
            backdrop_extremes=backdrop_ext,
        )

        for tag, size in (("big", big_size), ("small", small_size)):
            _write_selection_tile(out / f"selection_{tag}.png", size + 16, cfg.selection, pal, compress_level,
                                  transparency=cfg.refind_tile_transparency)

        ico_dir = out / "icons"
        ico_dir.mkdir(parents=True, exist_ok=True)
        ico_style = "brand" if cfg.icon_style == "none" else cfg.icon_style
        pack_dir = None
        stems = {}
        if cfg.icon_pack:
            try:
                pack_dir = iconpacks.find_pack_dir(iconpacks.style_pack(cfg.icon_pack, ico_style), base_dir=cfg.base_dir)
                stems = {p.stem.lower(): p for p in sorted(pack_dir.glob("*.png"))}
            except iconpacks.IconPackError as e:
                raise build_mod.BuildError(str(e))
        # Also copy any native rEFInd volume/arrow icons if the pack ships them (vol_internal, vol_external, arrow_left/right)
        if pack_dir is not None:
            for extra_p in sorted(pack_dir.glob("*.png")):
                el = extra_p.stem.lower()
                if el.startswith(("vol_", "arrow_")):
                    try:
                        ew, eh, erows = read_png(extra_p)
                        tsz = min(small_size, 32) if el.startswith("vol_") else small_size
                        if ew != tsz or eh != tsz:
                            erows = resize_rgba_contain(ew, eh, erows, tsz, tsz)
                        write_png(ico_dir / extra_p.name, tsz, tsz, erows, compress_level=compress_level)
                    except PngError:
                        pass
        cache = {}
        for ref_name, cls in REFIND_ICON_MAP.items():
            if only_icons is not None and ref_name.startswith("os_") and cls not in only_icons:
                continue
            sz = small_size if ref_name.startswith(("func_", "tool_")) else big_size
            fn = icons.GLYPHS.get(cls, icons.g_terminal)
            if ref_name in cfg.icon_map or cls in cfg.icon_map:
                custom_spec = cfg.icon_map.get(ref_name) or cfg.icon_map.get(cls)
                src = Path(cfg.base_dir) / custom_spec if not custom_spec.startswith("/") else Path(custom_spec)
                if src.is_file():
                    (ico_dir / f"{ref_name}.png").write_bytes(src.read_bytes())
                    continue
            if pack_dir is not None:
                matched = iconpacks.logo_for(stems, ref_name) or iconpacks.logo_for(stems, cls)
                if matched is not None:
                    try:
                        prows = iconpacks.logo_pixels(matched, sz, trim=cfg.icon_pack in ("builtin", "auto"))
                        write_png(ico_dir / f"{ref_name}.png", sz, sz, prows, compress_level=compress_level)
                        continue
                    except PngError:
                        pass
            key = (fn, sz, ico_style, cls if ico_style in ("brand", "neon", "glass") else None)
            if key not in cache:
                cache[key] = icons.render(fn, ico_style, pal.text, pal.accent, pal.badge_text,
                                          size=sz, panel=pal.panel, icon_name=cls)
            write_png(ico_dir / f"{ref_name}.png", sz, sz, cache[key], compress_level=compress_level)

        pf2_obj = None
        if fonts.find_mkfont():
            try:
                reg, _ = fonts.resolve(cfg.font, cfg.base_dir)
                with tempfile.TemporaryDirectory() as tf:
                    pf_path = Path(tf) / "refind.pf2"
                    fonts.cached_pf2(reg, max(16, int(round(24 * cfg.font_scale * u))), pf_path, font_cache)
                    pf2_obj = fonts.PF2(pf_path)
            except fonts.FontError:
                pf2_obj = None
        # rEFInd has no separate text panel. Carry the solved backdrop in the
        # actual font cells when bare wallpaper cannot support the label ink.
        backing = None
        if min(colors.contrast(pal.text, bg) for bg in backdrop_ext) < colors.TARGET_TEXT:
            backing = (*pal.panel, round(255 * pal.alpha))
        cw, ch = fonts.write_refind_font_strip(
            out / "font.png", pal.text, pf2=pf2_obj,
            target_height=max(16, int(round(24 * cfg.font_scale * u))), compress_level=compress_level,
            backing=backing,
        )

        (out / "theme.conf").write_text(_theme_conf_text(cfg, pal, big_size, small_size, bg_name), encoding="utf-8")
        kept_rows = bg_rows if want_rows else None
        layout_meta = NS(
            kind="refind", x0=0, y0=0, pw=W, ph=H, shadow=0, u=u,
            big_size=big_size, small_size=small_size, font_cell=(cw, ch),
        )
        info = {
            "version": 2,
            "bootloader": "refind",
            "width": W,
            "height": H,
            "layout": "refind-grid",
            "panel_style": "banner",
            "tile_transparency": 100 - round(tile_alpha(cfg.selection, cfg.refind_tile_transparency) * 100 / 255),
            "progress_style": "text",
            "colors": cfg.colors,
            "fonts": {"strip": f"font.png ({cw}x{ch})"},
            "variants": [""],
            "wallpapers": [wp.name],
            "palette": [{
                "mode": pal.mode,
                "name": pal.name,
                "panel": hexs(pal.panel),
                "opacity": round(pal.alpha * 100),
                "text": hexs(pal.text),
                "accent": hexs(pal.accent),
                "contrasts": {k: round(v, 2) for k, v in pal.worst_case_contrasts(*backdrop_ext).items()},
            }],
        }
        (out / "build.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        return NS(
            bootloader="refind", out=out, W=W, H=H, layout=layout_meta,
            palettes=[pal], fonts=info["fonts"], variants=[""], wallpapers=[wp],
            warnings=warnings, rows=kept_rows, info=info, pf2={},
        )

    def preview(self, built, cfg, out_png, selected=0, scale=1.0, entries=None, compress_level=9):
        from .. import preview as preview_mod

        return preview_mod.render_refind(
            built, cfg, out_png, selected=selected, scale=scale, entries=entries, compress_level=compress_level,
        )

    def managed_block(self):
        from .. import installer

        return "\n".join([installer.BEGIN, "include themes/bootloom/theme.conf", installer.END]) + "\n"

    def dry_run_plan(self, cfg, root="/", esp=None):
        paths = self.resolve_paths(root=root, esp=esp)
        blk = self.managed_block()
        return {
            "bootloader": self.id,
            "name": self.name,
            "config_file": paths["cfg_file"],
            "config_block": blk,
            "theme_dir": paths["theme_dst"],
            "script_path": "",
            "checks": [
                ("Adds", "rEFInd banner wallpaper, selection_big/small.png, icons/, and font.png strip", paths["theme_dst"]),
                ("Adds", "Bounded include block at end of refind.conf (leaves user lines untouched)", paths["cfg_file"]),
                ("Info", f"ESP filesystem detected: {paths['fstype']} (writes skip Unix chown on vfat)", paths["esp"]),
            ],
        }

    def install(self, cfg, opts=None, log=print, ask=True):
        from .. import installer

        opts = dict(opts or {})
        root = opts.get("root", "/")
        esp = opts.get("esp")
        dry = bool(opts.get("dry_run"))
        priv = installer.Priv(root, dry=dry, log=log)
        paths = self.resolve_paths(root=root, esp=esp)
        cfg_file = paths["cfg_file"]
        if not dry and not priv.exists(cfg_file):
            raise installer.InstallError(f"rEFInd config not found at {cfg_file}")
        cur_raw = installer.read_efi_config(priv, self.id, paths)
        installer.confirm_timeout(cfg, opts, ask, log)

        with tempfile.TemporaryDirectory() as tmp:
            built = self.build(cfg, Path(tmp) / "theme", log=log, root=root, esp=esp)
            installer.check_target(priv, self.id, cfg_file, opts)
            log("\nInstalling rEFInd theme ...")
            with priv.transaction(self.id, installer.efi_targets(self.id, paths)):
                priv.copytree(built.out, paths["theme_dst"])
                cur = cur_raw.decode("utf-8") if cur_raw is not None else ""
                had_backup = priv.exists(f"{cfg_file}.bak-bootloom")
                if cur_raw is not None and not had_backup and not dry:
                    priv.write(f"{cfg_file}.bak-bootloom", cur_raw, priv.file_mode(cfg_file))
                new_txt = installer.with_block(cur, self.managed_block())
                priv.write(cfg_file, new_txt, priv.file_mode(cfg_file))
                priv.write(
                    installer.state_path(self.id),
                    json.dumps({
                        "version": 2,
                        "bootloader": "refind",
                        "cfg_file": cfg_file,
                        "theme_dst": paths["theme_dst"],
                        "had_backup": True,
                    }, indent=2) + "\n",
                    0o644,
                )
                installer.retire_legacy_state(priv, self.id)
            return built

    def apply(self, cfg, opts=None, log=print):
        return self.install(cfg, opts=opts, log=log, ask=False)

    def uninstall(self, opts=None, log=print):
        from .. import installer

        opts = dict(opts or {})
        root = opts.get("root", "/")
        esp = opts.get("esp")
        priv = installer.Priv(root, dry=bool(opts.get("dry_run")), log=log)
        paths = self.resolve_paths(root=root, esp=esp)
        cur_raw = installer.read_efi_config(priv, self.id, paths, required=True)
        cfg_file, theme_dst = paths["cfg_file"], paths["theme_dst"]
        installer.check_target(priv, self.id, cfg_file, opts)

        log("\nRemoving Bootloom rEFInd theme ...")
        with priv.transaction(self.id, installer.efi_targets(self.id, paths)):
            if cur_raw is not None:
                cleaned = installer.without_block(cur_raw.decode("utf-8"))
                priv.write(cfg_file, cleaned, priv.file_mode(cfg_file))
            priv.remove(theme_dst, tree=True)
            priv.remove(installer.state_path(self.id))
            installer.retire_legacy_state(priv, self.id)

    def doctor(self, opts=None, log=print):
        from .. import installer

        opts = dict(opts or {})
        root = opts.get("root", "/")
        esp = opts.get("esp")
        paths = self.resolve_paths(root=root, esp=esp)
        cfg_real = detect_mod.root_path(root, paths["cfg_file"])
        theme_real = detect_mod.root_path(root, paths["theme_dst"])
        items = []

        try:
            cfg_exists = cfg_real.is_file()
            items.append(("rEFInd config", cfg_exists, paths["cfg_file"], True))
        except PermissionError:
            cfg_exists = False
            items.append(("rEFInd config", False, f"{paths['cfg_file']} (permission denied; run with sudo)", True))

        items.append(("ESP filesystem", True, f"{paths['esp']} ({paths['fstype']})", True))

        txt = ""
        has_include = False
        if cfg_exists:
            try:
                txt = cfg_real.read_text(encoding="utf-8", errors="replace")
                has_include = "include themes/bootloom/theme.conf" in txt
                items.append(("Include block", has_include, paths["cfg_file"], True))
            except PermissionError:
                items.append(("Include block", False, f"{paths['cfg_file']} (permission denied; run with sudo)", True))

        state = None
        try:
            priv = installer.Priv(root, dry=True, log=lambda *_: None)
            state = installer.load_state(priv, self.id)
            if priv.unknown:
                items.append(("Bootloom state", False, "Protected /etc/bootloom; run with sudo", True))
            else:
                items.append(("Bootloom state", state is not None, installer.state_path(self.id), has_include))
        except (installer.InstallError, PermissionError) as exc:
            items.append(("Bootloom state", False, str(exc), True))

        require_assets = bool(has_include or state)
        try:
            theme_ok = (theme_real / "theme.conf").is_file()
            items.append(("Theme folder", theme_ok, paths["theme_dst"], require_assets))
            if require_assets or theme_ok:
                for asset in ("font.png", "selection_big.png", "selection_small.png"):
                    p = theme_real / asset
                    items.append((f"Asset {asset}", p.is_file() and p.stat().st_size > 0, str(paths["theme_dst"]) + "/" + asset, require_assets))
                ico_dir = theme_real / "icons"
                has_icons = ico_dir.is_dir() and any(ico_dir.glob("*.png"))
                items.append(("Theme icons", has_icons, paths["theme_dst"] + "/icons", require_assets))
        except PermissionError:
            items.append(("Theme folder", False, f"{paths['theme_dst']} (permission denied; run with sudo)", True))

        for label, ok, detail, required in items:
            tag = "ok" if ok else ("!!" if required else "--")
            log(f"  [{tag}] {label:22s} {detail}")
        return all(ok for _, ok, _, required in items if required)


BACKEND = RefindBackend()
