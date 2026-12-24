"""Limine v8+ graphical bootloader backend (wallpaper, palette, CP437 font.bin, entry markers)."""
import json
import os
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace as NS

from .. import build as build_mod, colors, cp437, distro, fonts
from ..colors import hexs, mix
from . import Capabilities, probe as detect_mod

ENTRY_LINE_RE = re.compile(r"^(\s*)(/+)(\+?)(.*)$")
ORIG_TAG = "# bootloom-orig:"

# Per-OS ASCII micro-logos (shown under Per OS toggle when ascii-badge is selected;
# any unlisted distro maps to `linux` -> `>_`).
ASCII_PER_OS_DEFAULTS = {
    "arch": "/\\",
    "ubuntu": "(o)",
    "fedora": "(f)",
    "debian": "@>",
    "windows": "[#]",
    "macos": "(*)",
    "efi": "<*>",
    "restart": "[~]",
    "shutdown": "[!]",
    "linux": ">_",
}


def os_class_from_title(title):
    low = (title or "").lower()
    for pat, cls in (
        ("shutdown", "shutdown"), ("power off", "shutdown"), ("poweroff", "shutdown"), ("halt", "shutdown"),
        ("restart", "restart"), ("reboot", "restart"),
        ("firmware", "efi"), ("uefi", "efi"), ("bios setup", "efi"),
        ("windows", "windows"),
        ("macos", "macos"), ("mac os", "macos"), ("darwin", "macos"), ("os x", "macos"),
        ("arch", "arch"), ("endeavour", "arch"), ("artix", "arch"), ("garuda", "arch"),
        ("ubuntu", "ubuntu"), ("kubuntu", "ubuntu"), ("xubuntu", "ubuntu"), ("pop", "ubuntu"), ("zorin", "ubuntu"),
        ("fedora", "fedora"), ("rhel", "fedora"), ("centos", "fedora"), ("rocky", "fedora"), ("almalinux", "fedora"),
        ("debian", "debian"), ("kali", "debian"), ("devuan", "debian"), ("raspbian", "debian"),
    ):
        if pat in low:
            return cls
    return "linux"


def split_escaped_comment(s):
    """Split line remainder on first unescaped '#', returning (title_part, comment_suffix)."""
    esc = False
    for i, ch in enumerate(s):
        if esc:
            esc = False
            continue
        if ch == "\\":
            esc = True
            continue
        if ch == "#":
            return s[:i].rstrip(), s[i:]
    return s, ""


def escape_title(title):
    """Escape literal backslash, slash, and hash characters per Limine CONFIG.md."""
    out = []
    for ch in title:
        if ch == "\\":
            out.append("\\\\")
        elif ch == "/":
            out.append("\\/")
        elif ch == "#":
            out.append("\\#")
        else:
            out.append(ch)
    return "".join(out)


def unescape_title(escaped):
    """Reverse Limine escape sequences (\\/ -> /, \\\\ -> \\, \\# -> #)."""
    out = []
    i = 0
    while i < len(escaped):
        ch = escaped[i]
        if ch == "\\" and i + 1 < len(escaped):
            nxt = escaped[i + 1]
            if nxt in ("\\", "/", "#"):
                out.append(nxt)
                i += 2
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def validate_limine_markers(cfg):
    """Ensure Limine mode/scope selection is explicit when building/applying."""
    mode = getattr(cfg, "limine_icons", "default")
    scope = getattr(cfg, "limine_scope", "same")
    sym = (getattr(cfg, "limine_symbol", "") or "").strip()
    if mode == "cp437" and scope == "same" and not sym:
        raise ValueError(
            "Limine CP437 mode requires choosing one of the 8 approved symbols "
            "(0xAF, 0xF0, 0x24, 0x2A, 0x3E, 0x0E, 0x1A, 0x04) before building or installing."
        )
    if mode == "cp437" and sym:
        cp437.normalize_cp437_symbol(sym)
    if mode == "ascii-badge" and scope == "same" and not sym:
        raise ValueError(
            "Limine ASCII Same-for-all mode requires selecting an ASCII badge (or switch Scope to Per OS)."
        )


