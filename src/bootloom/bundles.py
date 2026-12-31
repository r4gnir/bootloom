"""Shareable .bootloom / .zip theme bundles (export, safe import, and local theme library)."""
from dataclasses import replace
from datetime import datetime, timezone
import configparser
import errno
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import zipfile

from . import __version__, artwork, build, colors, config, fonts, iconpacks, icons, pngio, wallpapers

MAX_BUNDLE_BYTES = 128_000_000
MAX_MEMBERS = 4096
MAX_NOTICE_BYTES = 1_000_000
FONT_EXT = {".ttf", ".ttc", ".otf", ".pcf"}
ALLOWED_EXT = {".conf", ".json", ".md", ".txt", ".png", ".jpg", ".jpeg", ".ttf", ".otf", ".pcf", ".ttc"}
SAFE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
IMPORTED_WALL_DIR_RE = re.compile(r"imported-[a-f0-9]{64}")
REPO_ROOT = Path(__file__).resolve().parents[2]


class BundleError(Exception):
    pass


def slugify_theme_name(name):
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-_")[:48]
    return s or "bootloom-theme"


def repo_themes_dir():
    return REPO_ROOT / "themes"


def initial_design(base_dir):
    """A working first preview without writing config or extracting to a user library."""
    base = Path(base_dir).resolve()
    if not (base / "background.png").exists():
        return config.Config(base_dir=base, wallpaper="builtin:solid").validate()
    return config.Config(base_dir=base).validate()


def user_themes_dir():
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "bootloom" / "themes"


def writable_themes_dir(base_dir=None):
    """Return user-writable library dir, keeping repo/themes reserved for shipped themes."""
    if base_dir is None:
        return user_themes_dir()
    base_res = Path(base_dir).resolve()
    if base_res == REPO_ROOT.resolve():
        return user_themes_dir()
    return base_res / "themes"


def _theme_swatches(cfg, manifest=None):
    """Resolve 5 preview hex swatches (panel, text, dim, accent, sel) for theme viewer UI."""
    raw = (manifest or {}).get("swatches")
    if isinstance(raw, dict):
        keys = ("panel", "text", "dim", "accent", "sel")
        if all(isinstance(raw.get(k), str) and colors.HEX_RE.match(raw[k].strip()) for k in keys):
            return {k: colors.hexs(colors.parse_hex(raw[k])) for k in keys}

    mode = "light" if cfg.mode == "light" else "dark"
    col = (cfg.colors or "auto").strip().lower()
    if col in colors.PRESETS or col in colors.FAMILIES:
        pm, bg_h, fg_h, dm_h, ac_h, sl_h = colors.PRESETS[colors.resolve_preset(col, mode)]
        mode = pm
        bg, fg, dm, ac, sl = (colors.parse_hex(h) for h in (bg_h, fg_h, dm_h, ac_h, sl_h))
    elif mode == "light":
        bg, fg, dm, ac, sl = (240, 244, 248), (18, 24, 34), (82, 96, 114), (47, 118, 210), (208, 224, 244)
    else:
        bg, fg, dm, ac, sl = (20, 24, 32), (235, 240, 248), (146, 158, 178), (130, 176, 255), (42, 62, 92)

    if (cfg.accent or "").strip():
        try:
            ac = colors.parse_hex(cfg.accent)
        except ValueError:
            pass
    return dict(
        panel=colors.hexs(bg),
        text=colors.hexs(fg),
        dim=colors.hexs(dm),
        accent=colors.hexs(ac),
        sel=colors.hexs(sl),
    )


def _copy_if_file(spec, base_dir):
    p = Path(spec).expanduser()
    if not p.is_absolute():
        p = Path(base_dir) / p
    return p if p.is_file() else None


def _check_limits(members):
    if len(members) > MAX_MEMBERS:
        raise BundleError("too many files in theme")
    if sum(size for _, size in members) > MAX_BUNDLE_BYTES:
        raise BundleError(f"bundle exceeds {MAX_BUNDLE_BYTES // 1_000_000} MB uncompressed limit")
    for name, size in members:
        if Path(name).suffix.lower() in build.IMAGE_EXT and size > build.MAX_IMAGE_BYTES:
            raise BundleError(f"oversized image: {name}")
        if name in ("LICENSE.txt", "CREDITS.txt") and size > MAX_NOTICE_BYTES:
            raise BundleError(f"oversized notice: {name}")


