"""Local Browser Studio: stdlib HTTP server + single-page visual customizer for bootloom."""
import base64
from dataclasses import asdict, replace
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import tempfile
import threading
import urllib.parse
import webbrowser

from . import (__version__, artwork, bootloaders, build, bundles, colors, config, cp437, distro, draw, fonts,
               github, grub_guard, grub_recovery, iconpacks, icons, installer, layouts, pngio, presets, preview,
               qemu_preview, scenes, wallpapers)
from .bootloaders import limine as limine_mod
from .bootloaders import refind as refind_mod

UI_PATH = Path(__file__).resolve().parent / "studio_ui.html"


@lru_cache(maxsize=128)
def _design_sample(kind, key):
    """Fixed catalog samples. No local files, font compiler or bootloader detection needed."""
    if kind == "wallpaper":
        try:
            return artwork.thumbnail_bytes(key)
        except (build.BuildError, OSError) as exc:
            raise ValueError("unknown wallpaper sample") from exc
    with tempfile.TemporaryDirectory(prefix="bootloom-sample-") as tmp:
        folder = Path(tmp)
        path = folder / "sample.png"
        if kind == "selection" and key in config.SELECTIONS:
            pal = colors.build_palette("orbit-dark")
            draw.write_selection(folder, key, 12, (*pal.accent, 255), (*pal.sel_fill, 255),
                                 2, 5, (*pal.panel, 255), text=pal.text, height=48)
            rows = preview._nine(folder, "select", 200, 48)
            pngio.write_png(path, 200, 48, rows)
        elif kind == "frame" and key in presets.FRAMED_PACKS:
            # A small layout diagram over the neutral canvas. The main preview
            # is responsible for the complete PF2 labels, icons and countdown.
            cfg = presets.apply_pack(config.Config(), key)
            pal = colors.build_palette(cfg.colors, min_opacity=cfg.min_opacity/100)
            geom = layouts.compute(cfg, 960, 540)
            rows = scenes.solid()
            panel = build._panel_rows(cfg, geom, pal)
            preview._over(rows, geom.x0, geom.y0, panel, geom.pw, geom.ph, 960, 540)
            x, y = geom.x0 + geom.menu.x, geom.y0 + geom.menu.y
            w = geom.menu.w - geom.scroll_w - geom.item.pad
            h = geom.item.h + 2*geom.item.pad
            build.write_row_art(folder, cfg, geom, pal, compress_level=1)
            focus = preview._nine(folder, "select", w, h)
            idle = preview._nine(folder, "item", w, h) if geom.menu.use_cards else None
            title = geom.title
            tx = (geom.pw-150)//2 if title.align == "center" else title.x
            preview._fill(rows, geom.x0+tx, geom.y0+title.y+8, 150, 9, pal.accent, 960, 540)
            for i in range(min(6, geom.menu.rows)):
                left, top = x + geom.item.pad, y + geom.item.pad + i*geom.item.pitch
                color = pal.text
                if i == 1:
                    preview._over(rows, left, top, focus, w, h, 960, 540)
                    color = colors.selection_ink(cfg.selection, pal)
                elif idle:
                    preview._over(rows, left, top, idle, w, h, 960, 540)
                preview._fill(rows, left+geom.item.pad+8, top+h//2-2, 82+33*(i%3), 5, color, 960, 540)
            pngio.write_png(path, 320, 180,
                            [b"".join(row[j:j+4] for j in range(0, len(row), 12)) for row in rows[::3]])
        else:
            raise ValueError("unknown design sample")
        return path.read_bytes()


def _themes_payload(state):
    flags = "" if state.conf_path == Path("theme.conf") else " --conf " + shlex.quote(str(state.conf_path))
    return [
        dict(
            slug=t["slug"], name=t["name"], author=t["author"], version=t["version"],
            description=t["description"], license=t["license"], layout=t["layout"],
            panel_style=t.get("panel_style", "auto"), selection=t.get("selection", "filled"),
            colors=t["colors"], mode=t["mode"], icon_pack=t["icon_pack"],
            icon_style=t["icon_style"], font=t["font"], bootloader=t["bootloader"],
            swatches=dict(t.get("swatches") or {}), tags=list(t.get("tags") or []),
            builtin=bool(t.get("builtin", False)), modified=t.get("modified", 0),
            has_preview=bool(t.get("has_preview")), preview_opacity=t.get("preview_opacity"),
            install_command=(f"./bootloom theme install {t['slug']}{flags}"
                             if t["builtin"] and t["bootloader"] == "grub" and str(state.root) == "/" else ""),
            github_command=(github.install_command(t["slug"])
                            if t["builtin"] and t["bootloader"] == "grub" and str(state.root) == "/" else ""),
        )
        for t in bundles.list_local_themes(state.base_dir)
    ]


def _render_cover_png_bytes(cfg, state):
    """Best-effort compact PNG cover for exported/saved themes (never fails export if wallpaper is missing)."""
    try:
        tw, th = cfg.size(state.auto_res)
        pw, ph = preview.fast_size(tw, th)
        cov_cfg = replace(cfg, resolution=f"{pw}x{ph}")
        backend, _ = bootloaders.resolve_backend(cov_cfg, root=state.root, fallback_when_none="grub",
                                                 preview=True)
        samples = preview.REFIND_SAMPLE if backend.id == "refind" else preview.SAMPLE
        with state.lock, tempfile.TemporaryDirectory(prefix="bootloom-cover-") as tmp:
            res = state.preview_build(backend, cov_cfg, {cls for _, cls in samples})
            out_p = Path(tmp) / "cover.png"
            preview.render(res, cov_cfg, out_p, scale=min(1.0, 640 / max(1, res.W)), compress_level=6)
            return out_p.read_bytes()
    except Exception:
        return None


def _icon_packs_payload(base_dir):
    order = {"builtin": 99}
    items = list(iconpacks.available(base_dir=base_dir).values())
    items.sort(key=lambda x: (order.get(x["key"], 0), x["category"], x["label"].lower()))
    return [
        dict(
            key=v["key"], label=v["label"], category=v["category"], license=v["license"],
            repo=v["repo"], icon_count=v["icon_count"], native_px=v["native_px"],
            notes=v["notes"], source=v["source"], light_bg=bool(v.get("light_bg", False)),
        )
        for v in items
    ]


def _cfg_to_dict(cfg):
    d = asdict(cfg)
    d.pop("explicit_boot", None)
    d["base_dir"] = str(cfg.base_dir)
    return d


def _dict_to_cfg(data, base_dir):
    if not isinstance(data, dict):
        raise config.ConfigError("Expected a configuration object.")
    cfg = config.Config(base_dir=Path(base_dir))
    for k in config.THEME_KEYS + config.BOOT_KEYS + config.SECURITY_KEYS:
        if k not in data:
            continue
        val = data[k]
        if k in ("blur_radius", "panel_shadow", "min_opacity", "refind_tile_transparency",
                 "panel_radius", "panel_border", "timeout"):
            if type(val) is not int and not (isinstance(val, str) and val.isdecimal()):
                raise config.ConfigError(f"{k} must be a whole number.")
            val = int(val)
        elif k == "font_scale":
            if type(val) not in (int, float, str):
                raise config.ConfigError("font_scale must be a number.")
            val = float(val)
        elif k in ("dividers", "progress_bar", "enable_os_prober", "remember_last", "flatten_submenus", "hide_recovery"):
            if not isinstance(val, bool):
                raise config.ConfigError(f"{k} must be true or false.")
        else:
            val = str(val)
        setattr(cfg, k, val)
    for section in ("names", "hide_entries"):
        values = data.get(section, {})
        if not isinstance(values, dict):
            raise config.ConfigError(f"Invalid {section} rules.")
        for prefix, value in values.items():
            key = prefix.strip()
            # A rule must survive a round trip through the INI parser.
            if (not key or key[0] in "#;[" or ":" in key or "=" in key
                    or key in getattr(cfg, section)):
                raise config.ConfigError("Use a unique entry prefix without INI delimiters.")
            if section == "names":
                if not isinstance(value, str) or not value.strip():
                    raise config.ConfigError("Enter a display name or remove the rename rule.")
                cfg.names[key] = value.strip()
            elif isinstance(value, bool):
                cfg.hide_entries[key] = value
            else:
                raise config.ConfigError("Hide must be true or false.")
    if isinstance(data.get("icon_map"), dict):
        cfg.icon_map = {str(k).strip().lower(): str(v).strip() for k, v in data["icon_map"].items() if str(k).strip()}
    if isinstance(data.get("limine_badges"), dict):
        cfg.limine_badges = {str(k).strip().lower(): str(v).strip() for k, v in data["limine_badges"].items() if str(k).strip()}
    return cfg.validate()


def _matches_entry(title, prefix):
    return title == prefix or title.startswith((prefix + " (", prefix + ","))


def _clipped_title(cfg, entries, built):
    """Identify the first visible title likely to be cut off at the target resolution."""
    left, right = preview.grub_text_bounds(built.layout)
    font = built.pf2["main"]
    hidden = installer.active_hide_list(cfg)
    keys = sorted(cfg.names, key=len, reverse=True)
    for entry in entries:
        title = entry["title"]
        if any(_matches_entry(title, prefix) for prefix in hidden):
            continue
        # Match the patcher's longest bounded prefix, preserving disk/version suffixes.
        for key in keys:
            if cfg.names[key] != key and _matches_entry(title, cfg.names[key]):
                break
            if _matches_entry(title, key):
                title = cfg.names[key] + title[len(key):]
                break
        if font.width(title) > right - left:
            return title
    return ""


def _check_entry_rules(cfg, entries):
    """Catch known GRUB conflicts before saving. Regeneration checks the final menu."""
    top = [entry for entry in entries if entry["top_level"]]
    hidden = installer.active_hide_list(cfg)
    default = cfg.default_entry.strip().split(">")[0]

    def removed(title):
        return any(_matches_entry(title, prefix) for prefix in hidden)

    if (cfg.remember_last or default == "saved") and (hidden or cfg.names):
        raise config.ConfigError("Choose a fixed GRUB default before hiding or renaming entries.")
    if default.isdigit():
        index = int(default)
        if any(removed(item["title"]) for item in top[:index + 1]):
            raise config.ConfigError("Hiding this entry would remove or shift the numeric GRUB default.")
    else:
        if removed(default):
            raise config.ConfigError("Cannot hide the default entry. Choose another default first.")
        if any(_matches_entry(default, key) and key != value for key, value in cfg.names.items()):
            raise config.ConfigError("Choose a stable ID or index before renaming the default entry.")
        if any(_matches_entry(default, value) and key != value for key, value in cfg.names.items()):
            raise config.ConfigError("A rename could duplicate the default title. Choose a unique name.")
    if ">" not in cfg.default_entry and cfg.write_default and not cfg.remember_last:
        candidates = (top[int(default):int(default) + 1] if default.isdigit()
                      else [e for e in top if e["title"] == default])
        if len(candidates) > 1 or any(e["kind"] != "menuentry" for e in candidates):
            raise config.ConfigError("Choose one bootable entry, not a submenu or duplicate title.")
    if top and all(removed(e["title"]) for e in top):
        raise config.ConfigError("Keep at least one bootable entry visible.")


def _list_local_wallpapers(base_dir):
    out = []
    base = Path(base_dir)
    for p in sorted(base.iterdir()):
        if p.is_file() and p.suffix.lower() in build.IMAGE_EXT and p.name != "preview.png":
            out.append(p.name)
    for sub in ("walls", "wallpapers"):
        d = base / sub
        if d.is_dir():
            out.append(sub)
            for p in sorted(d.iterdir()):
                if p.is_file() and p.suffix.lower() in build.IMAGE_EXT:
                    out.append(f"{sub}/{p.name}")
                elif sub == "walls" and bundles.IMPORTED_WALL_DIR_RE.fullmatch(p.name) and p.is_dir():
                    out.append(p.relative_to(base).as_posix())
                    out.extend(
                        image.relative_to(base).as_posix() for image in sorted(p.iterdir())
                        if image.is_file() and image.suffix.lower() in build.IMAGE_EXT
                    )
    return out


def _root_path(root, p):
    r = os.path.abspath(root or "/")
    return Path(os.path.join(r, p.lstrip("/"))) if r != "/" else Path(p)


def _read_public_bytes(path_obj):
    try:
        return path_obj.read_bytes()
    except OSError:
        return None


def _unprivileged_health_checks(root="/", bootloader_pref="auto"):
    """Run read-only boot health diagnostics without invoking sudo or reading secrets."""
    checks = []

    def add(status, title, detail, fix=""):
        checks.append(dict(status=status, title=title, detail=detail, fix=fix))

    report = bootloaders.detect(root=root)
    active = report.active
    pref = (bootloader_pref or "auto").strip().lower()
    if pref != "auto" and pref in bootloaders.SUPPORTED_LOADERS:
        target_id = pref
    elif active and active.supported:
        target_id = active.id
    elif active and not active.supported:
        target_id = active.id
    else:
        target_id = "grub"

    if report.ambiguity:
        add("fail", "Ambiguous bootloader", report.message, "Preview only.")
    elif active and pref != "auto" and target_id != active.id:
        add("fail", "Bootloader mismatch",
            f"Detected {active.name}, requested {bootloaders.LOADER_NAMES[target_id]}. Preview only.",
            "Select Auto and check the active bootloader before installing.")
    elif active is None:
        add("info", "No active bootloader detected",
            "Preview only. Installation requires a detected bootloader.")
    elif not active.supported and pref == "auto":
        add("fail", f"Detected {active.name} — {bootloaders.UNSUPPORTED_REASON}",
            "; ".join(active.evidence[:2]) or "Only modern graphical bootloaders (GRUB2, rEFInd, Limine v8+) are supported.",
            "No customization will be applied to unsupported bootloaders.")
    else:
        ev = "; ".join(active.evidence[:2]) or "Detected on disk"
        add("pass", f"Active bootloader: {active.name} ({active.confidence})", ev)

    fam, os_name = distro.detect(distro.read_os_release(root))
    fam_key = fam if fam in distro.FAMILIES else "generic"
    F = distro.FAMILIES[fam_key]
    tested_note = "Debian/Ubuntu family exercised against real GRUB" if fam_key == "debian" else f"Supported family: {F['label']}"
    add("pass" if fam else "warn", os_name or "Unknown Linux",
        f"{tested_note}.",
        "" if fam else "Use generic paths or verify your distro documentation.")

    is_uefi = report.firmware == "uefi"
    boot_mode = "UEFI" if is_uefi else "BIOS / Legacy"
    add("pass", f"Boot firmware: {boot_mode}",
        "UEFI boot detected." if is_uefi else "Legacy BIOS boot detected.")

    sb = bootloaders.detect_mod.secure_boot(root)
    if target_id == "limine" and sb in ("on", "unknown"):
        add("fail", "Limine configuration protected",
            "Secure Boot is on or unreadable. Changing limine.conf can invalidate an enrolled checksum. "
            "You can save and preview a design, but Bootloom cannot re-enroll or sign Limine.")
    elif sb == "on":
        detail = ("Verify that rEFInd, its EFI drivers and the selected kernel or boot manager are trusted."
                  if target_id == "refind" else
                  "Use your distribution’s signed boot chain. GRUB may restrict external modules.")
        add("warn", "Secure Boot is on", detail + " Bootloom does not sign boot files.")
    elif sb == "off":
        add("info", "Secure Boot is off", "Firmware signature enforcement is inactive.")
    elif sb == "unsupported":
        add("info", "No Secure Boot variable", "Firmware exposes boot entries without a Secure Boot state.")
    else:
        add("unknown", "Secure Boot state unreadable", "Bootloom Studio stays unprivileged and could not read EFI variables.")

    mkfont_ok = fonts.find_mkfont() is not None
    backends = bootloaders.get_backends()
    target_backend = backends.get(target_id)
    req_mkfont = bool(target_backend and target_backend.capabilities.requires_mkfont)
    if req_mkfont:
        add("pass" if mkfont_ok else "fail",
            "grub-mkfont is available" if mkfont_ok else "grub-mkfont not found",
            "Font compilation works locally." if mkfont_ok else "GRUB2 theme fonts cannot be compiled without grub-mkfont.",
            "" if mkfont_ok else F["hint"])
    else:
        add("pass" if mkfont_ok else "info",
            "Pure-Python bitmap font ready",
            "Active bootloader does not depend on grub-mkfont.")

    mounts_p = _root_path(root, "/proc/mounts")
    cfg_target = distro.resolve_cfg(fam_key, root=root if os.path.abspath(root) != "/" else "/")
    theme_dir_display = f"{F['themes']}/{installer.NAME}"
    fs, dev, mp = distro.boot_filesystem(os.path.dirname(cfg_target), mounts_file=str(mounts_p))
    installed = False
    lock_present = False
    pending = _root_path(root, installer.JOURNAL).exists()
    recovery = False
    if pending:
        add("fail", "Interrupted Bootloom operation", installer.PENDING)

    if target_id == "refind":
        rp = backends["refind"].resolve_paths(root=root)
        cfg_target = rp["cfg_file"]
        theme_dir_display = rp["theme_dst"]
        fs = rp["fstype"] or fs
        mp = rp["esp"] or mp
        rcfg_raw = _read_public_bytes(_root_path(root, rp["cfg_file"]))
        rcfg_txt = rcfg_raw.decode("utf-8", "replace") if rcfg_raw is not None else ""
        installed = "include themes/bootloom/theme.conf" in rcfg_txt
        add("pass" if rcfg_raw is not None else "unknown",
            f"rEFInd config: {rp['cfg_file']}",
            f"ESP filesystem {rp['fstype']} (safe vfat copies skip Unix chown)." if rcfg_raw is not None
            else "Cannot read refind.conf at the detected path.")
        add("unknown" if rcfg_raw is None else "pass" if installed else "info",
            "rEFInd configuration unavailable" if rcfg_raw is None else
            "rEFInd includes Bootloom theme" if installed else "Bootloom include not yet added to refind.conf",
            "Changes stay in theme.conf until you run the install command.")
    elif target_id == "limine":
        lp = backends["limine"].resolve_paths(root=root)
        cfg_target = lp["cfg_file"]
        theme_dir_display = lp["theme_dst"]
        fs = lp["fstype"] or fs
        mp = lp["mountpoint"] or mp
        lcfg_raw = _read_public_bytes(_root_path(root, lp["cfg_file"]))
        lcfg_txt = lcfg_raw.decode("utf-8", "replace") if lcfg_raw is not None else ""
        installed = installer.BEGIN in lcfg_txt
        add("pass" if lcfg_raw is not None else "unknown",
            f"Limine config: {lp['cfg_file']}",
            f"Storage filesystem {lp['fstype']}. CP437 8x16 font.bin is generated offline."
            if lcfg_raw is not None else "Cannot read limine.conf at the detected path.")
        add("unknown" if lcfg_raw is None else "pass" if installed else "info",
            "Limine configuration unavailable" if lcfg_raw is None else
            "Limine theme header installed" if installed else "Limine theme block not yet installed",
            "Safe managed block sits above the first /Entry stanza.")
    elif target_id == "grub":
        try:
            inspection = installer.Priv(root, dry=True, log=lambda *_: None)
            for problem in grub_guard.conflicts(inspection):
                add("fail", "GRUB installation blocked", problem)
            recovery = grub_recovery.available(inspection) and not pending
        except (installer.InstallError, OSError) as error:
            add("fail", "Cannot check GRUB settings", str(error))
        default_p = _root_path(root, installer.DEFAULT_GRUB)
        default_raw = _read_public_bytes(default_p)
        default_txt = default_raw.decode("utf-8", "replace") if default_raw is not None else ""
        installed = installer.BEGIN in default_txt
        add("unknown" if default_raw is None else "pass" if installed else "info",
            f"{installer.DEFAULT_GRUB} unavailable" if default_raw is None else
            f"{installer.DEFAULT_GRUB} has Bootloom managed block" if installed else "Bootloom managed block not yet installed",
            "Bootloom settings are present alongside your existing settings." if installed
            else "Changes stay in theme.conf until you run the install command.",
            "" if installed else "Check the target and review the dry run before installing.")

        unwritable = distro.is_unwritable_grubenv_fs(fs, dev or "")
        if unwritable:
            add("warn", f"Boot filesystem is {fs} ({mp or '/boot'})",
                "remember_last (GRUB_SAVEDEFAULT) stays disabled to prevent GRUB's sparse-file error.",
                "Keep remember_last = false in Boot settings.")
        elif fs:
            add("pass", f"Boot filesystem is {fs} ({mp or '/boot'})",
                "No known filesystem restriction on saved entries detected.")
        else:
            add("unknown", "Boot filesystem unknown", "Verify the filesystem before enabling remember_last.")
        checker = distro.find_command(["grub-script-check", "grub2-script-check"])
        add("pass" if checker else "fail", "GRUB configuration validator",
            checker or "Install the GRUB script checker before regenerating your menu.")

        tdir = _root_path(root, f"{F['themes']}/{installer.NAME}")
        if os.path.isfile(tdir / "theme.txt"):
            add("pass", f"Theme files present in {F['themes']}/{installer.NAME}",
                "Compiled theme assets exist on disk.")
            txt = _read_public_bytes(tdir / "theme.txt")
            if txt is not None:
                txt_s = txt.decode("utf-8", "replace")
                order = re.findall(r"^\+\s*(\w+)", txt_s, re.M)
                if order and order[-1] == "image":
                    add("pass", "Panel paint order verified", "panel.png is listed last so it draws beneath menu items.")
                else:
                    add("warn", "Panel paint order unexpected", "Re-run install to ensure panel.png is last in theme.txt.")
        else:
            add("info", "Theme directory not yet installed", f"Target install path: {F['themes']}/{installer.NAME}.")

        cfg_p = _root_path(root, cfg_target)
        cfg_raw = _read_public_bytes(cfg_p)
        if cfg_raw is not None:
            cfg_txt = cfg_raw.decode("utf-8", "replace")
            has_theme = "bootloom/theme.txt" in cfg_txt
            if installed:
                problem = grub_guard.menu_problem(cfg_txt)
                if problem:
                    # This is the old menu. A clean regeneration can fix it
                    # after the conflicting generator has been disabled.
                    add("warn", "Check the installed GRUB menu", problem)
            add("pass" if has_theme else "info",
                "grub.cfg references Bootloom theme" if has_theme else "grub.cfg does not reference Bootloom yet",
                f"Checked {cfg_target}.")
        else:
            add("unknown", f"Cannot inspect {cfg_target}",
                "This file is missing or inaccessible to Studio.")

        lock_file = _root_path(root, installer.SCRIPT_PASS)
        try:
            lock_file.stat()
            lock_present = True
            add("pass", "Password protection enabled", "Bootloom found the GRUB password script.")
        except FileNotFoundError:
            add("off", "No Bootloom password script",
                "Other GRUB password settings may still be active.")
        except OSError:
            lock_present = None
            add("unknown", "Password status unavailable", "Studio cannot inspect the protected GRUB directory.")

    try:
        probe = installer.Priv(root, dry=True, log=lambda *_: None)
        st_data = installer.load_state(probe, target_id)
        if probe.unknown:
            add("unknown", "Installation record inaccessible", "Check the previous installation before making changes.")
    except installer.InstallError as error:
        st_data = None
        add("warn", "Unknown installation state", str(error))

    counts = {k: sum(1 for c in checks if c["status"] == k) for k in ("pass", "warn", "fail", "info", "unknown")}
    ok = counts["fail"] == 0
    report_lines = [
        f"bootloom      {__version__}",
        f"distro        {os_name or 'unknown'} ({fam_key})",
        f"bootloader    {active.name if active else 'none detected'} ({'supported' if (not active or active.supported) else 'unsupported'})",
        f"boot_mode     {boot_mode}",
        f"secure_boot   {sb}",
        f"boot_fs       {fs or 'unknown'}",
        f"checks        {counts['pass']} pass, {counts['warn']} heads-up, {counts['fail']} fail",
    ]
    recovery = recovery and str(root) == "/" and installed
    return dict(
        ok=ok,
        checks=checks,
        report_text="\n".join(report_lines),
        distro=dict(family=fam_key, name=os_name or "Linux", label=F["label"], cfg_path=cfg_target, theme_dir=theme_dir_display),
        detection=report.to_dict(),
        active_bootloader=target_id,
        bootloader_supported=bool(not report.ambiguity and (active is None or active.supported)),
        boot_mode=boot_mode,
        secure_boot=sb,
        grub_mkfont=mkfont_ok,
        installed=installed,
        lock_enabled=lock_present,
        restore_available=recovery if target_id == "grub" else bool(st_data and st_data.get("had_backup")),
        recovery_command=grub_recovery.PREVIEW if recovery else "",
        pending=pending,
        fixture_root=str(root) != "/",
    )


class StudioState:
    """Thread-safe shared Studio state with preview asset dir and CSRF token."""

    def __init__(self, conf_path, base_dir, root="/"):
        self.conf_path = Path(conf_path)
        self.base_dir = Path(base_dir).resolve()
        self.root = root or "/"
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()
        self.auto_res = (distro.detect_resolution() if str(self.root) == "/" else None) or (1920, 1080)
        self._cache_dir = tempfile.TemporaryDirectory(prefix="bootloom-studio-cache-")
        self._bg_cache = {}
        self._font_cache = {}
        self._preview_dir = None
        self._last_build = None

    def _discard_build(self):
        self._last_build = None
        if self._preview_dir is not None:
            self._preview_dir.cleanup()
            self._preview_dir = None

    def close(self):
        with self.lock:
            self._discard_build()
            self._bg_cache.clear()
            self._font_cache.clear()
            self._cache_dir.cleanup()

    def cached_wallpaper(self, wp, key, pw, ph, stretch=False):
        """Keep at most three generated PNGs. Never evict or rewrite the source."""
        if key in self._bg_cache:
            path = self._bg_cache.pop(key)
            self._bg_cache[key] = path
            return path
        cache = Path(self._cache_dir.name)
        if wp.suffix.lower() == ".png" and pngio.png_size(wp) == (pw, ph):
            return wp
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            src = wp
            if wp.suffix.lower() != ".png":
                build.jpeg_size(wp)
                src = wallpapers.convert_to_png(wp, Path(tmp) / "converted.png")
                if src is None:
                    return None
            w, h, rows = pngio.iter_png_rows(src)
            dst = cache / (secrets.token_hex(16) + ".png")
            if src != wp and (w, h) == (pw, ph):
                src.replace(dst)
            else:
                scaled = pngio.iter_resize_cover(w, h, rows, pw, ph, stretch=stretch)
                pngio.write_png(dst, pw, ph, scaled, compress_level=1)
        if len(self._bg_cache) >= 3:
            self._bg_cache.pop(next(iter(self._bg_cache))).unlink(missing_ok=True)
        self._bg_cache[key] = dst
        return dst

    def preview_build(self, backend, cfg, sample_icons):
        """Under the Studio lock, reuse one build for selection-only changes."""
        pw, ph = cfg.size(self.auto_res)
        wp = build.collect_wallpapers(cfg, self.auto_res)[0].absolute()
        st = wp.stat()
        is_jpeg = wp.suffix.lower() != ".png"
        stretch = is_jpeg and backend.id == "limine"
        bg_key = (wp, st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns, pw, ph, stretch)
        key = (backend.id, asdict(cfg), frozenset(sample_icons), bg_key)
        if self._last_build is not None and self._last_build[0] == key:
            return self._last_build[1]
        self._discard_build()
        cached = self.cached_wallpaper(wp, bg_key, pw, ph, stretch=stretch)
        # Keep native JPEG paths and conservative palette analysis in generated configs.
        source = wp if is_jpeg else cached
        pcfg = replace(cfg, wallpaper=str(source))
        self._preview_dir = tempfile.TemporaryDirectory(dir=self._cache_dir.name)
        dest = Path(self._preview_dir.name) / "theme"
        options = dict(log=lambda *a: None, want_rows=True, compress_level=1, root=self.root)
        if backend.id == "limine":
            options.update(strict_markers=False)
        else:
            options.update(font_cache=self._font_cache, only_icons=sample_icons)
        result = backend.build(pcfg, dest, self.auto_res, **options)
        if is_jpeg:
            if cached is not None:
                result.rows = pngio.read_png(cached)[2]
            else:
                result.warnings.append("JPEG preview unavailable. Install ImageMagick or ffmpeg, or use PNG.")
        # Custom fonts, logos and external palettes can change without a form edit.
        bundled = fonts.bundled()
        fixed_fonts = all(not face or face.lower().replace(" ", "-") in bundled
                          for face in (cfg.font, cfg.title_font))
        pack = iconpacks.style_pack(cfg.icon_pack, cfg.icon_style)
        if (not cfg.colors.startswith(("pywal", "matugen")) and
                (backend.id == "limine" or
                 (not cfg.icon_map and fixed_fonts and pack in iconpacks.bundled_manifest()))):
            self._last_build = (key, result)
        return result

    def current_design(self, body):
        return _dict_to_cfg(body["config"], self.base_dir) if "config" in body else self.load_cfg()

    def load_cfg(self):
        if self.conf_path.is_file():
            return config.load(self.conf_path)
        return bundles.initial_design(self.base_dir)

    def meta(self):
        cfg = self.load_cfg()
        diag = _unprivileged_health_checks(self.root, cfg.bootloader)
        mounts_p = _root_path(self.root, "/proc/mounts")
        fs, dev, mp = distro.boot_filesystem("/boot/grub", mounts_file=str(mounts_p))
        backends = bootloaders.get_backends()
        report = bootloaders.detect(root=self.root)
        active_id = (
            cfg.bootloader if cfg.bootloader != "auto"
            else (report.active.id if (report.active and report.active.supported) else "grub")
        )
        sys_entries = backends[active_id].list_entries(root=self.root) if active_id in backends else []
        # A saved preview target can differ from the detected loader. Keep real
        # GRUB entries available when the user switches back to automatic.
        detected_grub = (backends["grub"].list_entries(root=self.root)
                         if active_id != "grub" and report.active and report.active.id == "grub" else [])
        return dict(
            version=__version__,
            conf_path=str(self.conf_path),
            base_dir=str(self.base_dir),
            auto_resolution=f"{self.auto_res[0]}x{self.auto_res[1]}",
            max_image_bytes=build.MAX_IMAGE_BYTES,
            max_image_pixels=pngio.MAX_PIXELS,
            resolution_aliases=config.RES_ALIASES,
            resolution_min=[config.MIN_W, config.MIN_H],
            limine_double_width=limine_mod.BACKEND.DOUBLE_WIDTH,
            limine_double_scale=limine_mod.BACKEND.DOUBLE_SCALE,
            detection=report.to_dict(),
            bootloaders=list(config.BOOTLOADERS),
            supported_bootloaders=list(bootloaders.SUPPORTED_LOADERS),
            backends={k: b.capabilities.to_dict() for k, b in backends.items()},
            limine_icons=list(config.LIMINE_ICONS),
            limine_scopes=list(config.LIMINE_SCOPES),
            limine_cp437_symbols=list(cp437.USER_CP437_SYMBOLS),
            limine_pixel_glyphs=list(cp437.PIXEL_GLYPH_SLOTS),
            limine_ascii_defaults=dict(limine_mod.ASCII_PER_OS_DEFAULTS),
            layouts=list(config.LAYOUTS),
            layout_surfaces={name: dict(
                auto=config.Config(layout=name).effective_panel_style(),
                blur=layouts.LAYOUT_BASE[name]["kind"] not in ("fade", "vignette"),
                shadow=layouts.LAYOUT_BASE[name]["ph"] is not None,
            ) for name in config.LAYOUTS},
            panel_styles=list(config.PANEL_STYLES),
            selections=list(config.SELECTIONS),
            refind_tile_defaults={style: 100 - round(refind_mod.tile_alpha(style) * 100 / 255)
                                  for style in config.SELECTIONS},
            frames=list(config.FRAMES),
            framed_packs=list(presets.FRAMED_PACKS),
            progress_styles=list(config.PROGRESS_STYLES),
            icon_styles=list(icons.STYLES),
            logo_styles=iconpacks.LOGO_STYLES,
            logo_samples={name: iconpacks.os_label(name) for name in sorted(iconpacks.OS_CLASSES)},
            refind_samples=[dict(index=i, title=name, icon=cls) for i, (name, cls) in enumerate(preview.REFIND_SAMPLE)],
            extra_samples=[dict(title=name, icon=cls) for name, cls in preview.EXTRA_SAMPLE],
            icon_packs=_icon_packs_payload(self.base_dir),
            icon_pack_categories=list(iconpacks.CATEGORIES),
            icon_pack_repos=[dict(key=k, **v) for k, v in iconpacks.REPOS.items()],
            themes=_themes_payload(self),
            color_choices=list(colors.COLOR_CHOICES),
            presets={k: v["description"] for k, v in presets.STARTER_PACKS.items()},
            pack_specs={k: dict(v) for k, v in presets.STARTER_PACKS.items()},
            palette_swatches={
                k: dict(mode=v[0], panel=v[1], text=v[2], dim=v[3], accent=v[4], sel=v[5])
                for k, v in colors.PRESETS.items()
            },
            fonts=[dict(key=k, family=v["family"], license=v["license"]) for k, v in sorted(fonts.bundled().items())],
            builtin_wallpapers=[dict(key=key, title=item["title"], category=item["category"])
                                for key, item in artwork.catalog().items()],
            local_wallpapers=_list_local_wallpapers(self.base_dir),
            wallpaper_repos=[dict(key=k, **v) for k, v in wallpapers.REPOS.items()],
            system_entries=sys_entries,
            detected_grub_entries=detected_grub,
            entries_loader=active_id,
            boot_fs=dict(fs=fs, device=dev, mountpoint=mp,
                         unwritable_grubenv=distro.is_unwritable_grubenv_fs(fs, dev or "")),
            system_check=diag,
            qemu_available=qemu_preview.available(),
            sample_entries=[
                dict(index=i, title=name, icon=cls)
                for i, (name, cls) in enumerate(preview.SAMPLE)
            ],
            pywal_available=Path("~/.cache/wal/colors.json").expanduser().is_file(),
            matugen_available=(
                Path("~/.cache/matugen/colors.json").expanduser().is_file()
                or Path("~/.config/matugen/colors.json").expanduser().is_file()
            ),
        )


def _review_commands(backend_id, conf_path, root):
    """A fixture plan must never suggest commands that target the running system."""
    if str(root) != "/":
        return dict(command="", dry_command="", restore_command="", recovery_command="")
    flags = f" --bootloader {backend_id}"
    if conf_path != Path("theme.conf"):
        flags += " --conf " + shlex.quote(str(conf_path))
    return dict(command=f"sudo ./bootloom install{flags}",
                dry_command=f"./bootloom install{flags} --dry-run",
                recovery_command=grub_recovery.PREVIEW if backend_id == "grub" else "",
                restore_command=f"sudo ./bootloom uninstall --bootloader {backend_id}")


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _send_json(self, obj, status=200):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            try:
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                # Closing a tab can cancel a render mid-response. A second
                # response on the same socket would fail again.
                self.close_connection = True

        def _read_json(self):
            ln = int(self.headers.get("Content-Length", "0"))
            limit = 60_000_000
            if urllib.parse.urlparse(self.path).path == "/api/bundles/inspect":
                limit = 4 * ((bundles.MAX_BUNDLE_BYTES + 2) // 3) + 1_000_000
            if ln < 0 or ln > limit:
                raise ValueError("request body too large")
            raw = self.rfile.read(ln)
            return json.loads(raw.decode("utf-8")) if raw else {}

        def _check_csrf(self):
            if self.headers.get("X-Bootloom-Token") != state.token:
                self._send_json({"error": "invalid session token"}, HTTPStatus.FORBIDDEN)
                return False
            return True

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/":
                page = UI_PATH.read_text(encoding="utf-8")
                live = str(state.root) == "/"
                page = page.replace("__PASSWORD_COMMAND__", "sudo ./bootloom password" if live else "Disabled for test roots")
                for name in ("studio.css", "studio.js", "studio_review.js"):
                    page = page.replace("/*" + name + "*/", UI_PATH.with_name(name).read_text(encoding="utf-8"))
                html = page.replace("__BOOTLOOM_TOKEN__", state.token).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return
            if parsed.path in ("/favicon.svg", "/favicon.ico"):
                self.send_response(204)
                self.end_headers()
                return
            if parsed.path == "/api/meta":
                self._send_json(state.meta())
                return
            if parsed.path == "/api/font-sample":
                # Only the bundled regular faces are public. Never resolve a
                # system family, a configured user font or a caller's path.
                key = urllib.parse.parse_qs(parsed.query).get("key", [""])[0]
                face = fonts.face_path(key) if re.fullmatch(r"[a-z0-9_-]+", key) else None
                types = {".otf": "font/otf", ".ttf": "font/ttf"}
                if (not face or face.suffix not in types or face.is_symlink()
                        or face.parent.is_symlink() or fonts.FONTS_DIR.is_symlink()):
                    self._send_json({"error": "Unknown bundled font"}, 404)
                    return
                data = face.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", types[face.suffix])
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "private, max-age=3600")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(data)
                return
            if parsed.path == "/api/config":
                cfg = state.load_cfg()
                self._send_json(dict(config=_cfg_to_dict(cfg), conf_text=config.dump(cfg), saved=state.conf_path.is_file()))
                return
            if parsed.path == "/api/doctor":
                qs = urllib.parse.parse_qs(parsed.query)
                bl_pref = qs.get("bootloader", ["auto"])[0]
                self._send_json(_unprivileged_health_checks(state.root, bl_pref))
                return
            if parsed.path == "/api/design-sample":
                qs = urllib.parse.parse_qs(parsed.query)
                try:
                    data = _design_sample(qs.get("kind", [""])[0], qs.get("key", [""])[0])
                except ValueError as e:
                    self._send_json({"error": str(e)}, 404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if parsed.path in ("/api/iconpacks/preview", "/api/iconpacks/icon"):
                qs = urllib.parse.parse_qs(parsed.query)
                pack = qs.get("pack", ["tela-color"])[0]
                style = qs.get("style", ["brand"])[0]
                if style not in icons.STYLES:
                    style = "brand"
                try:
                    if parsed.path == "/api/iconpacks/icon":
                        name = qs.get("name", ["ubuntu"])[0]
                        png_bytes = iconpacks.pack_icon_bytes(pack, name, base_dir=state.base_dir, icon_style=style)
                    else:
                        png_bytes = iconpacks.pack_sample_strip(pack, base_dir=state.base_dir, icon_style=style)
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(png_bytes)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(png_bytes)
                except iconpacks.IconPackError as e:
                    self._send_json({"error": str(e)}, 404)
                return
            if parsed.path == "/api/iconpacks/items":
                qs = urllib.parse.parse_qs(parsed.query)
                pack = qs.get("pack", ["tela-color"])[0]
                try:
                    packs = iconpacks.available(base_dir=state.base_dir)
                    meta = packs.get(pack, {})
                    items = iconpacks.list_pack_items(pack, base_dir=state.base_dir)
                    self._send_json(dict(pack=pack, items=items, light_bg=bool(meta.get("light_bg", False))))
                except iconpacks.IconPackError as e:
                    self._send_json({"error": str(e)}, 404)
                return
            if parsed.path == "/api/iconpacks/browse":
                qs = urllib.parse.parse_qs(parsed.query)
                repo = qs.get("repo", ["hyperfluent"])[0]
                refresh = qs.get("refresh", ["0"])[0] in ("1", "true")
                try:
                    dirs = iconpacks.list_repo_icon_dirs(repo, refresh=refresh)
                    self._send_json(dict(dirs=dirs))
                except iconpacks.IconPackError as e:
                    self._send_json({"error": str(e)}, 400)
                return
            if parsed.path == "/api/themes":
                self._send_json(dict(themes=_themes_payload(state)))
                return
            if parsed.path == "/api/themes/preview":
                qs = urllib.parse.parse_qs(parsed.query)
                slug = qs.get("slug", [""])[0].strip()
                if not bundles.SAFE_SLUG_RE.match(slug):
                    self._send_json({"error": "invalid theme slug"}, 400)
                    return
                match = bundles.find_local_theme(slug, state.base_dir)
                png_bytes = bundles.read_theme_preview_bytes(match) if match else None
                if not png_bytes:
                    self._send_json({"error": "theme preview not found"}, 404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(png_bytes)))
                self.send_header("Cache-Control", "private, max-age=3600" if match["builtin"] else "no-store")
                self.end_headers()
                self.wfile.write(png_bytes)
                return
            if parsed.path == "/api/wallpapers":
                qs = urllib.parse.parse_qs(parsed.query)
                repo = qs.get("repo", ["d3ext-aesthetic"])[0]
                q = qs.get("q", [""])[0]
                png_only = qs.get("png_only", ["0"])[0] in ("1", "true")
                refresh = qs.get("refresh", ["0"])[0] in ("1", "true")
                try:
                    files = wallpapers.fetch_tree(repo, refresh=refresh)
                    items = wallpapers.filter_wallpapers(files, query=q, png_only=png_only, limit=60)
                    self._send_json(dict(items=items, total=len(files)))
                except wallpapers.WallpaperError as e:
                    self._send_json({"error": str(e)}, 400)
                return
            self._send_json({"error": "not found"}, 404)

        def do_POST(self):
            if not self._check_csrf():
                return
            parsed = urllib.parse.urlparse(self.path)
            try:
                body = self._read_json()
            except (ValueError, UnicodeDecodeError) as e:
                self._send_json({"error": f"bad request: {e}"}, 400)
                return

            try:
                if parsed.path == "/api/preset":
                    cfg = _dict_to_cfg(body.get("config", {}), state.base_dir)
                    orig_colors, orig_mode, orig_accent = cfg.colors, cfg.mode, cfg.accent
                    orig_wallpaper = cfg.wallpaper
                    presets.apply_pack(cfg, body.get("preset", ""))
                    if body.get("keep_wallpaper"):
                        cfg.wallpaper = orig_wallpaper
                    if body.get("keep_colors"):
                        cfg.colors, cfg.mode, cfg.accent = orig_colors, orig_mode, orig_accent
                    self._send_json(dict(config=_cfg_to_dict(cfg), conf_text=config.dump(cfg)))
                    return

                if parsed.path == "/api/preview":
                    cfg = _dict_to_cfg(body.get("config", {}), state.base_dir)
                    selected = max(0, int(body.get("selected", 0)))
                    fast = bool(body.get("fast", True))
                    backend, _ = bootloaders.resolve_backend(cfg, root=state.root, fallback_when_none="grub",
                                                             preview=True)
                    tw, th = cfg.size(state.auto_res)
                    pw, ph = preview.fast_size(tw, th) if fast else (tw, th)
                    pcfg = replace(cfg, resolution=f"{pw}x{ph}")
                    samples = list(preview.REFIND_SAMPLE if backend.id == "refind" else preview.SAMPLE)
                    if body.get("long_menu"):
                        samples.extend(preview.EXTRA_SAMPLE)
                    sample_os = body.get("sample_os")
                    if sample_os and backend.id in ("refind", "grub"):
                        if not isinstance(sample_os, str) or sample_os not in iconpacks.OS_CLASSES:
                            raise ValueError("choose an OS from the preview list")
                        name = iconpacks.os_label(sample_os)
                        samples[0] = (name, sample_os)
                        if backend.id == "grub":
                            samples[1] = ("Advanced options for " + name, "submenu")
                    sample_icons = {cls for _, cls in samples}
                    with state.lock, tempfile.TemporaryDirectory(prefix="bootloom-studio-") as tmp:
                        res = state.preview_build(backend, pcfg, sample_icons)
                        out_png = Path(tmp) / "preview.png"
                        preview.render(res, pcfg, out_png, selected=selected, entries=samples, compress_level=1)
                        b64 = base64.b64encode(out_png.read_bytes()).decode("ascii")
                        cfg_name = {"grub": "theme.txt", "refind": "theme.conf", "limine": "limine.theme.conf"}[backend.id]
                        theme_txt = (res.out / cfg_name).read_text(encoding="utf-8")
                        info = dict(res.info, width=tw, height=th, render_width=pw, render_height=ph)
                        menu_box = res.menu_box
                        warnings = list(res.warnings)
                        del res
                    self._send_json(dict(
                        image_b64=b64,
                        bootloader=backend.id,
                        conf_text=config.dump(cfg),
                        theme_txt=theme_txt,
                        generated_file=cfg_name,
                        info=info,
                        menu_box=menu_box,
                        warnings=warnings,
                    ))
                    return

                if parsed.path == "/api/save":
                    cfg = _dict_to_cfg(body.get("config", {}), state.base_dir)
                    backend, _ = bootloaders.resolve_backend(cfg, root=state.root, fallback_when_none="grub",
                                                              preview=True)
                    if backend.id == "grub":
                        _check_entry_rules(cfg, backend.list_entries(root=state.root))
                    with state.lock:
                        with tempfile.NamedTemporaryFile("w", dir=state.conf_path.parent, delete=False,
                                                         encoding="utf-8") as temp:
                            temp.write(config.dump(cfg))
                        try:
                            os.replace(temp.name, state.conf_path)
                        finally:
                            Path(temp.name).unlink(missing_ok=True)
                    self._send_json(dict(saved=str(state.conf_path), conf_text=config.dump(cfg)))
                    return

                if parsed.path == "/api/dry-run":
                    cfg = _dict_to_cfg(body.get("config", {}), state.base_dir)
                    backend, detection = bootloaders.resolve_backend(cfg, root=state.root, fallback_when_none="grub")
                    if backend.id == "grub":
                        entries = backend.list_entries(root=state.root)
                        _check_entry_rules(cfg, entries)
                    logs = []
                    try:
                        with state.lock:
                            built = installer.install(cfg, dict(dry_run=True, root=state.root), log=logs.append, ask=False)
                    except installer.GrubConflict as error:
                        self._send_json(dict(blocked=str(error), bootloader=backend.id,
                                             saved=state.conf_path.is_file() and
                                             config.dump(state.load_cfg()) == config.dump(cfg),
                                             command="", dry_command="", restore_command="", recovery_command=""))
                        return
                    diag = _unprivileged_health_checks(state.root, cfg.bootloader)
                    extra = {"built": built} if backend.id == "limine" else {}
                    plan_meta = backend.dry_run_plan(cfg, root=state.root, **extra)
                    unresolved = cfg.bootloader == "auto" and not detection.active
                    unknown = [line.strip() for line in logs if line.strip().startswith("unknown:")]
                    if unresolved:
                        unknown.append("No bootloader detected. Showing a GRUB preview only.")
                    saved = state.conf_path.is_file() and config.dump(state.load_cfg()) == config.dump(cfg)
                    self._send_json(dict(
                        plan="\n".join(logs),
                        **_review_commands(backend.id, state.conf_path, state.root),
                        fixture_root=str(state.root) != "/",
                        saved=saved, unknown=unknown,
                        bootloader=backend.id,
                        bootloader_name=backend.name,
                        theme_dir=plan_meta["theme_dir"],
                        script_path=plan_meta["script_path"],
                        config_file=plan_meta["config_file"],
                        config_block=plan_meta["config_block"],
                        clipped_title=_clipped_title(cfg, entries, built) if backend.id == "grub" else "",
                        grub_block=plan_meta["config_block"],
                        changes=plan_meta["checks"],
                        system_check=diag,
                    ))
                    return

                if parsed.path == "/api/bundles/inspect":
                    raw = base64.b64decode(body.get("zip_b64", ""), validate=True)
                    if len(raw) > bundles.MAX_BUNDLE_BYTES:
                        raise ValueError("bundle archive exceeds size limit")
                    apply_to_studio = bool(body.get("apply", False))
                    save_to_lib = bool(body.get("save_to_library", False))
                    with tempfile.TemporaryDirectory(prefix="bootloom-import-") as tmp:
                        zpath = Path(tmp) / "bundle.bootloom"
                        zpath.write_bytes(raw)
                        exdir = Path(tmp) / "unpacked"
                        imported_cfg, _ = bundles.import_bundle(zpath, exdir)
                        man_p = exdir / "manifest.json"
                        manifest = bundles.parse_theme_manifest(man_p.read_text(encoding="utf-8")) if man_p.is_file() else {}
                        prev_b64 = ""
                        if (exdir / "preview.png").is_file():
                            prev_b64 = base64.b64encode((exdir / "preview.png").read_bytes()).decode("ascii")
                        if save_to_lib:
                            slug = bundles.slugify_theme_name(
                                manifest.get("slug") or manifest.get("name") or body.get("name") or "imported-theme"
                            )
                            lib_dir = bundles.writable_themes_dir(state.base_dir) / slug
                            if lib_dir.exists() or any(t["slug"] == slug for t in bundles.list_local_themes(state.base_dir)):
                                raise bundles.BundleError("theme name already exists, choose a different name")
                            bundles.import_bundle(zpath, lib_dir)
                        if apply_to_studio:
                            imported_cfg = bundles.apply_imported_theme_assets(exdir, imported_cfg, state.base_dir)
                            imported_cfg = config.with_appearance(state.current_design(body), imported_cfg)
                        else:
                            imported_cfg.base_dir = state.base_dir
                        res_cfg = _cfg_to_dict(imported_cfg)
                        self._send_json(dict(
                            config=res_cfg,
                            manifest=manifest,
                            preview_b64=prev_b64,
                            conf_text=config.dump(imported_cfg),
                            themes=_themes_payload(state),
                            icon_packs=_icon_packs_payload(state.base_dir),
                            local_wallpapers=_list_local_wallpapers(state.base_dir),
                            checks=[
                                "Settings only: no scripts or executables inside archive",
                                "Every configuration value validated cleanly",
                                "Zip Slip, symlink, and extension checks passed",
                                "Portable appearance ready. Local boot settings stay unchanged.",
                            ],
                        ))
                    return

                if parsed.path == "/api/themes/save":
                    cfg = _dict_to_cfg(body.get("config", {}), state.base_dir)
                    meta = body.get("metadata") or {}
                    name = bundles.slugify_theme_name(meta.get("slug") or meta.get("name") or "custom-theme")
                    if any(t["slug"] == name for t in bundles.list_local_themes(state.base_dir)):
                        raise bundles.BundleError("theme name already exists, choose another name")
                    cover = _render_cover_png_bytes(cfg, state)
                    saved = bundles.save_theme_to_library(cfg, bundles.writable_themes_dir(state.base_dir), metadata=meta, preview_png=cover)
                    self._send_json(dict(
                        theme={k: v for k, v in saved.items() if k not in ("dir", "conf_path", "archive_path")},
                        themes=_themes_payload(state),
                    ))
                    return

                if parsed.path == "/api/themes/apply":
                    slug = str(body.get("slug", "")).strip()
                    if not bundles.SAFE_SLUG_RE.match(slug):
                        raise ValueError("invalid theme slug")
                    match = bundles.find_local_theme(slug, state.base_dir)
                    if not match:
                        raise ValueError(f"theme '{slug}' not found")
                    applied = config.with_appearance(state.current_design(body), bundles.apply_theme_entry(match, state.base_dir))
                    self._send_json(dict(
                        config=_cfg_to_dict(applied),
                        theme={k: v for k, v in match.items() if k not in ("dir", "conf_path", "archive_path")},
                        icon_packs=_icon_packs_payload(state.base_dir),
                        local_wallpapers=_list_local_wallpapers(state.base_dir),
                    ))
                    return

                if parsed.path == "/api/themes/delete":
                    slug = str(body.get("slug", "")).strip()
                    bundles.delete_user_theme(slug, base_dir=state.base_dir)
                    self._send_json(dict(themes=_themes_payload(state)))
                    return

                if parsed.path == "/api/iconpacks/download":
                    tgt = str(body.get("target", "")).strip()
                    subdir = str(body.get("subdir", "")).strip()
                    name = str(body.get("name", "")).strip()
                    if not tgt:
                        raise ValueError("missing repository or curated key")
                    res = iconpacks.download_pack(tgt, subdir=subdir, pack_key=name or None)
                    self._send_json(dict(pack=res, icon_packs=_icon_packs_payload(state.base_dir)))
                    return

                if parsed.path == "/api/wallpapers/download":
                    url = body.get("url", "")
                    dest_dir = state.base_dir / "walls"
                    saved = wallpapers.download_image(url, dest_dir, to_png=bool(body.get("to_png", False)))
                    rel = str(saved.relative_to(state.base_dir))
                    self._send_json(dict(path=rel, local_wallpapers=_list_local_wallpapers(state.base_dir)))
                    return

                if parsed.path == "/api/upload-wallpaper":
                    name = Path(str(body.get("filename", "wallpaper.png"))).name
                    raw = base64.b64decode(body.get("data_b64", ""))
                    saved_p = wallpapers.save_image(raw, state.base_dir / "walls", name, to_png=True)
                    rel = f"walls/{saved_p.name}"
                    self._send_json(dict(path=rel, local_wallpapers=_list_local_wallpapers(state.base_dir)))
                    return

                if parsed.path == "/api/export":
                    cfg = _dict_to_cfg(body.get("config", {}), state.base_dir)
                    meta = body.get("metadata") or {}
                    fmt = str(body.get("format") or "bootloom").strip().lower()
                    ext = ".zip" if fmt == "zip" else ".bootloom"
                    slug = bundles.slugify_theme_name(meta.get("name") or "bootloom-theme")
                    fname = f"{slug}{ext}"
                    cover = _render_cover_png_bytes(cfg, state)
                    with tempfile.TemporaryDirectory(prefix="bootloom-export-") as tmp:
                        zpath = Path(tmp) / fname
                        bundles.export_bundle(cfg, zpath, metadata=meta, preview_png=cover)
                        b64 = base64.b64encode(zpath.read_bytes()).decode("ascii")
                    self._send_json(dict(filename=fname, zip_b64=b64))
                    return

                if parsed.path == "/api/qemu":
                    cfg = _dict_to_cfg(body.get("config", {}), state.base_dir)
                    with state.lock, tempfile.TemporaryDirectory(prefix="bootloom-qemu-") as tmp:
                        tdir = Path(tmp) / "theme"
                        res = build.build(cfg, tdir, state.auto_res, root=state.root, log=lambda *a: None)
                        if res.bootloader != "grub":
                            raise ValueError("QEMU capture requires a GRUB theme")
                        out_png = Path(tmp) / "grub.png"
                        qemu_preview.render_qemu_shot(tdir, out_png, res=f"{res.W}x{res.H}")
                        b64 = base64.b64encode(out_png.read_bytes()).decode("ascii")
                    self._send_json(dict(image_b64=b64))
                    return

                self._send_json({"error": "unknown endpoint"}, 404)
            except (config.ConfigError, build.BuildError, installer.InstallError, fonts.FontError,
                    iconpacks.IconPackError, wallpapers.WallpaperError, bundles.BundleError, qemu_preview.QemuPreviewError,
                    bootloaders.UnsupportedBootloaderError, ValueError, OSError) as e:
                self._send_json({"error": str(e)}, 400)

    return Handler


def start_server(conf_path="theme.conf", port=0, root="/"):
    if os.geteuid() == 0:
        raise PermissionError("Run Bootloom Studio as a regular user without sudo.")
    conf_p = Path(conf_path)
    base_dir = conf_p.resolve().parent
    state = StudioState(conf_p, base_dir, root=root)
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(state))
    return srv, state


def serve(conf_path="theme.conf", port=0, open_browser=True, log=print, root="/"):
    srv, state = start_server(conf_path, port, root=root)
    actual_port = srv.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    log(f"Bootloom Studio running at {url}  (press Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.25, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log("\nStopping Bootloom Studio.")
    finally:
        srv.server_close()
        state.close()