def resolve_entry_marker(title, cfg):
    """Return marker string for a Limine entry title given cfg.limine_icons + limine_scope, or ''."""
    mode = getattr(cfg, "limine_icons", "default")
    scope = getattr(cfg, "limine_scope", "same")
    sym = (getattr(cfg, "limine_symbol", "") or "").strip()
    badges = getattr(cfg, "limine_badges", None) or {}
    cls = os_class_from_title(title)

    if mode == "default":
        return ""
    if mode == "ascii-badge":
        if scope == "same":
            return sym
        return badges.get(cls) or badges.get("default") or ASCII_PER_OS_DEFAULTS.get(cls, ">_")
    if mode == "cp437":
        spec = sym if scope == "same" else (badges.get(cls) or badges.get("default") or "")
        spec = spec.strip()
        return cp437.cp437_char(spec) if spec else ""
    if mode == "pixel-glyph":
        if scope == "same":
            key = (sym or "linux").lower()
        else:
            key = (badges.get(cls) or cls).strip().lower()
        slot = cp437.PIXEL_GLYPH_MAP.get(key, cp437.PIXEL_GLYPH_MAP["linux"])
        return slot["char"]
    return ""


def strip_orig_tags(conf_text):
    """Restore any lines guarded by `# bootloom-orig:` to their original raw Limine header."""
    lines = conf_text.splitlines(keepends=True)
    out = []
    i = 0
    while i < len(lines):
        stripped = lines[i].lstrip()
        if stripped.startswith(ORIG_TAG):
            indent = lines[i][:len(lines[i]) - len(stripped)]
            orig_line = stripped[len(ORIG_TAG):].lstrip(" ").rstrip("\r\n")
            original = ENTRY_LINE_RE.match(orig_line)
            current_line = lines[i + 1] if i + 1 < len(lines) else ""
            content = current_line.rstrip("\r\n")
            current = ENTRY_LINE_RE.match(content)
            if not original or not current or original.groups()[1:3] != current.groups()[1:3]:
                raise ValueError("Damaged Limine entry marker. Inspect the original heading before continuing.")
            old_title = unescape_title(split_escaped_comment(original[4].lstrip())[0])
            new_title = unescape_title(split_escaped_comment(current[4].lstrip())[0])
            if not new_title.endswith(" " + old_title):
                raise ValueError("A marked Limine entry changed. Inspect its heading before restoring it.")
            out.append(indent + orig_line + current_line[len(content):])
            i += 2
            continue
        else:
            out.append(lines[i])
        i += 1
    return "".join(out)


def format_limine_entries(conf_text, cfg):
    """Idempotently format limine.conf entry lines with active marker mode while keeping originals."""
    clean = strip_orig_tags(conf_text)
    if getattr(cfg, "limine_icons", "default") == "default":
        return clean

    out = []
    for raw in clean.splitlines(keepends=True):
        line = raw.rstrip("\r\n")
        ending = raw[len(line):]
        m = ENTRY_LINE_RE.match(line)
        if not m:
            out.append(raw)
            continue
        indent, slashes, plus, rem = m.groups()
        lead_space = " " if rem.startswith(" ") else ""
        title_part, cmt = split_escaped_comment(rem.lstrip(" "))
        title = unescape_title(title_part)
        marker = resolve_entry_marker(title, cfg)
        if not marker:
            out.append(raw)
            continue
        new_title = f"{marker} {title}"
        out.append(f"{indent}{ORIG_TAG} {line.lstrip()}" + (ending or "\n"))
        cmt_part = f" {cmt}" if cmt else ""
        out.append(f"{indent}{slashes}{plus}{lead_space}{escape_title(new_title)}{cmt_part}{ending}")
    return "".join(out)


def parse_entries(conf_text):
    """Parse limine.conf entry headings cleanly -> list of dicts."""
    clean = strip_orig_tags(conf_text)
    entries = []
    for line in clean.splitlines():
        m = ENTRY_LINE_RE.match(line)
        if not m:
            continue
        _, slashes, plus, rem = m.groups()
        title_part, _ = split_escaped_comment(rem.strip())
        title = unescape_title(title_part)
        entries.append({
            "id": str(len(entries) + 1),
            "title": title,
            "cls": os_class_from_title(title),
            "depth": len(slashes),
            "expanded": plus == "+",
            "top_level": len(slashes) == 1,
        })
    return entries