def _check_image(name, source):
    try:
        if Path(name).suffix.lower() == ".png":
            if isinstance(source, bytes):
                pngio.parse_header(source[:33])
            else:
                pngio.png_size(source)
        else:
            build.jpeg_size(source)
    except (pngio.PngError, build.BuildError) as exc:
        raise BundleError(f"invalid or oversized image: {name}: {exc}") from exc


def export_bundle(cfg, out_zip, metadata=None, preview_png=None):
    """Package appearance.conf, wallpaper(s), custom icons/packs/fonts, preview.png, and manifest.json."""
    cfg.validate()
    out_zip = Path(out_zip)
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    exported = config.with_appearance(config.Config(base_dir=cfg.base_dir), cfg)
    if exported.colors.startswith(("pywal", "matugen")):
        raise BundleError("choose a portable palette before exporting")

    files = []  # list of (arcname, src_path)
    wp_path = Path(cfg.wallpaper).expanduser()
    if not wp_path.is_absolute():
        wp_path = cfg.base_dir / wp_path
    try:
        wps = build.collect_wallpapers(cfg)
    except build.BuildError as e:
        raise BundleError(str(e))
    if not cfg.wallpaper.startswith("builtin:") and wp_path.is_dir():
        for wp in wps:
            files.append((f"assets/walls/{wp.name}", wp))
        exported.wallpaper = "assets/walls"
    else:
        wp = wps[0]
        arc = f"assets/wallpaper{wp.suffix.lower()}"
        files.append((arc, wp))
        exported.wallpaper = arc

    new_icons = {}
    for cls, raw_p in cfg.icon_map.items():
        src = _copy_if_file(raw_p, cfg.base_dir)
        if not src:
            raise BundleError(f"custom icon for '{cls}' not found: {raw_p}")
        arc = f"assets/icons/{cls}.png"
        files.append((arc, src))
        new_icons[cls] = arc
    exported.icon_map = new_icons

    # Include custom icons and their accompanying notices in shared themes.
    ip_key = (cfg.icon_pack or "tela-color").strip().lower()
    if ip_key not in ("builtin", "auto") and ip_key not in iconpacks.bundled_manifest():
        try:
            pdir = iconpacks.find_pack_dir(ip_key, base_dir=cfg.base_dir)
            if pdir and pdir.is_dir():
                for f in sorted(pdir.iterdir()):
                    if f.is_file() and (f.suffix.lower() == ".png" or f.name in ("LICENSE", "SOURCE.txt", "COPYING.txt")):
                        files.append((f"assets/iconpacks/{ip_key}/{f.name}", f))
        except iconpacks.IconPackError as exc:
            raise BundleError(f"cannot package icon pack {ip_key}") from exc
        if not pdir or not any(pdir.glob("*.png")):
            raise BundleError(f"empty icon pack: {ip_key}")

    bundled_keys = set(fonts.bundled())
    for attr in ("font", "title_font"):
        spec = getattr(cfg, attr)
        if not spec:
            continue
        key = spec.strip().lower().replace(" ", "-")
        if key in bundled_keys:
            continue
        src = _copy_if_file(spec, cfg.base_dir)
        if not src or src.suffix.lower() not in FONT_EXT:
            raise BundleError(f"select a bundled font or portable font file for {attr}")
        arc = f"assets/fonts/{attr}-{src.name}"
        files.append((arc, src))
        setattr(exported, attr, arc)

    preview_bytes = None
    if preview_png is not None:
        if isinstance(preview_png, (str, Path)) and Path(preview_png).stat().st_size > build.MAX_IMAGE_BYTES:
            raise BundleError("oversized preview image")
        raw_prev = Path(preview_png).read_bytes() if isinstance(preview_png, (str, Path)) else bytes(preview_png)
        _check_image("preview.png", raw_prev)
        preview_bytes = raw_prev

    meta_in = dict(metadata or {})
    theme_name = str(meta_in.get("name") or exported.preset or out_zip.stem or "Custom Theme").strip()[:80]
    slug = slugify_theme_name(meta_in.get("slug") or theme_name)
    manifest = json.dumps(dict(
        format_version=3,
        bootloom_version=__version__,
        created_at=datetime.now(timezone.utc).isoformat(),
        name=theme_name,
        slug=slug,
        author=str(meta_in.get("author") or "").strip()[:80],
        version=str(meta_in.get("version") or "1.0.0").strip()[:32],
        description=str(meta_in.get("description") or "").strip()[:280],
        license=str(meta_in.get("license") or "Unspecified").strip()[:64],
        homepage=str(meta_in.get("homepage") or "").strip()[:160],
        tags=list(meta_in.get("tags") or []),
        layout=exported.layout,
        panel_style=exported.panel_style,
        selection=exported.selection,
        colors=exported.colors,
        mode=exported.mode,
        icon_pack=exported.icon_pack,
        icon_style=exported.icon_style,
        font=exported.font,
        swatches=_theme_swatches(exported),
        has_preview=preview_bytes is not None,
    ), indent=2) + "\n"

    meta = parse_theme_manifest(manifest)
    documents = {
        "manifest.json": manifest.encode(),
        "appearance.conf": config.dump(exported, appearance=True).encode(),
        "LICENSE.txt": (str(meta_in.get("license_text") or meta["license"]) + "\n").encode(),
        "CREDITS.txt": (str(meta_in.get("credits") or meta["author"] or "Creator unspecified") + "\n").encode(),
    }
    if any(not documents[n].decode().strip() for n in ("LICENSE.txt", "CREDITS.txt")):
        raise BundleError("empty license or credits")
    documents["CREDITS.txt"] += artwork.credits(wps).encode()
    if preview_bytes is not None:
        documents["preview.png"] = preview_bytes
    sizes = [(name, len(data)) for name, data in documents.items()]
    sizes.extend((name, src.stat().st_size) for name, src in files)
    _check_limits(sizes)
    destination = out_zip.resolve()
    if out_zip.is_symlink() or any(src.resolve() == destination for _, src in files):
        raise BundleError("choose an archive path separate from the source assets")
    # Keep the previous archive until the complete new one passes the import checks.
    with tempfile.TemporaryDirectory(dir=out_zip.parent, prefix=".bootloom-export-") as tmp:
        staged = Path(tmp) / "export.zip"
        with zipfile.ZipFile(staged, "x", compression=zipfile.ZIP_DEFLATED) as zf:
            for name, data in documents.items():
                zf.writestr(name, data, compress_type=zipfile.ZIP_STORED if name == "preview.png" else None)
            for arc, src in files:
                image = Path(arc).suffix.lower() in build.IMAGE_EXT
                if image:
                    _check_image(arc, src)
                zf.write(src, arcname=arc, compress_type=zipfile.ZIP_STORED if image else None)
        if staged.stat().st_size > MAX_BUNDLE_BYTES:
            raise BundleError("finished archive exceeds size limit")
        with zipfile.ZipFile(staged) as zf:
            _validated_zip_entries(zf, Path(tmp) / "check")
        os.replace(staged, out_zip)
    return out_zip


