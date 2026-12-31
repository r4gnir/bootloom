"""Command line interface: bootloom <command>."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from . import (__version__, artwork, bootloaders, build, bundles, colors, config, distro, errors, fonts, iconpacks, icons,
               github, installer, layouts, presets, wallpapers)

HERE = Path(__file__).resolve().parent.parent.parent

DESCRIPTION = """\
Bootloom multi-bootloader theme customizer & visual builder (GRUB2, rEFInd, Limine v8+; stdlib only).

  detect      detect firmware, ESP, and active bootloader (GRUB2, rEFInd, Limine, or unsupported)
  studio      open the local browser customizer UI (no root needed)
  theme       list or install built-in GRUB themes locally or from GitHub
  init        create theme.conf (supports --preset, --defaults, and guided prompts)
  presets     list curated starter theme packs
  preview     render preview.png (or --qemu to boot real GRUB2 in QEMU)
  build       build the theme into ./build/bootloom without installing
  install     build + install (--dry-run shows every change safely first)
  recover     restore the GRUB setup saved before the last local installation
  apply       re-apply configuration / regenerate boot files
  icons       list, browse, or download GRUB2 & rEFInd icon packs
  wallpapers  list included wallpapers or browse and download from GitHub
  export      package your theme + wallpaper + cover preview into .bootloom / .zip
  import      extract & validate a shared/downloaded .bootloom or .zip theme
  password    lock GRUB2 'e' and 'c' keys behind a password (--remove to undo)
  uninstall   remove everything that install added
  doctor      check bootloader compatibility, fonts, mounts, backups, and boot safety
  fonts       list the bundled fonts
