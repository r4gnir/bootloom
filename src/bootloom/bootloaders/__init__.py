"""Backend registry and bootloader resolution for Bootloom."""
from dataclasses import asdict, dataclass
from pathlib import Path

from . import probe as detect_mod
from .probe import (
    LOADER_NAMES,
    SUPPORTED_LOADERS,
    UNSUPPORTED_REASON,
    DetectionCandidate,
    DetectionReport,
    detect,
    discover_esps,
)


class UnsupportedBootloaderError(ValueError):
    """Raised when the active or requested bootloader is not supported."""


@dataclass(frozen=True)
class Capabilities:
    id: str
    name: str
    supports_wallpaper: bool = True
    supports_icons: bool = False
    supports_layouts: bool = False
    supports_fonts: bool = True
    supports_selection_art: bool = False
    supports_entry_hide: bool = False
    supports_entry_rename: bool = False
    supports_password: bool = False
    supports_limine_markers: bool = False
    requires_mkfont: bool = False

    def to_dict(self):
        return asdict(self)


def get_backends():
    from . import grub, limine, refind

    return {
        "grub": grub.BACKEND,
        "refind": refind.BACKEND,
        "limine": limine.BACKEND,
    }


def checked_config(report, root, esp=None):
    """Return a unique virtual path. An ESP selection can narrow, never add, candidates."""
    active = report.active
    paths = [Path(p) for p in active.config_paths]
    if active.id == "grub":
        if esp is not None:
            raise UnsupportedBootloaderError("GRUB uses the distribution's grub.cfg, not an --esp override.")
        paths = [p for p in paths if p.name == "grub.cfg"]
    elif esp is not None:
        choices = {item["mountpoint"]: Path(item["path"]) for item in report.esps}
        if str(esp) not in choices:
            raise UnsupportedBootloaderError(f"Unknown EFI partition {esp}. Check ./bootloom detect.")
        selected = choices[str(esp)]
        paths = [p for p in paths if selected == max(
            (mp for mp in choices.values() if mp in p.parents), key=lambda mp: len(mp.parts), default=None)]
    if len(paths) > 1:
        hint = " Check --esp against ./bootloom detect." if active.id != "grub" else ""
        raise UnsupportedBootloaderError(
            f"Ambiguous {active.name} configurations: " + ", ".join(map(str, paths)) + "." + hint)
    if not paths:
        return None
    path = paths[0]
    if path.absolute() != path.resolve():
        raise UnsupportedBootloaderError(f"Refusing a linked bootloader configuration: {path}")
    virtual = "/" + path.relative_to(Path(root).absolute()).as_posix()
    if active.id == "refind" or esp or (active.id == "limine" and virtual not in (
            "/boot/limine.conf", "/boot/limine/limine.conf")):
        mounted = [e for e in report.esps if e.get("device") and Path(e["path"]) in path.parents
                   and (not esp or e["mountpoint"] == str(esp))]
        if len(mounted) != 1:
            raise UnsupportedBootloaderError(f"Cannot verify one mounted EFI partition for {virtual}.")
    if active.id == "refind":
        for boot in report.efi_vars.get("boot_paths", []):
            directory = "/" + str(Path(boot).parent).lower().lstrip("/")
            if "refind" in boot.lower() and not str(path.parent).lower().endswith(directory):
                raise UnsupportedBootloaderError(f"rEFInd configuration {path} disagrees with EFI path {boot}")
    return virtual


def resolve_backend(cfg=None, override=None, root="/", esp=None, fallback_when_none=None, *, preview=False):
    """Only offline builds and previews may target a different machine's loader."""
    backends = get_backends()
    req = (override or (getattr(cfg, "bootloader", None) if cfg else None) or "auto").strip().lower()
    report = detect(root=root)
    if not preview and report.ambiguity:
        raise UnsupportedBootloaderError(report.message)
    if not preview and report.active and report.active.supported and req in ("auto", report.active.id):
        selected = checked_config(report, root, esp)
        if selected is None and (esp is not None or report.active.id != fallback_when_none):
            raise UnsupportedBootloaderError(f"No matching {report.active.name} configuration on the selected boot storage.")

    if req and req != "auto":
        if req not in backends:
            label = LOADER_NAMES.get(req, req)
            raise UnsupportedBootloaderError(f"{label}: {UNSUPPORTED_REASON}")
        if not preview:
            if report.active is None:
                raise UnsupportedBootloaderError(
                    f"No bootloader detected. {LOADER_NAMES[req]} is available for preview only.")
            if not report.active.supported or report.active.id != req:
                raise UnsupportedBootloaderError(
                    f"Detected {report.active.name}, requested {LOADER_NAMES[req]}. "
                    "Installation blocked. Check the active bootloader with ./bootloom detect.")
        return backends[req], report

    if report.active is None:
        if fallback_when_none and fallback_when_none in backends:
            return backends[fallback_when_none], report
        raise UnsupportedBootloaderError("No supported bootloader detected.")

    if not report.active.supported:
        raise UnsupportedBootloaderError(f"Detected {report.active.name}: {UNSUPPORTED_REASON}")

    return backends[report.active.id], report