def _safe_member_path(target_dir, member_name):
    if member_name.startswith("/") or "\\" in member_name:
        raise BundleError(f"unsafe path in bundle: {member_name}")
    parts = PurePosixPath(member_name).parts
    if not parts or any(p in ("..", "", ".") for p in parts):
        raise BundleError(f"unsafe path traversal in bundle: {member_name}")
    dest = (target_dir / PurePosixPath(*parts)).resolve()
    root = target_dir.resolve()
    if root != dest and root not in dest.parents:
        raise BundleError(f"unsafe path escapes target directory: {member_name}")
    if dest.name != "LICENSE" and dest.suffix.lower() not in ALLOWED_EXT:
        raise BundleError(f"disallowed file type in bundle: {member_name}")
    return dest


def _validated_zip_entries(zf, target_dir):
    infos = zf.infolist()
    _check_limits([(i.filename, i.file_size) for i in infos])
    if any(i.flag_bits & 1 for i in infos):
        raise BundleError("encrypted archive member")
    seen = set()
    entries = []
    for info in infos:
        # Reject symlinks (Unix mode 0o120000 in external_attr >> 16)
        mode = (info.external_attr >> 16) & 0o170000
        if mode == 0o120000:
            raise BundleError(f"symlinks are not allowed in bundles: {info.filename}")
        key = info.filename.rstrip("/")
        if "\\" in key or any(p in ("", ".", "..") for p in key.split("/")) or key.casefold() in seen:
            raise BundleError("duplicate or invalid archive member")
        seen.add(key.casefold())
        if info.is_dir():
            continue
        dest = _safe_member_path(target_dir, info.filename)
        entries.append((info, dest))
    if len({"theme.conf", "appearance.conf"} & seen) != 1:
        raise BundleError("expected one root appearance.conf or legacy theme.conf")
    return entries


def _conf_name(man):
    return "appearance.conf" if man.get("format_version") == 3 else "theme.conf"