def ansi_palette(pal):
    """Derive harmonious 8 normal + 8 bright RRGGBB strings for Limine term_palette."""
    def _hx(rgb):
        return hexs(rgb)[1:]

    dark_bg = pal.panel if pal.mode == "dark" else (30, 30, 42)
    fg = pal.text
    acc = pal.accent
    dim = pal.dim
    red = tuple(int(round(v)) for v in mix((220, 80, 90), acc, 0.20))
    grn = tuple(int(round(v)) for v in mix((120, 210, 130), acc, 0.25))
    ylw = tuple(int(round(v)) for v in mix((235, 195, 100), acc, 0.25))
    blu = tuple(int(round(v)) for v in mix((105, 165, 240), acc, 0.35))
    mag = tuple(int(round(v)) for v in mix((195, 130, 235), acc, 0.30))
    cyn = tuple(int(round(v)) for v in mix((100, 215, 210), acc, 0.35))

    normal = ";".join(_hx(c) for c in (dark_bg, red, grn, ylw, blu, mag, cyn, dim))
    bright = ";".join(_hx(mix(c, (255, 255, 255), 0.18)) for c in (dim, red, grn, ylw, acc, mag, cyn, fg))
    return normal, bright


def _place_block_top(text, block):
    """Insert or replace Bootloom managed block BEFORE first entry (or bootloom-orig tag) in limine.conf."""
    from .. import installer

    installer.check_block(text)
    lines = installer.BLOCK_RE.sub("", text).splitlines(keepends=True)
    first_entry = next(
        (i for i, ln in enumerate(lines) if ENTRY_LINE_RE.match(ln) or ln.lstrip().startswith(ORIG_TAG)),
        len(lines),
    )
    head = "".join(lines[:first_entry])
    if head and not head.endswith("\n"):
        head += "\n"
    return head + block + "".join(lines[first_entry:])


def _theme_uri(theme_dst, mountpoint, subdir_fallback="/limine/themes/bootloom"):
    try:
        rel = os.path.relpath(theme_dst, mountpoint or "/").replace(os.sep, "/")
        if rel.startswith(".."):
            return f"boot():{subdir_fallback}"
        rel = "/" + rel.lstrip("/")
        return f"boot():{rel}"
    except ValueError:
        return f"boot():{subdir_fallback}"