"""


def _ask_choice(title, options, default):
    print(f"\n{title}")
    for i, o in enumerate(options, 1):
        print(f"  {i:2}) {o}{'   (default)' if o == default else ''}")
    raw = input("Number or name [Enter = default]: ").strip()
    if not raw:
        return default
    if raw.isdigit() and 1 <= int(raw) <= len(options):
        return options[int(raw) - 1]
    if raw in options:
        return raw
    print("Not understood, using the default.")
    return default


def wizard(cfg):
    print("Answer a few questions (Enter keeps the default). Everything is saved to theme.conf; "
          "or run `./bootloom studio` for a live visual browser editor.")
    pack_opts = ["(custom)"] + sorted(presets.STARTER_PACKS)
    pick_pack = _ask_choice("Starter preset (1-click vibe, or custom):", pack_opts, "(custom)")
    if pick_pack != "(custom)":
        presets.apply_pack(cfg, pick_pack)
    else:
        cfg.layout = _ask_choice("Menu layout:", list(config.LAYOUTS), cfg.layout)
        cfg.panel_style = _ask_choice("Panel material:", list(config.PANEL_STYLES), cfg.panel_style)
        cfg.colors = _ask_choice("Colors (auto = taken from your wallpaper):",
                                 ["auto"] + sorted(colors.FAMILIES),
                                 cfg.colors if cfg.colors in ["auto"] + list(colors.FAMILIES) else "auto")
        cfg.font = _ask_choice("Font (bundled with this project):", sorted(fonts.bundled()), cfg.font)
        cfg.selection = _ask_choice("Selection style:", list(config.SELECTIONS), cfg.selection)
        pack_choices = sorted(k for k in iconpacks.available() if k != "builtin") + ["builtin"]
        cfg.icon_pack = _ask_choice("Icon pack:", pack_choices, cfg.icon_pack)
        cfg.icon_style = _ask_choice("Icon style:", list(icons.STYLES), cfg.icon_style)
        cfg.progress_style = _ask_choice("Countdown timer:", list(config.PROGRESS_STYLES), cfg.progress_style)

    while True:
        t = input(f"\nTitle text [{cfg.title}] (max {config.TITLE_MAX_LEN} chars, - for none): ").strip()
        if t == "-":
            cfg.title = ""
            break
        if not t:
            break
        if config.SAFE_TITLE_RE.fullmatch(t):
            cfg.title = t
            break
        print(f"Title must be at most {config.TITLE_MAX_LEN} characters ({config.TITLE_ALLOWED_DESC}).")

    os_prober = input("\nDual-booting Windows or another OS (enable os-prober)? [y/N]: ").strip().lower()
    if os_prober in ("y", "yes"):
        cfg.enable_os_prober = True

    entries = distro.list_menu_entries()
    top = [e for e in entries if e["top_level"]]
    if top:
        print("\nDetected OS entries on this machine:")
        for e in top[:8]:
            print(f"  [{e['index']}] {e['title']}")
        de = input(f"Default boot entry index or name [{cfg.default_entry}]: ").strip()
        if de:
            cfg.default_entry = de
    return cfg


def load_cfg(args, need_file=False):
    path = Path(args.conf)
    if path.is_file():
        cfg = config.load(path)
    else:
        if need_file:
            raise config.ConfigError(f"{path} not found. Create it with: bootloom init")
        cfg = bundles.initial_design(path.resolve().parent)
    if getattr(args, "preset", None):
        presets.apply_pack(cfg, args.preset)
    for item in getattr(args, "set", None) or []:
        if "=" not in item:
            raise config.ConfigError(f"--set needs key=value, got '{item}'")
        k, v = item.split("=", 1)
        config.set_option(cfg, k, v)
    if getattr(args, "wallpaper", None):
        cfg.wallpaper = (args.wallpaper if args.wallpaper.startswith("builtin:")
                         else str(Path(args.wallpaper).expanduser().resolve()))
        cfg.validate()
    return cfg


def cmd_fonts(args):
    reg = fonts.bundled()
    print(f"{len(reg)} bundled fonts (set font = <key> in theme.conf):\n")
    for k, v in sorted(reg.items()):
        print(f"  {k:18} {v['family']:18} {v['license']}")
    print("\nOr use  font = system:Family Name  /  font = /path/to/Font.ttf")
    return 0


def cmd_presets(args):
    print(f"{len(presets.STARTER_PACKS)} curated starter packs (use `bootloom init --preset <name>` or `--set preset=<name>`):\n")
    for k, v in sorted(presets.STARTER_PACKS.items()):
        print(f"  {k:18} {v['description']}")
    return 0


def cmd_theme_list(args):
    print("GRUB themes  ·  append --dry-run to inspect an installation\n")
    for item in bundles.list_local_themes(builtin_only=True):
        if item["bootloader"] == "grub":
            command = (github.install_command(item["slug"]) if getattr(args, "github", False)
                       else f"./bootloom theme install {item['slug']}")
            print(f"  {item['name']:18} {item['layout']:14} {item['selection']:11} {command}")
    return 0


def cmd_theme_install(args):
    conf = Path(args.conf)
    current = config.load(conf) if conf.is_file() else config.Config(resolution="auto")
    with github.theme_source(args.theme) as (slug, design):
        cfg = config.with_appearance(current, design)
        cfg.bootloader = "grub"
        if args.resolution:
            config.set_option(cfg, "resolution", args.resolution)
        print(f"GRUB theme: {slug} ({cfg.layout}, {cfg.selection}, resolution {cfg.resolution})")
        if not _confirm_install(args, cfg):
            return 1
        installer.install(cfg, dict(bootloader="grub", root=args.root, dry_run=args.dry_run,
                                    yes=args.yes, no_regen=args.no_regen), ask=sys.stdin.isatty())
    return 0


def cmd_detect(args):
    rep = bootloaders.detect(root=args.root)
    if args.json:
        print(json.dumps(rep.to_dict(), indent=2))
        return 0
    print(f"Firmware: {rep.firmware.upper()}")
    if rep.efi_vars.get("loader_info"):
        print(f"EFI LoaderInfo: {rep.efi_vars['loader_info']}")
    if rep.efi_vars.get("boot_paths"):
        bnum = rep.efi_vars.get("boot_current")
        tag = f"Boot{bnum:04X}" if bnum is not None else "BootCurrent"
        print(f"EFI {tag}: {', '.join(rep.efi_vars['boot_paths'])}")
    if rep.esps:
        print("ESPs: " + ", ".join(f"{e['mountpoint']} ({e['fstype']})" for e in rep.esps))
    if not rep.candidates:
        print("\n" + rep.message)
        return 0
    print("\nDetected bootloaders (ranked by active runtime signals):")
    for i, c in enumerate(rep.candidates, 1):
        status = "SUPPORTED" if c.supported else "NOT SUPPORTED"
        mark = "*" if (rep.active and rep.active.id == c.id) else " "
        print(f"  {mark} {i}. {c.name:20s} [{status}]  ({c.confidence}, score {c.score})")
        for ev in c.evidence[:3]:
            print(f"       - {ev}")
    print("\n" + rep.message)
    return 0


def cmd_studio(args):
    from . import studio
    studio.serve(conf_path=args.conf, port=args.port, open_browser=not args.no_open, root=args.root)
    return 0


def cmd_init(args):
    path = Path(args.conf)
    if path.exists() and not args.force:
        print(f"{path} already exists (use --force to overwrite).")
        return 1
    cfg = bundles.initial_design(path.resolve().parent)
    if args.preset:
        presets.apply_pack(cfg, args.preset)
    elif sys.stdin.isatty() and not args.defaults:
        cfg = wizard(cfg)
    cfg.validate()
    path.write_text(config.dump(cfg), encoding="utf-8")
    print(f"Wrote {path}. Wallpaper: {cfg.wallpaper}")
    return 0


def _auto_res():
    return distro.detect_resolution() or (1920, 1080)


def cmd_build(args):
    cfg = load_cfg(args)
    out = Path(args.out)
    res = build.build(
        cfg, out, _auto_res(),
        bootloader=getattr(args, "bootloader", None),
        root=getattr(args, "root", "/"),
        esp=getattr(args, "esp", None),
    )
    for w in res.warnings:
        print("note:", w)
    p = res.palettes[0]
    print(f"Built {out}  ({res.bootloader}, {res.W}x{res.H}, layout {res.info['layout']}/{res.info['panel_style']}, "
          f"colors {p.name}/{p.mode}, panel opacity {round(p.alpha * 100)}%)")
    return 0


def cmd_preview(args):
    from . import preview, qemu_preview
    cfg = load_cfg(args)
    with tempfile.TemporaryDirectory(prefix="bootloom-preview-") as tmp:
        tdir = Path(tmp) / "bootloom"
        res = build.build(
            cfg, tdir, _auto_res(), want_rows=not args.qemu, log=lambda *a: None,
            bootloader=getattr(args, "bootloader", None),
            root=getattr(args, "root", "/"),
            esp=getattr(args, "esp", None),
        )
        if not args.qemu:
            preview.load_jpeg_preview(res, tmp)
        elif res.bootloader != "grub":
            raise qemu_preview.QemuPreviewError("QEMU live preview (--qemu) supports GRUB2 builds only.")
        for w in res.warnings:
            print("note:", w)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        if args.qemu:
            keys = ",".join(["down"] * max(0, args.select))
            out = qemu_preview.render_qemu_shot(tdir, args.out, res=f"{res.W}x{res.H}", keys=keys)
            print(f"Real GRUB2 QEMU screenshot written to {out}")
        else:
            out = preview.render(res, cfg, args.out, selected=args.select, scale=args.scale)
            p = res.palettes[0]
            print(f"Preview written to {out}  ({res.bootloader}, colors {p.name}/{p.mode}, panel opacity {round(p.alpha * 100)}%)")
            if len(res.wallpapers) > 1:
                print(f"Only the first wallpaper is previewed; {len(res.wallpapers)} will be installed.")
    return 0


def _confirm_install(args, cfg):
    if args.dry_run or args.yes:
        return True
    chosen = getattr(args, "bootloader", None) or cfg.bootloader
    if chosen == "auto":
        active = bootloaders.detect(root=args.root).active
        chosen = active.id if active else None
    if chosen == "grub":
        from . import grub_recovery
        priv = installer.Priv(args.root, dry=True)
        installer.check_grub_conflicts(priv)
        print("Bootloom will save the current GRUB menu, settings and managed theme before switching.")
        try:
            if grub_recovery.available(priv):
                print("A successful install replaces your previous recovery point.")
        except (PermissionError, installer.InstallError):
            print("Note: could not inspect the existing recovery point without sudo.")
    print("This will install the theme into your bootloader (use --dry-run first to see every change).")
    try:
        if input("Continue? [y/N] ").strip().lower() in ("y", "yes"):
            return True
    except EOFError:
        pass
    print("Aborted.")
    return False


def cmd_install(args):
    cfg = load_cfg(args)
    conf = Path(args.conf)
    new_config = not args.dry_run and sys.stdin.isatty() and not conf.is_file() and not args.yes
    save_wallpaper = args.wallpaper and conf.is_file() and not args.dry_run
    if (new_config or save_wallpaper) and conf.is_symlink():
        raise installer.InstallError("refusing to replace a linked configuration")
    original = conf.read_bytes() if save_wallpaper else None
    if new_config:
        print(f"No {args.conf} yet.")
        cfg = wizard(cfg)
    if not _confirm_install(args, cfg):
        return 1
    opts = dict(root=args.root, dry_run=args.dry_run, lock=args.lock, no_regen=args.no_regen,
                distro=args.distro, grub_cfg=args.grub_cfg, password_value=_read_pw(args), yes=args.yes,
                allow_zero_timeout=args.allow_zero_timeout,
                bootloader=getattr(args, "bootloader", None), esp=getattr(args, "esp", None))
    installer.install(cfg, opts, ask=sys.stdin.isatty())
    # A rejected target, declined prompt or failed installation must leave the draft alone.
    if new_config or save_wallpaper:
        try:
            if new_config:
                with conf.open("x", encoding="utf-8") as stream:
                    stream.write(config.dump(cfg))
                if os.geteuid() == 0:
                    suid, sgid = os.environ.get("SUDO_UID", ""), os.environ.get("SUDO_GID", "")
                    if suid.isdigit() and sgid.isdigit():
                        os.chown(conf, int(suid), int(sgid))
            else:
                with tempfile.TemporaryDirectory(dir=conf.parent) as tmp:
                    staged = Path(tmp) / "theme.conf"
                    staged.write_text(config.dump(cfg), encoding="utf-8")
                    attrs = conf.stat()
                    if os.geteuid() == 0:
                        os.chown(staged, attrs.st_uid, attrs.st_gid)
                    staged.chmod(attrs.st_mode & 0o777)
                    if conf.is_symlink() or conf.read_bytes() != original:
                        raise OSError("configuration changed during installation")
                    staged.replace(conf)
            print(f"Saved {args.conf}.")
        except OSError as exc:
            print(f"Installation succeeded, but could not save {args.conf}: {exc}", file=sys.stderr)
    return 0


def _read_pw(args):
    pf = getattr(args, "password_file", None)
    if not pf:
        return None
    raw = Path(pf).read_text(encoding="utf-8")
    lines = raw.splitlines()
    pw = lines[0] if lines else ""
    if len(pw) < 8:
        raise installer.InstallError("the password in --password-file must be at least 8 characters")
    return pw


def cmd_apply(args):
    cfg = load_cfg(args) if Path(args.conf).is_file() else None
    installer.apply(dict(allow_zero_timeout=args.allow_zero_timeout, root=args.root, dry_run=args.dry_run, no_regen=args.no_regen,
                         bootloader=getattr(args, "bootloader", None), esp=getattr(args, "esp", None),
                         conf=args.conf), cfg=cfg)
    return 0


def cmd_uninstall(args):
    if not args.dry_run and not args.yes:
        if args.bootloader in (None, "auto", "grub"):
            from . import grub_recovery
            try:
                if grub_recovery.available(installer.Priv(args.root, dry=True)):
                    print(f"Removing the GRUB theme also deletes its recovery point. To undo only the last install, "
                          f"cancel and inspect {grub_recovery.PREVIEW}")
            except (PermissionError, installer.InstallError):
                print("Note: could not inspect the existing recovery point without sudo.")
        try:
            ans = input("Remove the theme and every file bootloom added? [y/N] ").strip().lower()
        except EOFError:
            ans = ""
        if ans not in ("y", "yes"):
            return 1
    installer.uninstall(dict(root=args.root, dry_run=args.dry_run, no_regen=args.no_regen,
                             bootloader=getattr(args, "bootloader", None), esp=getattr(args, "esp", None)))
    return 0


def cmd_password(args):
    cfg = load_cfg(args)
    installer.set_password(cfg, dict(root=args.root, dry_run=args.dry_run, no_regen=args.no_regen,
                                     password_value=_read_pw(args)),
                           remove=args.remove)
    return 0


def cmd_doctor(args):
    return 0 if installer.doctor(dict(root=args.root, bootloader=getattr(args, "bootloader", None),
                                      esp=getattr(args, "esp", None))) else 1


def cmd_recover(args):
    from . import grub_recovery
    grub_recovery.recover(dict(root=args.root, dry_run=args.dry_run, yes=args.yes))


def cmd_wallpapers(args):
    act = args.action
    if act == "list":
        print("Included wallpapers (offline)\n")
        print(f"  {'builtin:solid':28} Solid charcoal")
        for key, item in artwork.catalog().items():
            print(f"  {'builtin:' + key:28} {item['title']:22} {item['category']}")
        print()
        print("Curated 4K / Linux Ricing Wallpaper Repositories:\n")
        for k, v in wallpapers.REPOS.items():
            print(f"  {k:18} https://github.com/{v['repo']}")
            print(f"                     {v['note']} [{', '.join(v['tags'])}]")
        return 0
    if act == "browse":
        files = wallpapers.fetch_tree(args.repo, refresh=args.refresh)
        items = wallpapers.filter_wallpapers(files, query=args.query, png_only=args.png_only, limit=args.limit)
        print(f"{len(items)} matching images (of {len(files)} total in {args.repo}):")
        for i, it in enumerate(items, 1):
            kb = max(1, it["size"] // 1024)
            print(f"  {i:2}) {it['path']}  ({kb} KB)\n      {it['raw_url']}")
        return 0
    if act == "get":
        tgt = args.target
        out_dir = Path(args.out)
        if tgt.startswith("https://"):
            saved = wallpapers.download_image(tgt, out_dir, to_png=args.to_png)
            print("Saved", saved)
            return 0
        files = wallpapers.fetch_tree(tgt, refresh=args.refresh)
        items = wallpapers.filter_wallpapers(files, query=args.query, png_only=args.png_only, limit=args.count)
        if not items:
            raise wallpapers.WallpaperError("no matching wallpapers found")
        for it in items:
            saved = wallpapers.download_image(it["raw_url"], out_dir, to_png=args.to_png)
            print("Saved", saved)
        return 0
    return 1


def cmd_icons(args):
    act = args.action
    if act == "list":
        packs = iconpacks.available()
        print("Available local & bundled icon packs:\n")
        for k, v in sorted(packs.items()):
            print(f"  {k:20} [{v['category']:10}] {v['icon_count']:3d} icons  ({v['license']})  {v['label']}")
        print("\nOnline icon pack repositories (use `bootloom icons get <key>`):")
        for k, v in iconpacks.REPOS.items():
            print(f"  {k:20} https://github.com/{v['repo']} ({v['license']}) - {v['note']}")
        return 0
    if act == "browse":
        dirs = iconpacks.list_repo_icon_dirs(args.repo, refresh=args.refresh)
        print(f"Icon PNG folders inside {args.repo}:")
        for d in dirs:
            print(f"  {d['subdir'] or '.':40} ({d['count']:3d} PNGs)  samples: {', '.join(d['samples'][:4])}")
        return 0
    if act == "get":
        res = iconpacks.download_pack(args.target, subdir=args.subdir, pack_key=args.name)
        print(f"Downloaded '{res['key']}' ({res['count']} icons) -> {res['dir']}")
        print(f"Apply with: ./bootloom --conf theme.conf --set icon_pack={res['key']}")
        return 0
    return 1


def cmd_export(args):
    from . import preview
    cfg = load_cfg(args)
    meta = {
        "name": getattr(args, "name", "") or cfg.preset or Path(args.out).stem,
        "author": getattr(args, "author", "") or "",
        "version": getattr(args, "version", "") or "1.0.0",
        "description": getattr(args, "description", "") or "",
        "license": getattr(args, "license", "") or "Unspecified",
    }
    cov_bytes = None
    explicit_prev = getattr(args, "preview", None)
    if explicit_prev:
        cov_bytes = Path(explicit_prev)
    elif not getattr(args, "no_preview", False):
        try:
            from dataclasses import replace
            pw, ph = preview.fast_size(*cfg.size())
            cov_cfg = replace(cfg, resolution=f"{pw}x{ph}")
            sample_icons = {cls for _, cls in preview.SAMPLE + preview.REFIND_SAMPLE}
            with tempfile.TemporaryDirectory(prefix="bootloom-cli-cov-") as tmp:
                res = build.build(cov_cfg, Path(tmp) / "b", want_rows=True, log=lambda *a: None,
                                  compress_level=1, only_icons=sample_icons)
                preview.load_jpeg_preview(res, tmp)
                p = Path(tmp) / "cover.png"
                preview.render(res, cov_cfg, p, scale=min(1.0, 640 / max(1, res.W)), compress_level=6)
                cov_bytes = p.read_bytes()
        except Exception as exc:
            print(f"note: could not render automatic cover preview ({exc}); exporting without cover.", file=sys.stderr)
            cov_bytes = None
    out = bundles.export_bundle(cfg, args.out, metadata=meta, preview_png=cov_bytes)
    print(f"Exported shareable theme package to {out}")
    print("Before sharing or selling a theme, check asset licenses and trademark terms for OS icons, "
          "including custom artwork. See THIRD_PARTY.md.", file=sys.stderr)
    return 0


def cmd_import(args):
    target = Path(args.dir) if args.dir else Path(bundles.slugify_theme_name(Path(args.bundle).stem))
    cfg, conf_path = bundles.import_bundle(args.bundle, target)
    if getattr(args, "save", False):
        info = bundles.read_theme_manifest(target)
        library = bundles.writable_themes_dir(Path.cwd()) / info["slug"]
        if library.resolve() != target.resolve():
            if library.exists() or any(t["slug"] == info["slug"] for t in bundles.list_local_themes(Path.cwd())):
                raise bundles.BundleError("theme name already exists in library")
            # Preserve the original license, credits and cover when saving a copy.
            bundles.import_bundle(args.bundle, library)
    print(f"Imported theme into {target} (layout {cfg.layout}, colors {cfg.colors}; config at {conf_path})")
    return 0


def build_parser():
    ap = argparse.ArgumentParser(prog="bootloom", description=DESCRIPTION,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"bootloom {__version__}")
    sub = ap.add_subparsers(dest="cmd", metavar="command")

    def common(p, conf=True):
        if conf:
            p.add_argument("--conf", default="theme.conf", help="config file (default: ./theme.conf)")
            p.add_argument("--preset", help="apply a starter preset pack before overrides")
            p.add_argument("--set", action="append", metavar="KEY=VALUE", help="override one theme.conf option (repeatable)")
            p.add_argument("--wallpaper", help="use builtin:NAME, an image or a folder (saved on install)")
        return p

    def sysopts(p):
        p.add_argument("--dry-run", action="store_true", help="print every change, modify nothing")
        p.add_argument("--root", default="/", help=argparse.SUPPRESS)
        p.add_argument("--no-regen", action="store_true", help="do not regenerate grub.cfg")

    def blopts(p):
        p.add_argument("--bootloader", choices=bootloaders.SUPPORTED_LOADERS, help="target a specific supported bootloader (grub, refind, limine)")
        p.add_argument("--esp", help="EFI System Partition mountpoint override (e.g. /boot/efi)")

    pd = sub.add_parser("detect", help="detect firmware, ESP, and active bootloader")
    pd.add_argument("--json", action="store_true", help="output structured detection report as JSON")
    pd.add_argument("--root", default="/", help=argparse.SUPPRESS)
    pd.set_defaults(fn=cmd_detect)

    p = sub.add_parser("studio", help="launch the local browser customizer UI")
    p.add_argument("--conf", default="theme.conf"); p.add_argument("--port", type=int, default=0)
    p.add_argument("--root", default="/", help=argparse.SUPPRESS)
    p.add_argument("--no-open", action="store_true", help="do not auto-open the browser")
    p.set_defaults(fn=cmd_studio)

    p = sub.add_parser("init", help="create theme.conf")
    p.add_argument("--conf", default="theme.conf"); p.add_argument("--force", action="store_true")
    p.add_argument("--defaults", action="store_true", help="no questions")
    p.add_argument("--preset", help="initialize directly from a starter preset pack")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("presets", help="list curated starter theme packs")
    p.set_defaults(fn=cmd_presets)

    p = sub.add_parser("theme", help="browse and install the built-in GRUB collection")
    p.set_defaults(fn=cmd_theme_list)
    actions = p.add_subparsers(dest="action")
    listing = actions.add_parser("list", help="show GRUB themes and install commands")
    listing.add_argument("--github", action="store_true", help="show standalone GitHub install commands")
    ti = actions.add_parser("install", help="install a GRUB theme locally or from GitHub")
    ti.add_argument("theme", help="local theme name or Bootloom GitHub folder URL to download")
    ti.add_argument("--conf", default="theme.conf", help="read local boot preferences from this configuration")
    ti.add_argument("--resolution", help="override the display resolution, e.g. 4k, 1080p or auto")
    ti.add_argument("--yes", "-y", action="store_true", help="skip the install confirmation")
    sysopts(ti)
    ti.set_defaults(fn=cmd_theme_install)

    p = common(sub.add_parser("build", help="build without installing"))
    blopts(p)
    p.add_argument("--root", default="/", help=argparse.SUPPRESS)
    p.add_argument("--out", default="build/bootloom"); p.set_defaults(fn=cmd_build)

    p = common(sub.add_parser("preview", help="render a PNG mock-up or QEMU GRUB screenshot"))
    blopts(p)
    p.add_argument("--root", default="/", help=argparse.SUPPRESS)
    p.add_argument("--out", default="preview.png"); p.add_argument("--select", type=int, default=0, help="highlighted row")
    p.add_argument("--scale", type=float, default=1.0, help="output scale, e.g. 0.5")
    p.add_argument("--qemu", action="store_true", help="boot real GRUB2 in QEMU to capture the screenshot")
    p.set_defaults(fn=cmd_preview)

    p = common(sub.add_parser("install", help="build and install"))
    sysopts(p); blopts(p)
    p.add_argument("--yes", "-y", action="store_true", help="do not ask for confirmation")
    p.add_argument("--lock", action="store_true", help="also set a GRUB password (locks 'e' and 'c')")
    p.add_argument("--distro", help="skip detection: " + ", ".join(distro.FAMILIES))
    p.add_argument("--password-file", help="read the GRUB password from this file (first line) instead of asking")
    p.add_argument("--grub-cfg", help="require this path to match the detected grub.cfg before regeneration")
    p.add_argument("--allow-zero-timeout", action="store_true", help="explicitly accept immediate boot")
    p.set_defaults(fn=cmd_install)

    p = sub.add_parser("recover", help="restore the previous local GRUB setup")
    p.add_argument("--bootloader", choices=["grub"], default="grub")
    p.add_argument("--root", default="/", help=argparse.SUPPRESS)
    p.add_argument("--dry-run", action="store_true", help="verify the backup and show the restoration plan")
    p.add_argument("--yes", "-y", action="store_true", help="skip the restoration confirmation")
    p.set_defaults(fn=cmd_recover)

    p = sub.add_parser("apply", help="regenerate the installed GRUB menu or re-apply an EFI theme"); sysopts(p); blopts(p)
    p.add_argument("--conf", default="theme.conf")
    p.add_argument("--allow-zero-timeout", action="store_true", help="explicitly accept immediate boot")
    p.set_defaults(fn=cmd_apply)
    p = sub.add_parser("uninstall", help="remove everything"); sysopts(p); blopts(p)
    p.add_argument("--yes", "-y", action="store_true"); p.set_defaults(fn=cmd_uninstall)

    p = common(sub.add_parser("password", help="set or remove the GRUB password lock")); sysopts(p)
    p.add_argument("--remove", action="store_true")
    p.add_argument("--password-file", help="read the password from this file (first line)"); p.set_defaults(fn=cmd_password)

    p = sub.add_parser("doctor", help="check bootloader setup and boot safety"); blopts(p)
    p.add_argument("--root", default="/", help=argparse.SUPPRESS); p.set_defaults(fn=cmd_doctor)
    p = sub.add_parser("fonts", help="list bundled fonts"); p.set_defaults(fn=cmd_fonts)

    pic = sub.add_parser("icons", help="list, browse, and download GRUB2/rEFInd icon packs")
    isub = pic.add_subparsers(dest="action", metavar="action", required=True)
    isub.add_parser("list", help="list bundled, local, and curated online icon packs").set_defaults(fn=cmd_icons)
    ib = isub.add_parser("browse", help="inspect PNG icon folders inside a GitHub repo")
    ib.add_argument("--repo", default="vinceliuice/grub2-themes", help="catalog key or owner/repo")
    ib.add_argument("--refresh", action="store_true"); ib.set_defaults(fn=cmd_icons)
    ig = isub.add_parser("get", help="download a curated or GitHub icon pack safely")
    ig.add_argument("target", help="catalog key or owner/repo")
    ig.add_argument("--subdir", default="", help="icon PNG folder inside repo (optional)")
    ig.add_argument("--name", default="", help="local pack key name (optional)")
    ig.set_defaults(fn=cmd_icons)

    pw = sub.add_parser("wallpapers", help="browse and download 4K wallpapers from curated GitHub repos")
    wsub = pw.add_subparsers(dest="action", metavar="action", required=True)
    w1 = wsub.add_parser("list", help="show offline wallpaper names and optional GitHub sources")
    w1.set_defaults(fn=cmd_wallpapers)
    w2 = wsub.add_parser("browse", help="search image files inside a wallpaper repository")
    w2.add_argument("--repo", default="d3ext-aesthetic", help="catalog key or owner/repo")
    w2.add_argument("--query", default="", help="filter keyword")
    w2.add_argument("--png-only", action="store_true"); w2.add_argument("--limit", type=int, default=30)
    w2.add_argument("--refresh", action="store_true"); w2.set_defaults(fn=cmd_wallpapers)
    w3 = wsub.add_parser("get", help="download wallpaper(s) from a repo or https:// raw URL")
    w3.add_argument("target", help="repo key, owner/repo, or https:// image URL")
    w3.add_argument("--query", default="", help="filter keyword when downloading from a repo")
    w3.add_argument("--count", type=int, default=1); w3.add_argument("--out", default="walls")
    w3.add_argument("--png-only", action="store_true"); w3.add_argument("--to-png", action="store_true")
    w3.add_argument("--refresh", action="store_true"); w3.set_defaults(fn=cmd_wallpapers)

    pe = common(sub.add_parser("export", help="package appearance.conf, cover preview, and assets as .bootloom or .zip"))
    pe.add_argument("out", nargs="?", default="bootloom-theme.bootloom")
    pe.add_argument("--name", default="", help="theme display name in manifest.json")
    pe.add_argument("--author", default="", help="creator or brand name")
    pe.add_argument("--version", default="1.0.0", help="theme semantic version (default 1.0.0)")
    pe.add_argument("--description", default="", help="short theme description")
    pe.add_argument("--license", default="Unspecified", help="license for the shared design (e.g. CC-BY-4.0)")
    pe.add_argument("--preview", default="", help="custom PNG cover preview image path")
    pe.add_argument("--no-preview", action="store_true", help="skip rendering automatic cover preview.png")
    pe.set_defaults(fn=cmd_export)

    pi = sub.add_parser("import", help="extract and validate a .bootloom or .zip theme package")
    pi.add_argument("bundle"); pi.add_argument("--dir", help="destination directory")
    pi.add_argument("--save", action="store_true", help="also save into local Bootloom Themes library")
    pi.set_defaults(fn=cmd_import)

    return ap


def main(argv=None):
    from . import qemu_preview
    ap = build_parser()
    args = ap.parse_args(argv)
    if not getattr(args, "fn", None):
        ap.print_help()
        return 0
    try:
        return args.fn(args) or 0
    except (config.ConfigError, build.BuildError, installer.InstallError, fonts.FontError,
            iconpacks.IconPackError, wallpapers.WallpaperError, bundles.BundleError, qemu_preview.QemuPreviewError,
            bootloaders.UnsupportedBootloaderError, ValueError, OSError, UnicodeDecodeError, EOFError,
            subprocess.SubprocessError) as e:
        msg, hint, _, _ = errors.describe_error(e)
        print(f"error: {msg}", file=sys.stderr)
        if hint:
            print(f"hint: {hint}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nAborted.", file=sys.stderr)
        return 130