def _read_design(text, base, man, *, normalize_title=False):
    if man.get("format_version") == 3:
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read_string(text)
        except configparser.Error as exc:
            raise BundleError(f"invalid appearance: {exc}") from exc
        if (parser.defaults() or set(parser.sections()) - {"theme", "icons"} or
                "theme" not in parser or "resolution" in parser["theme"]):
            raise BundleError("only appearance settings belong in a v3 theme")
    try:
        cfg = config.parse(text, base_dir=base)
    except config.ConfigError as exc:
        if not (normalize_title and exc.field == "title"):
            raise
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(text)
        if parser.has_option("theme", "title"):
            parser.set("theme", "title", config.normalize_legacy_title(parser.get("theme", "title")))
        import io
        buf = io.StringIO()
        parser.write(buf)
        cfg = config.parse(buf.getvalue(), base_dir=base)
    if cfg.colors.startswith(("pywal", "matugen")):
        raise BundleError("local palette references are not portable")
    return config.with_appearance(config.Config(base_dir=base), cfg)


def _validate_assets(root, cfg):
    def asset(spec, suffixes, folder=False):
        spec = str(spec)
        if not spec or spec.startswith(("/", "~")) or "\\" in spec or ".." in spec.split("/"):
            raise BundleError("invalid portable asset reference")
        target = (root / spec).resolve()
        if root.resolve() not in target.parents:
            raise BundleError("asset escapes the imported theme")
        if folder and target.is_dir():
            images = [p for p in target.iterdir() if p.suffix.lower() in suffixes]
            if not 1 <= len(images) <= build.MAX_WALLPAPERS:
                raise BundleError("empty or oversized wallpaper folder")
            for image in images:
                asset(image.relative_to(root.resolve()).as_posix(), suffixes)
            return
        if not target.is_file() or target.suffix.lower() not in suffixes:
            raise BundleError(f"missing or invalid bundled asset: {spec}")
        if target.suffix.lower() in build.IMAGE_EXT:
            _check_limits([(spec, target.stat().st_size)])
            _check_image(spec, target)

    asset(cfg.wallpaper, build.IMAGE_EXT, True)
    for icon in cfg.icon_map.values():
        asset(icon, {".png"})
    for font in (cfg.font, cfg.title_font):
        if font and font.lower().replace(" ", "-") not in fonts.bundled():
            asset(font, FONT_EXT)
    if cfg.icon_pack not in ("auto", "builtin") and cfg.icon_pack not in iconpacks.bundled_manifest():
        if not any(any((root / folder / cfg.icon_pack).glob("*.png")) for folder in ("assets/iconpacks", "iconpacks")):
            raise BundleError("custom icon pack is missing from this theme")


def import_bundle(zip_path, target_dir):
    """Validate in isolation, then publish a complete theme into a new or empty directory."""
    src, target = Path(zip_path), Path(target_dir)
    if not src.is_file() or src.stat().st_size > MAX_BUNDLE_BYTES:
        raise BundleError("bundle missing or exceeds size limit")
    if target.is_symlink() or (target.exists() and (not target.is_dir() or any(target.iterdir()))):
        raise BundleError("destination already contains files, choose a new theme name or empty directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".bootloom-import-") as tmp:
            stage = Path(tmp) / "validated"
            stage.mkdir()
            with zipfile.ZipFile(src) as zf:
                for info, dest in _validated_zip_entries(zf, stage):
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info) as stream, dest.open("xb") as out:
                        shutil.copyfileobj(stream, out, 65536)
                    if dest.suffix.lower() in build.IMAGE_EXT:
                        _check_image(info.filename, dest)
            mp = stage / "manifest.json"
            man = parse_theme_manifest(mp.read_text(encoding="utf-8")) if mp.exists() else {}
            if man.get("format_version") == 3:
                for name in ("LICENSE.txt", "CREDITS.txt"):
                    notice = stage / name
                    if (not notice.is_file() or notice.stat().st_size > MAX_NOTICE_BYTES or
                            not notice.read_text(encoding="utf-8").strip()):
                        raise BundleError(f"missing or invalid {name}")
            conf = stage / _conf_name(man)
            if not conf.is_file():
                raise BundleError("manifest version and configuration filename disagree")
            cfg = _read_design(conf.read_text(encoding="utf-8"), stage, man)
            _validate_assets(stage, cfg)
            if (stage / "preview.png").exists():
                pngio.png_size(stage / "preview.png")
            if conf.name == "theme.conf":
                # Strip boot policy even when the extracted legacy config is opened directly.
                conf.write_text(config.dump(cfg, appearance=True), encoding="utf-8")
            os.replace(stage, target)
            return replace(cfg, base_dir=target.resolve()), target / conf.name
    except (zipfile.BadZipFile, config.ConfigError, UnicodeError, pngio.PngError, OSError) as exc:
        raise BundleError(f"cannot import theme: {exc}") from exc


