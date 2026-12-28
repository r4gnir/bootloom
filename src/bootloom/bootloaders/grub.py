"""GRUB2 graphical bootloader backend (delegates to existing Bootloom GRUB pipeline)."""
from . import Capabilities


class GrubBackend:
    id = "grub"
    name = "GRUB2"
    capabilities = Capabilities(
        id="grub",
        name="GRUB2",
        supports_wallpaper=True,
        supports_icons=True,
        supports_layouts=True,
        supports_fonts=True,
        supports_selection_art=True,
        supports_entry_hide=True,
        supports_entry_rename=True,
        supports_password=True,
        supports_limine_markers=False,
        requires_mkfont=True,
    )

    def resolve_paths(self, root="/", esp=None):
        from .. import distro, installer

        fam, _os_name = distro.detect(distro.read_os_release(root))
        fam_key = fam if fam in distro.FAMILIES else "generic"
        cfg_file = distro.resolve_cfg(fam_key, root=root)
        theme_dst = installer.grub_theme_dir(fam_key, cfg_file)
        return {"family": fam_key, "cfg_file": cfg_file, "theme_dst": theme_dst, "fstype": "standard"}

    def list_entries(self, root="/", esp=None):
        from .. import distro

        paths = self.resolve_paths(root=root, esp=esp)
        cfg_real = paths["cfg_file"]
        if root != "/":
            import os
            cfg_real = os.path.join(root, cfg_real.lstrip("/"))
        return distro.list_menu_entries(cfg_real)

    def build(self, cfg, out, auto_res=(1920, 1080), log=print, want_rows=False, font_cache=None,
              compress_level=9, only_icons=None, root="/", esp=None):
        from .. import build as build_mod

        return build_mod.build_grub(
            cfg, out, auto_res=auto_res, log=log, want_rows=want_rows,
            font_cache=font_cache, compress_level=compress_level, only_icons=only_icons, root=root,
        )

    def preview(self, built, cfg, out_png, selected=0, scale=1.0, entries=None, compress_level=9):
        from .. import preview as preview_mod

        return preview_mod.render_grub(
            built, cfg, out_png, selected=selected, scale=scale, entries=entries, compress_level=compress_level,
        )

    def dry_run_plan(self, cfg, root="/", esp=None):
        from .. import distro, grub_recovery, installer

        paths = self.resolve_paths(root=root, esp=esp)
        w, h = cfg.size((distro.detect_resolution() if str(root) == "/" else None) or (1920, 1080))
        block = installer.managed_block(f"{paths['theme_dst']}/theme.txt", (w, h), cfg)
        return {
            "bootloader": self.id,
            "name": self.name,
            "config_file": installer.DEFAULT_GRUB,
            "config_block": block,
            "theme_dir": paths["theme_dst"],
            "script_path": installer.SCRIPT_MAIN,
            "checks": [
                ("Before", "Save the previous GRUB menu, settings and managed theme", grub_recovery.ARCHIVE),
                ("Adds", "Compiled theme directory, PF2 fonts, and wallpaper", paths["theme_dst"]),
                ("Adds", "Managed block in GRUB settings leaving user lines untouched", installer.DEFAULT_GRUB),
                ("Adds", "Runtime script for random wallpaper picking & power entries", installer.SCRIPT_MAIN),
                ("Then", "Generates a staged configuration and requires GRUB script validation before replacement", paths["cfg_file"]),
            ],
        }

    def install(self, cfg, opts=None, log=print, ask=True):
        from .. import installer

        return installer.install_grub(cfg, opts=opts, log=log, ask=ask)

    def apply(self, cfg, opts=None, log=print):
        from .. import installer

        return installer.apply_grub(opts or {}, log=log)

    def uninstall(self, opts=None, log=print):
        from .. import installer

        return installer.uninstall_grub(opts=opts, log=log)

    def doctor(self, opts=None, log=print):
        from .. import installer

        return installer.doctor_grub(opts=opts, log=log)


BACKEND = GrubBackend()