class LimineBackend:
    id = "limine"
    name = "Limine"
    capabilities = Capabilities(
        id="limine",
        name="Limine",
        supports_wallpaper=True,
        supports_icons=False,
        supports_layouts=False,
        supports_fonts=True,
        supports_selection_art=False,
        supports_entry_hide=False,
        supports_entry_rename=False,
        supports_password=False,
        supports_limine_markers=True,
        requires_mkfont=False,
    )

    def resolve_paths(self, root="/", esp=None):
        esps = detect_mod.discover_esps(root=root)
        candidates = []
        if esp:
            ep = detect_mod.root_path(root, esp) if str(esp).startswith("/") and os.path.abspath(root) != "/" else Path(esp)
            candidates.extend([(ep / "limine", esp, "vfat"), (ep / "EFI/limine", esp, "vfat"), (ep, esp, "vfat")])
        else:
            candidates.extend([
                (detect_mod.root_path(root, "/boot/limine"), "/boot", None),
                (detect_mod.root_path(root, "/boot"), "/boot", None),
            ])
        for e in esps:
            if esp and e["mountpoint"] != str(esp):
                continue
            ep = Path(e["path"])
            candidates.extend([
                (ep / "limine", e["mountpoint"], e["fstype"]),
                (ep / "EFI/limine", e["mountpoint"], e["fstype"]),
                (ep / "boot/limine", e["mountpoint"], e["fstype"]),
                (ep, e["mountpoint"], e["fstype"]),
            ])

        r_abs = os.path.abspath(root or "/")
        chosen_dir, chosen_cfg, mp, fst = None, None, None, None
        for d, cmp, cfst in candidates:
            if os.path.isfile(d / "limine.conf"):
                chosen_dir, chosen_cfg, mp, fst = d, d / "limine.conf", cmp, cfst
                break

        if chosen_dir is None:
            esp_mp = esp or (esps[0]["mountpoint"] if esps else "/boot")
            chosen_dir = detect_mod.root_path(root, f"{esp_mp.rstrip('/')}/limine")
            chosen_cfg = chosen_dir / "limine.conf"
            mp = esp_mp
            fst = esps[0]["fstype"] if esps else "standard"

        cfg_v = "/" + os.path.relpath(chosen_cfg, r_abs) if r_abs != "/" else str(chosen_cfg)
        dst_v = "/" + os.path.relpath(chosen_dir / "themes/bootloom", r_abs) if r_abs != "/" else str(chosen_dir / "themes/bootloom")
        if fst is None:
            mfile = detect_mod.root_path(root, "/proc/mounts")
            resolved_fs, _, resolved_mp = distro.boot_filesystem(
                cfg_v, mounts_file=str(mfile)
            )
            fst = resolved_fs or "standard"
            mp = resolved_mp or mp or "/"
        return {
            "cfg_file": cfg_v,
            "theme_dst": dst_v,
            "mountpoint": mp or "/",
            "fstype": fst,
            "boot_uri": _theme_uri(dst_v, mp or "/"),
        }

    def list_entries(self, root="/", esp=None):
        paths = self.resolve_paths(root=root, esp=esp)
        cfg_real = detect_mod.root_path(root, paths["cfg_file"])
        if os.access(cfg_real, os.R_OK) and cfg_real.is_file():
            parsed = parse_entries(cfg_real.read_text(encoding="utf-8", errors="replace"))
            if parsed:
                return parsed
        out = []
        for title in ("Ubuntu", "Arch Linux", "Fedora Workstation", "Windows Boot Manager (on /dev/nvme0n1p1)",
                      "UEFI Firmware Settings", "Restart", "Shutdown"):
            out.append({
                "id": str(len(out) + 1),
                "title": title,
                "cls": os_class_from_title(title),
                "depth": 1,
                "expanded": False,
                "top_level": True,
            })
        return out

    DOUBLE_WIDTH = 2560
    DOUBLE_SCALE = 1.2

    @classmethod
    def _terminal(cls, cfg, pal, res):
        W, H = res
        scale = 2 if (W >= cls.DOUBLE_WIDTH or cfg.font_scale >= cls.DOUBLE_SCALE) else 1
        alpha = max(0x88, min(0xFF, int(round(pal.alpha * 255))))
        margin = max(16, int(round(32 * min(W / 1920, H / 1080))))
        return scale, alpha, margin

    def managed_block(self, cfg, pal, bg_name, boot_uri, res):
        from .. import installer

        W, H = res
        scale, opacity, margin = self._terminal(cfg, pal, res)
        # Limine's TTRRGGBB encodes transparency. Studio and our contrast
        # calculations use opacity, so invert once at the native boundary.
        term_bg = f"{255 - opacity:02X}{hexs(pal.panel)[1:]}"
        term_fg = hexs(pal.text)[1:]
        norm_p, bright_p = ansi_palette(pal)
        if cfg.remember_last:
            def_entry = "1"
            rem_last = "yes"
        elif cfg.default_entry.isdigit():
            def_entry = str(int(cfg.default_entry) + 1)
            rem_last = "no"
        else:
            def_entry = escape_title(cfg.default_entry.strip())
            rem_last = "no"

        branding = cfg.title.strip() or "Bootloom"
        lines = [
            installer.BEGIN,
            *([f"timeout: {cfg.timeout}"] if cfg.write_timeout else []),
            *([f"default_entry: {def_entry}", f"remember_last_entry: {rem_last}"] if cfg.write_default else []),
            f"interface_branding: {branding}",
            f"interface_resolution: {W}x{H}",
            f"wallpaper: {boot_uri}/{bg_name}",
            "wallpaper_style: stretched",
            "graphics: yes",
            f"term_background: {term_bg}",
            f"term_foreground: {term_fg}",
            f"term_palette: {norm_p}",
            f"term_palette_bright: {bright_p}",
            f"term_margin: {margin}",
            f"term_font: {boot_uri}/font.bin",
            "term_font_size: 8x16",
            f"term_font_scale: {scale}x{scale}",
            installer.END,
        ]
        return "\n".join(lines) + "\n"

    def build(self, cfg, out, auto_res=(1920, 1080), log=print, want_rows=False, font_cache=None,
              compress_level=9, only_icons=None, root="/", esp=None, strict_markers=True):
        if strict_markers:
            validate_limine_markers(cfg)
        return build_mod.publish(out, lambda stage: self._render(
            cfg, stage, auto_res, log, want_rows, compress_level, root, esp))

    def _render(self, cfg, out, auto_res, log, want_rows, compress_level, root, esp):
        W, H = cfg.size(auto_res)
        u = min(W / 1920, H / 1080)
        wps = build_mod.collect_wallpapers(cfg, auto_res)
        wp = wps[0]
        log(f"[Limine 1/1] {wp.name}")
        margin = max(16, int(round(32 * u)))
        zone = (margin, margin, max(margin + 1, W - margin), max(margin + 1, H - margin))
        bg_name, stats, bg_rows, warnings = build_mod.prepare_wallpaper(
            wp, W, H, out, zone, log, want_rows=want_rows, compress_level=compress_level, sample_from_zone=True,
        )

        if getattr(cfg, "limine_icons", "default") == "cp437" and getattr(cfg, "limine_scope", "same") == "same" and not (cfg.limine_symbol or "").strip():
            warnings.append("Pick one of the 8 CP437 symbols (none is pre-selected by default).")
        elif getattr(cfg, "limine_icons", "default") == "ascii-badge" and getattr(cfg, "limine_scope", "same") == "same" and not (cfg.limine_symbol or "").strip():
            warnings.append("Choose an ASCII badge for Same-for-all mode, or switch Scope to Per OS.")

        backdrop_ext = stats.extremes()
        pal = colors.build_palette(
            cfg.colors, cfg.mode, cfg.accent or None, cfg.min_opacity / 100, stats,
            backdrop_extremes=backdrop_ext,
        )
        use_os_glyphs = getattr(cfg, "limine_icons", "default") == "pixel-glyph"
        fonts.write_cp437_bitmap(out / "font.bin", use_custom_os_glyphs=use_os_glyphs)

        paths = self.resolve_paths(root=root, esp=esp)
        blk = self.managed_block(cfg, pal, bg_name, paths["boot_uri"], (W, H))
        (out / "limine.theme.conf").write_text(blk, encoding="utf-8")

        kept_rows = bg_rows if want_rows else None
        font_scale_i, alpha, margin = self._terminal(cfg, pal, (W, H))
        # Report the same 8-bit opacity (including the terminal's lower bound)
        # used by the preview and the generated TTRRGGBB setting.
        pal.alpha = alpha / 255
        layout_meta = NS(kind="limine", x0=margin, y0=margin, pw=W - 2 * margin, ph=H - 2 * margin,
                         shadow=0, u=u, font_scale=font_scale_i, background_alpha=alpha / 255)
        info = {
            "version": 2,
            "bootloader": "limine",
            "width": W,
            "height": H,
            "layout": "limine-terminal",
            "panel_style": "term_background",
            "progress_style": "text",
            "colors": cfg.colors,
            "fonts": {"cp437": f"font.bin (8x16 @ {font_scale_i}x{font_scale_i})"},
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
            bootloader="limine", out=out, W=W, H=H, layout=layout_meta,
            palettes=[pal], fonts=info["fonts"], variants=[""], wallpapers=[wp],
            warnings=warnings, rows=kept_rows, info=info, pf2={}, config_block=blk,
        )

    def preview(self, built, cfg, out_png, selected=0, scale=1.0, entries=None, compress_level=9):
        from .. import preview as preview_mod

        return preview_mod.render_limine(
            built, cfg, out_png, selected=selected, scale=scale, entries=entries, compress_level=compress_level,
        )

    def dry_run_plan(self, cfg, root="/", esp=None, *, built=None):
        paths = self.resolve_paths(root=root, esp=esp)
        # Studio already built the dry run. Reuse its wallpaper-dependent
        # palette and exact terminal settings, including the transparency byte.
        if built is None:
            with tempfile.TemporaryDirectory() as tmp:
                built = self.build(cfg, Path(tmp) / "theme", log=lambda *_: None,
                                   root=root, esp=esp, compress_level=1)
        return {
            "bootloader": self.id,
            "name": self.name,
            "config_file": paths["cfg_file"],
            "config_block": built.config_block,
            "theme_dir": paths["theme_dst"],
            "script_path": "",
            "checks": [
                ("Adds", "Wallpaper, CP437 8x16 font.bin, and palette snippet", paths["theme_dst"]),
                ("Adds", "Managed header above first /Entry stanza in limine.conf", paths["cfg_file"]),
                ("Info", f"Limine entry markers: {cfg.limine_icons} ({cfg.limine_scope})", paths["fstype"]),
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
            raise installer.InstallError(f"Limine config not found at {cfg_file}")
        cur_raw = installer.read_efi_config(priv, self.id, paths)
        installer.confirm_timeout(cfg, opts, ask, log)

        validate_limine_markers(cfg)
        with tempfile.TemporaryDirectory() as tmp:
            built = self.build(cfg, Path(tmp) / "theme", log=log, root=root, esp=esp)
            installer.check_target(priv, self.id, cfg_file, opts)
            log("\nInstalling Limine theme ...")
            with priv.transaction(self.id, installer.efi_targets(self.id, paths)):
                priv.copytree(built.out, paths["theme_dst"])
                cur = cur_raw.decode("utf-8") if cur_raw is not None else ""
                had_backup = priv.exists(f"{cfg_file}.bak-bootloom")
                if cur_raw is not None and not had_backup and not dry:
                    priv.write(f"{cfg_file}.bak-bootloom", cur_raw, priv.file_mode(cfg_file))
                blk = (built.out / "limine.theme.conf").read_text(encoding="utf-8")
                updated = format_limine_entries(_place_block_top(strip_orig_tags(cur), blk), cfg)
                priv.write(cfg_file, updated, priv.file_mode(cfg_file))
                priv.write(
                    installer.state_path(self.id),
                    json.dumps({
                        "version": 2,
                        "bootloader": "limine",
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

        log("\nRemoving Bootloom Limine theme ...")
        with priv.transaction(self.id, installer.efi_targets(self.id, paths)):
            if cur_raw is not None:
                stripped = installer.BLOCK_RE.sub("", cur_raw.decode("utf-8"))
                restored = strip_orig_tags(stripped)
                priv.write(cfg_file, restored, priv.file_mode(cfg_file))
            priv.remove(theme_dst, tree=True)
            priv.remove(installer.state_path(self.id))
            installer.retire_legacy_state(priv, self.id)

    def doctor(self, opts=None, log=print):
        opts = dict(opts or {})
        root = opts.get("root", "/")
        esp = opts.get("esp")
        paths = self.resolve_paths(root=root, esp=esp)
        cfg_real = detect_mod.root_path(root, paths["cfg_file"])
        theme_real = detect_mod.root_path(root, paths["theme_dst"])
        items = [
            ("Limine config", cfg_real.is_file(), paths["cfg_file"]),
            ("Boot storage", True, f"{paths['mountpoint']} ({paths['fstype']})"),
            ("CP437 font.bin", (theme_real / "font.bin").is_file() and (theme_real / "font.bin").stat().st_size == 4096,
             f"{paths['theme_dst']}/font.bin"),
        ]
        if cfg_real.is_file():
            txt = cfg_real.read_text(encoding="utf-8", errors="replace")
            items.append(("Top theme block", "# >>> bootloom >>>" in txt, paths["cfg_file"]))
        for name, ok, detail in items:
            log(f"  [{'ok' if ok else '!!'}] {name:18s} {detail}")
        return all(ok for name, ok, _ in items if name != "CP437 font.bin")


BACKEND = LimineBackend()