def _build_theme_entry(cfg, man, fallback_name, has_preview, *, builtin=False, dir_path=None, archive_path=None):
    slug = slugify_theme_name(man.get("slug") or fallback_name)
    name = str(man.get("name") or fallback_name.replace("-", " ").title()).strip()
    return dict(
        slug=slug,
        name=name,
        author=str(man.get("author") or "").strip(),
        version=str(man.get("version") or "1.0.0").strip(),
        description=str(man.get("description") or "").strip(),
        license=str(man.get("license") or "").strip(),
        homepage=str(man.get("homepage") or "").strip(),
        tags=[str(t).strip() for t in (man.get("tags") or []) if str(t).strip()],
        layout=cfg.layout,
        panel_style=cfg.panel_style,
        selection=cfg.selection,
        colors=cfg.colors,
        mode=cfg.mode,
        icon_pack=cfg.icon_pack,
        icon_style=cfg.icon_style,
        font=cfg.font,
        bootloader=cfg.bootloader,
        swatches=_theme_swatches(cfg, man),
        has_preview=bool(has_preview),
        builtin=bool(builtin),
        source="repo" if builtin else "user",
        modified=(dir_path or archive_path).stat().st_mtime,
        dir=dir_path,
        archive_path=archive_path,
        conf_path=(dir_path / _conf_name(man)) if dir_path is not None else None,
    )


def parse_theme_manifest(text):
    try:
        manifest = json.loads(text)
    except ValueError as exc:
        raise BundleError("invalid theme manifest JSON") from exc
    if not isinstance(manifest, dict):
        raise BundleError("theme manifest must be a JSON object")
    if manifest.get("slug") is not None and not isinstance(manifest["slug"], str):
        raise BundleError("theme manifest slug must be a string")
    if manifest.get("tags") is not None and not isinstance(manifest["tags"], list):
        raise BundleError("theme manifest tags must be a list")
    version = manifest.get("format_version", 2)
    if type(version) is not int or version not in (2, 3):
        raise BundleError("unsupported theme format version")
    for key in ("name", "author", "description", "license", "version", "homepage"):
        if key in manifest and not isinstance(manifest[key], str):
            raise BundleError(f"invalid manifest {key}")
    if any(not isinstance(t, str) for t in manifest.get("tags") or []):
        raise BundleError("theme tags must contain strings")
    license_id = manifest.get("license", "")
    if version == 3 and (not license_id.strip() or len(license_id) > 64 or not license_id.isprintable()):
        raise BundleError("invalid or missing license metadata")
    return manifest


def _read_theme_dir(theme_dir, builtin):
    tdir = Path(theme_dir)
    mp = tdir / "manifest.json"
    if builtin and (tdir.is_symlink() or mp.is_symlink()):
        raise BundleError("linked catalog entry")
    man = parse_theme_manifest(mp.read_text(encoding="utf-8")) if mp.is_file() else {}
    conf = tdir / _conf_name(man)
    if builtin and (conf.is_symlink() or (tdir / "preview.png").is_symlink()):
        raise BundleError("linked catalog file")
    cfg = _read_design(conf.read_text(encoding="utf-8"), tdir, man, normalize_title=not builtin)
    entry = _build_theme_entry(
        cfg, man, tdir.name, (tdir / "preview.png").is_file(),
        builtin=builtin, dir_path=tdir,
    )
    if builtin and man.get("bootloader") == "grub" and man.get("format_version") == 3:
        # Shipped themes reference the shared artwork directly. Imported archives
        # still have to contain all their own assets and never acquire this flag.
        if (entry["slug"] != tdir.name or cfg.wallpaper != "builtin:" + tdir.name
                or not artwork.catalog().get(tdir.name, {}).get("folder")
                or cfg.icon_map or cfg.icon_pack != "builtin"
                or cfg.font not in fonts.bundled() or (cfg.title_font and cfg.title_font not in fonts.bundled())):
            raise BundleError("invalid GRUB catalog assets")
        entry["bootloader"] = "grub"
        if entry["has_preview"]:
            entry["modified"] = (tdir / "preview.png").stat().st_mtime
        if man.get("preview_mode") in ("light", "dark"):
            entry["mode"] = man["preview_mode"]
        entry["preview_opacity"] = man.get("preview_opacity")
    return entry, cfg


def read_theme_manifest(theme_dir, builtin=False):
    """Read metadata from an unpacked theme directory."""
    return _read_theme_dir(theme_dir, builtin)[0]


def find_local_theme(slug, base_dir=None):
    """Look up a gallery card without scanning every archive for each thumbnail."""
    if not SAFE_SLUG_RE.fullmatch(slug):
        return None
    folder = repo_themes_dir() / slug
    if (folder / "appearance.conf").is_file():
        try:
            entry = read_theme_manifest(folder, builtin=True)
            if entry["slug"] == slug:
                return entry
        except (config.ConfigError, BundleError, OSError, UnicodeDecodeError):
            pass
    return next((t for t in list_local_themes(base_dir) if t["slug"] == slug), None)


def read_grub_appearance(folder):
    """Validate a catalog design before resolving its wallpaper."""
    entry, cfg = _read_theme_dir(folder, builtin=True)
    if entry["bootloader"] != "grub":
        raise BundleError("Not a shipped GRUB theme")
    return cfg


def grub_theme(slug):
    """Resolve a shipped appearance by exact key, independent of personal libraries."""
    root = repo_themes_dir()
    if not SAFE_SLUG_RE.fullmatch(slug) or root.is_symlink() or not (root / slug).is_dir():
        raise BundleError("Unknown GRUB theme. Run ./bootloom theme list to see the collection.")
    cfg = read_grub_appearance(root / slug)
    artwork.image(slug)
    return cfg


def read_theme_archive_manifest(zip_path, builtin=False):
    """Inspect a packed .bootloom/.zip theme archive safely without extracting to disk."""
    zp = Path(zip_path)
    if zp.stat().st_size > MAX_BUNDLE_BYTES:
        raise BundleError(f"bundle exceeds {MAX_BUNDLE_BYTES // 1_000_000} MB limit")
    with zipfile.ZipFile(zp, "r") as zf:
        entries = _validated_zip_entries(zf, zp.parent / "__preview_check__")
        names = {info.filename for info, _ in entries}
        man = {}
        if "manifest.json" in names:
            man = parse_theme_manifest(zf.read("manifest.json").decode("utf-8"))
        if _conf_name(man) not in names:
            raise BundleError("manifest version and configuration filename disagree")
        conf_text = zf.read(_conf_name(man)).decode("utf-8")
        if any(n.startswith("assets/iconpacks/") for n in names):
            with tempfile.TemporaryDirectory(prefix="bootloom-scan-") as tmp:
                troot = Path(tmp)
                for info, _ in entries:
                    if info.filename.startswith("assets/iconpacks/"):
                        dest = _safe_member_path(troot, info.filename)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(zf.read(info))
                cfg = _read_design(conf_text, troot, man, normalize_title=not builtin)
        else:
            cfg = _read_design(conf_text, zp.parent, man, normalize_title=not builtin)
        return _build_theme_entry(
            cfg, man, zp.stem, "preview.png" in names,
            builtin=builtin, archive_path=zp,
        )


def read_theme_preview_bytes(theme_entry):
    """Return raw preview.png bytes for an unpacked folder or packed .bootloom archive."""
    if not theme_entry or not theme_entry.get("has_preview"):
        return None
    if theme_entry.get("archive_path"):
        zp = Path(theme_entry["archive_path"])
        try:
            with zipfile.ZipFile(zp, "r") as zf:
                return zf.read("preview.png")
        except (OSError, KeyError, zipfile.BadZipFile):
            return None
    if theme_entry.get("dir"):
        p = Path(theme_entry["dir"]) / "preview.png"
        return p.read_bytes() if p.is_file() else None
    return None


def list_local_themes(base_dir=None, *, builtin_only=False):
    """List repo prebuilt themes plus user XDG and optional <base_dir>/themes libraries."""
    found = {}
    roots = [(repo_themes_dir(), True)]
    if not builtin_only:
        roots.append((user_themes_dir(), False))
        if base_dir is not None:
            roots.append((Path(base_dir) / "themes", False))

    seen_roots = set()
    for root, is_builtin in roots:
        if not root or not root.is_dir():
            continue
        res = root.resolve()
        if res in seen_roots:
            continue
        seen_roots.add(res)
        for item in sorted(root.iterdir()):
            if item.name.startswith("."):
                continue
            try:
                if item.is_dir() and any((item / n).is_file() for n in ("theme.conf", "appearance.conf")):
                    info = read_theme_manifest(item, builtin=is_builtin)
                    found.setdefault(info["slug"], info)
                elif item.is_file() and item.suffix.lower() in (".bootloom", ".zip"):
                    info = read_theme_archive_manifest(item, builtin=is_builtin)
                    found.setdefault(info["slug"], info)
            except (config.ConfigError, BundleError, OSError, zipfile.BadZipFile, UnicodeDecodeError):
                continue
    return sorted(found.values(), key=lambda x: (not x["builtin"], x["name"].lower()))


def save_theme_to_library(cfg, dest_root, metadata=None, preview_png=None, *, overwrite=False):
    """Package `cfg` and save unpacked into `<dest_root>/<slug>/` for 1-click re-apply."""
    import uuid
    root = Path(dest_root)
    if root.resolve() == repo_themes_dir().resolve():
        raise BundleError("cannot save into built-in repo themes directory")
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bootloom-save-") as tmp:
        zp = Path(tmp) / "theme.bootloom"
        export_bundle(cfg, zp, metadata=metadata, preview_png=preview_png)
        slug = slugify_theme_name((metadata or {}).get("slug") or (metadata or {}).get("name") or "custom-theme")
        if overwrite and (repo_themes_dir() / slug).exists():
            raise BundleError("built-in repo themes cannot be overwritten")
        target = root / slug
        if target.exists() and not overwrite:
            raise BundleError("theme name already exists, choose a new name")
        if not target.exists():
            import_bundle(zp, target)
            return read_theme_manifest(target)
        stage = root / f".bootloom-stage-{uuid.uuid4().hex}"
        backup = root / f".bootloom-backup-{uuid.uuid4().hex}"
        try:
            import_bundle(zp, stage)
            os.replace(target, backup) if target.is_file() else target.rename(backup)
            try:
                stage.rename(target)
            except BaseException:
                backup.rename(target)
                raise
            shutil.rmtree(backup) if backup.is_dir() else backup.unlink()
        finally:
            if stage.exists():
                shutil.rmtree(stage) if stage.is_dir() else stage.unlink()
        return read_theme_manifest(target)


def _copy_imported_wallpapers(source, walls_dir):
    is_folder = source.is_dir()
    images = [source]
    if is_folder:
        images = sorted(f for f in source.iterdir() if f.is_file() and f.suffix.lower() in build.IMAGE_EXT)
    if not images:
        raise BundleError("theme wallpaper folder contains no images")
    walls_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".bootloom-wallpapers-", dir=walls_dir) as temp:
        staging = Path(temp) / "wallpapers"
        staging.mkdir()
        digest = hashlib.sha256()
        for image in images:
            name = wallpapers.SAFE_FILE_RE.sub("_", image.stem).strip("._") or "wallpaper"
            copied = staging / (name + image.suffix.lower())
            index = 2
            while copied.exists():
                copied = staging / f"{name}-{index}{image.suffix.lower()}"
                index += 1
            shutil.copy2(image, copied)
            file_digest = hashlib.sha256()
            with copied.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1 << 20), b""):
                    file_digest.update(chunk)
            digest.update(copied.name.encode("ascii") + b"\0" + file_digest.digest())
        target = walls_dir / f"imported-{digest.hexdigest()}"
        # Publish the complete set at once. Concurrent imports of the same set reuse it.
        try:
            staging.rename(target)
        except OSError as exc:
            if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY) or target.is_symlink() or not target.is_dir():
                raise
        return target if is_folder else target / copied.name


def apply_imported_theme_assets(src_dir, imported_cfg, dest_base_dir):
    """Copy portable assets/ (wallpapers, custom icons, fonts, custom icon packs) into workspace."""
    src_dir = Path(src_dir).resolve()
    dest = Path(dest_base_dir)
    _validate_assets(src_dir, imported_cfg)

    def _safe_src(rel):
        s = str(rel or "").strip()
        if not s or Path(s).is_absolute():
            return None
        cand = (src_dir / s).resolve()
        return cand if (cand != src_dir and src_dir in cand.parents) else None

    def copy_unique(src, folder, filename):
        folder.mkdir(parents=True, exist_ok=True)
        name = filename
        if (folder / name).exists():
            name = hashlib.sha256(src.read_bytes()).hexdigest() + "-" + filename
        dst = folder / name
        if dst.exists():
            if dst.is_symlink() or dst.read_bytes() != src.read_bytes():
                raise BundleError("conflicting imported asset")
        else:
            with src.open("rb") as inp, dst.open("xb") as out:
                shutil.copyfileobj(inp, out)
        return dst.relative_to(dest).as_posix()

    updated = replace(imported_cfg, base_dir=dest)
    wp_spec = str(updated.wallpaper or "").strip()
    src_wp = _safe_src(wp_spec)
    if src_wp is not None and (src_wp.is_dir() or src_wp.is_file()):
        copied = _copy_imported_wallpapers(src_wp, dest / "walls")
        updated.wallpaper = copied.relative_to(dest).as_posix()

    new_imap = {}
    for cls, spec in updated.icon_map.items():
        src_ic = _safe_src(spec)
        if src_ic is not None and src_ic.is_file():
            d_ic = dest / "custom_icons"
            d_ic.mkdir(parents=True, exist_ok=True)
            safe_n = wallpapers.SAFE_FILE_RE.sub("_", src_ic.name).strip("._") or f"{cls}.png"
            new_imap[cls] = copy_unique(src_ic, d_ic, safe_n)
            continue
        new_imap[cls] = spec
    updated.icon_map = new_imap

    for attr in ("font", "title_font"):
        src_f = _safe_src(getattr(updated, attr) or "")
        if src_f is not None and src_f.is_file():
            d_f = dest / "custom_fonts"
            d_f.mkdir(parents=True, exist_ok=True)
            safe_n = wallpapers.SAFE_FILE_RE.sub("_", src_f.name).strip("._") or "custom.ttf"
            setattr(updated, attr, copy_unique(src_f, d_f, safe_n))

    key = updated.icon_pack
    if key not in ("auto", "builtin") and key not in iconpacks.bundled_manifest():
        source = next(src_dir / path / key for path in ("assets/iconpacks", "iconpacks")
                      if (src_dir / path / key).is_dir())
        folder = dest / "iconpacks"
        folder.mkdir(parents=True, exist_ok=True)
        if key in iconpacks.available(dest) or (folder / key).exists():
            digest = hashlib.sha256()
            for f in sorted(source.iterdir()):
                if f.is_file():
                    digest.update(f.name.encode())
                    digest.update(hashlib.sha256(f.read_bytes()).digest())
            key = key[:44] + "-" + digest.hexdigest()[:16]
        target = folder / key
        if target.exists():
            if target.is_symlink() or any(not (target / f.name).is_file() or
                                         (target / f.name).read_bytes() != f.read_bytes()
                                         for f in source.iterdir() if f.is_file()):
                raise BundleError("icon pack collision")
        else:
            shutil.copytree(source, target)
        updated.icon_pack = key
    return updated.validate()


def apply_theme_entry(theme_entry, dest_base_dir):
    """Apply either an unpacked directory theme or a packed .bootloom/.zip archive into dest_base_dir."""
    if theme_entry.get("builtin") and theme_entry.get("bootloader") == "grub":
        return replace(grub_theme(theme_entry["slug"]), base_dir=Path(dest_base_dir))
    if theme_entry.get("archive_path"):
        with tempfile.TemporaryDirectory(prefix="bootloom-apply-") as tmp:
            exdir = Path(tmp) / "unpacked"
            tcfg, _ = import_bundle(theme_entry["archive_path"], exdir)
            return apply_imported_theme_assets(exdir, tcfg, dest_base_dir)
    if theme_entry.get("builtin"):
        tcfg = config.with_appearance(config.Config(base_dir=theme_entry["dir"]), config.load(theme_entry["conf_path"]))
    else:
        _, tcfg = _read_theme_dir(theme_entry["dir"], builtin=False)
    return apply_imported_theme_assets(theme_entry["dir"], tcfg, dest_base_dir)


def delete_user_theme(slug, base_dir=None):
    """Delete a user-saved/imported theme; refuse removing built-in repo themes."""
    if not SAFE_SLUG_RE.match(slug):
        raise BundleError("invalid theme slug")
    match = next((t for t in list_local_themes(base_dir) if t["slug"] == slug), None)
    if match and match.get("builtin"):
        raise BundleError("built-in repo themes cannot be removed")
    for root in {user_themes_dir().resolve(), writable_themes_dir(base_dir).resolve()}:
        if root == repo_themes_dir().resolve() or not root.is_dir():
            continue
        for cand in (root / slug, root / f"{slug}.bootloom", root / f"{slug}.zip"):
            c_res = cand.resolve()
            if c_res.parent == root:
                if c_res.is_dir():
                    shutil.rmtree(c_res)
                elif c_res.is_file():
                    c_res.unlink()
