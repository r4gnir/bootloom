"""Unprivileged multi-signal bootloader detection and ESP / EFI NVRAM inspection."""
from dataclasses import asdict, dataclass, field
import os
from pathlib import Path
import struct

from .. import distro

SUPPORTED_LOADERS = ("grub", "refind", "limine")
LOADER_NAMES = {
    "grub": "GRUB2",
    "refind": "rEFInd",
    "limine": "Limine",
    "systemd-boot": "systemd-boot",
    "syslinux": "SYSLINUX / EXTLINUX",
    "grub-legacy": "GRUB Legacy",
    "clover": "Clover",
    "opencore": "OpenCore",
    "zfsbootmenu": "ZFSBootMenu",
    "nixos": "NixOS Declarative Boot",
}
UNSUPPORTED_REASON = "This bootloader is not supported."


def root_path(root, p):
    r = os.path.abspath(root or "/")
    return Path(os.path.join(r, str(p).lstrip("/"))) if r != "/" else Path(p)


def _read_bytes(p):
    try:
        return Path(p).read_bytes()
    except OSError:
        return None


def secure_boot(root="/"):
    """Read the UEFI global variable, including the efivarfs attribute header."""
    efi = root_path(root, "/sys/firmware/efi")
    if not efi.is_dir():
        return "off"
    directory = efi / "efivars"
    guid = "8be4df61-93ca-11d2-aa0d-00e098032b8c"
    try:
        raw = (directory / ("SecureBoot-" + guid)).read_bytes()
    except FileNotFoundError:
        # Firmware without Secure Boot support can still expose BootCurrent.
        return "unsupported" if (directory / ("BootCurrent-" + guid)).is_file() else "unknown"
    except OSError:
        return "unknown"
    if len(raw) != 5 or raw[4] not in (0, 1):
        return "unknown"
    return "on" if raw[4] else "off"


def _read_text(p):
    raw = _read_bytes(p)
    return raw.decode("utf-8", "replace") if raw is not None else ""


def _decode_utf16_str(raw):
    if not raw:
        return ""
    if len(raw) % 2:
        raw = raw[:-1]
    return raw.decode("utf-16-le", "replace").split("\x00", 1)[0].strip()


def parse_efi_load_option(raw_var):
    """Parse EFI_LOAD_OPTION bytes (with or without 4-byte efivars attr header) -> dict(desc, efi_paths)."""
    # efivars sysfs files prepend a 4-byte uint32 attributes field before the load option payload.
    data = raw_var
    if len(data) < 10:
        return {"desc": "", "efi_paths": []}
    # Try skipping 4-byte efivars attribute header when payload looks valid at offset 4.
    def _try(buf):
        if len(buf) < 6:
            return None
        _attrs, fplist_len = struct.unpack("<IH", buf[:6])
        pos = 6
        desc_end = None
        while pos + 2 <= len(buf):
            if buf[pos:pos + 2] == b"\x00\x00":
                desc_end = pos + 2
                break
            pos += 2
        if desc_end is None:
            return None
        desc = buf[6:desc_end - 2].decode("utf-16-le", "replace").strip()
        dp_end = min(len(buf), desc_end + fplist_len)
        paths = []
        p = desc_end
        while p + 4 <= dp_end:
            dtype, dsub, dlen = struct.unpack("<BBH", buf[p:p + 4])
            if dlen < 4 or p + dlen > dp_end:
                break
            if dtype == 0x7F:
                break
            if dtype == 4 and dsub == 4 and dlen > 4:
                fp = _decode_utf16_str(buf[p + 4:p + dlen]).replace("\\", "/")
                if fp:
                    paths.append(fp)
            p += dlen
        return {"desc": desc, "efi_paths": paths}

    parsed = _try(data[4:])
    if parsed and (parsed["efi_paths"] or parsed["desc"]):
        return parsed
    return _try(data) or {"desc": "", "efi_paths": []}


def read_efi_vars(root="/"):
    """Inspect read-only sysfs EFI runtime variables if available."""
    vars_dir = root_path(root, "/sys/firmware/efi/efivars")
    out = {"loader_info": "", "stub_info": "", "boot_current": None, "boot_desc": "", "boot_paths": []}
    if not vars_dir.is_dir():
        return out
    try:
        entries = list(vars_dir.iterdir())
    except OSError:
        return out

    def _first(prefix):
        for p in sorted(entries):
            if p.name.startswith(prefix):
                return _read_bytes(p)
        return None

    li = _first("LoaderInfo-")
    if li and len(li) > 4:
        out["loader_info"] = _decode_utf16_str(li[4:])
    si = _first("StubInfo-")
    if si and len(si) > 4:
        out["stub_info"] = _decode_utf16_str(si[4:])
    bc = _first("BootCurrent-")
    if bc and len(bc) >= 6:
        (boot_idx,) = struct.unpack("<H", bc[4:6])
        out["boot_current"] = boot_idx
        bo = _first(f"Boot{boot_idx:04X}-")
        if bo:
            parsed = parse_efi_load_option(bo)
            out["boot_desc"] = parsed["desc"]
            out["boot_paths"] = parsed["efi_paths"]
    return out


def searchable(path):
    """Reading the mount table does not imply permission to traverse its directories."""
    return os.path.isdir(path) and os.access(path, os.R_OK | os.X_OK)


def discover_esps(root="/", mounts_file=None):
    """Discover candidate EFI System Partitions / vfat boot mounts under `root`."""
    r_abs = os.path.abspath(root or "/")
    mfile = Path(mounts_file) if mounts_file else (root_path(root, "/proc/mounts"))
    seen = set()
    esps = []

    def _add(mp, fstype, device=""):
        p = root_path(root, mp)
        if not os.path.isdir(p):
            return
        key = str(p.resolve())
        if key in seen:
            return
        seen.add(key)
        esps.append({"mountpoint": mp, "path": str(p), "fstype": fstype, "device": device})

    if mfile.is_file():
        for line in _read_text(mfile).splitlines():
            parts = line.split()
            if len(parts) < 3:
                continue
            dev, mp, fs = parts[0], parts[1].replace("\\040", " "), parts[2]
            if fs.lower() in ("vfat", "msdos", "fat32", "fat"):
                p = root_path(root, mp)
                if mp in ("/boot/efi", "/efi", "/boot", "/boot/EFI") or (
                        searchable(p) and any(os.path.isdir(p / d) for d in ("EFI", "loader", "limine"))):
                    _add(mp, fs.lower(), dev)

    for fallback_mp in ("/boot/efi", "/efi", "/boot", "/boot/EFI"):
        p = root_path(root, fallback_mp)
        if searchable(p) and (
            (p / "EFI").is_dir()
            or (p / "loader").is_dir()
            or (p / "limine").is_dir()
            or (p / "limine.conf").is_file()
        ):
            fs = "unknown"
            if mfile.is_file():
                resolved, _, _ = distro.boot_filesystem(str(p) if r_abs == "/" else fallback_mp, mounts_file=str(mfile))
                fs = resolved or "unknown"
            _add(fallback_mp, fs)

    return esps


@dataclass
class DetectionCandidate:
    id: str
    name: str
    supported: bool
    score: int = 0
    confidence: str = "low"
    evidence: list = field(default_factory=list)
    config_path: str = ""
    config_paths: list = field(default_factory=list)
    install_dir: str = ""
    esp_path: str = ""
    esp_fstype: str = ""
    unsupported_reason: str = ""

    def to_dict(self):
        return asdict(self)


@dataclass
class DetectionReport:
    firmware: str
    esps: list
    efi_vars: dict
    candidates: list
    active: object = None
    supported: bool = False
    message: str = ""
    ambiguity: str = ""

    def candidate(self, bid):
        for c in self.candidates:
            if c.id == bid:
                return c
        return None

    def to_dict(self):
        return {
            "firmware": self.firmware,
            "esps": list(self.esps),
            "efi_vars": dict(self.efi_vars),
            "supported": self.supported,
            "message": self.message,
            "ambiguity": self.ambiguity,
            "active": self.active.to_dict() if self.active else None,
            "candidates": [c.to_dict() for c in self.candidates],
        }


def _find_any_file(directory, patterns):
    d = Path(directory)
    if not searchable(d):
        return None
    for pat in patterns:
        matches = sorted(d.glob(pat))
        if matches:
            return matches[0]
    return None


def _resolve_ci(base_dir, rel):
    cur = Path(base_dir)
    for part in str(rel).strip("/").split("/"):
        if not part:
            continue
        exact = cur / part
        if os.path.exists(exact):
            cur = exact
            continue
        if not searchable(cur):
            return exact
        low = part.lower()
        match = next((ch for ch in sorted(cur.iterdir()) if ch.name.lower() == low), None)
        cur = match if match is not None else exact
    return cur


def detect(root="/", mounts_file=None):
    """Detect all installed bootloaders and pinpoint the active one without privileges."""
    fw = "uefi" if root_path(root, "/sys/firmware/efi").is_dir() else "bios"
    mpath = mounts_file
    if mpath is None:
        p = root_path(root, "/proc/mounts")
        mpath = str(p) if p.is_file() else None
    mounts = discover_esps(root, mounts_file=mpath)
    esps = [e for e in mounts if searchable(e["path"])]
    efi = read_efi_vars(root)

    buckets = {}

    def cand(bid):
        if bid not in buckets:
            sup = bid in SUPPORTED_LOADERS
            buckets[bid] = DetectionCandidate(
                id=bid,
                name=LOADER_NAMES.get(bid, bid),
                supported=sup,
                unsupported_reason="" if sup else UNSUPPORTED_REASON,
            )
        return buckets[bid]

    def bump(bid, pts, why, config_path="", install_dir="", esp_path="", esp_fstype=""):
        c = cand(bid)
        c.score += pts
        if why and why not in c.evidence:
            c.evidence.append(why)
        if config_path and not c.config_path:
            c.config_path = str(config_path)
        if config_path and not any(str(config_path).lower() == p.lower() and Path(config_path).samefile(p)
                                   for p in c.config_paths):
            c.config_paths.append(str(config_path))
        if install_dir and not c.install_dir:
            c.install_dir = str(install_dir)
        if esp_path and not c.esp_path:
            c.esp_path = str(esp_path)
        if esp_fstype and not c.esp_fstype:
            c.esp_fstype = str(esp_fstype)

    # ---- 0. NixOS declarative boot check
    os_rel = distro.read_os_release(root)
    if root_path(root, "/etc/NIXOS").exists() or root_path(root, "/run/current-system/nixos-version").exists() or "ID=nixos" in os_rel:
        bump("nixos", 120, "NixOS declarative system detected (boot files generated by NixOS rebuilds)")

    # ---- 1. EFI runtime variables (highest fidelity)
    li_low = efi["loader_info"].lower()
    if li_low:
        if "systemd-boot" in li_low or "gummiboot" in li_low:
            bump("systemd-boot", 100, f"EFI LoaderInfo: {efi['loader_info']}")
        elif "limine" in li_low:
            bump("limine", 100, f"EFI LoaderInfo: {efi['loader_info']}")
        elif "refind" in li_low:
            bump("refind", 100, f"EFI LoaderInfo: {efi['loader_info']}")
        elif "grub" in li_low:
            bump("grub", 100, f"EFI LoaderInfo: {efi['loader_info']}")
        elif "zfsbootmenu" in li_low or "zbm" in li_low:
            bump("zfsbootmenu", 100, f"EFI LoaderInfo: {efi['loader_info']}")

    for efi_p in efi["boot_paths"]:
        low = efi_p.lower()
        name = Path(low).name
        parent = str(Path(efi_p.lstrip("/")).parent)
        bnum = f"Boot{efi['boot_current']:04X}" if efi["boot_current"] is not None else "BootXXXX"
        if "refind" in low:
            bump("refind", 90, f"EFI {bnum} points to {efi_p}")
        elif "systemd-boot" in low or "gummiboot" in low:
            bump("systemd-boot", 90, f"EFI {bnum} points to {efi_p}")
        elif "limine" in low:
            bump("limine", 90, f"EFI {bnum} points to {efi_p}")
        elif "grub" in low:
            bump("grub", 90, f"EFI {bnum} points to {efi_p}")
        elif "clover" in low:
            bump("clover", 90, f"EFI {bnum} points to {efi_p}")
        elif "opencore" in low:
            bump("opencore", 90, f"EFI {bnum} points to {efi_p}")
        elif "zfsbootmenu" in low or "/zbm/" in low:
            bump("zfsbootmenu", 90, f"EFI {bnum} points to {efi_p}")
        elif "shim" in name:
            # Verify whether sibling dir holds grubx64.efi or grub.cfg
            for esp in esps:
                esp_d = _resolve_ci(esp["path"], parent)
                if _find_any_file(esp_d, ("grub*.efi", "grub.cfg")):
                    bump("grub", 90, f"EFI {bnum} ({efi_p}) chains to GRUB2", esp_path=esp["path"], esp_fstype=esp["fstype"])
                    break
        elif "bootx64.efi" in low or "bootaa64.efi" in low:
            for esp in esps:
                esp_d = _resolve_ci(esp["path"], parent)
                if not searchable(esp_d):
                    continue
                if (esp_d / "refind.conf").is_file():
                    bump("refind", 90, f"EFI {bnum} ({efi_p}) runs rEFInd", esp_path=esp["path"], esp_fstype=esp["fstype"])
                if (esp_d / "limine.conf").is_file() or _find_any_file(esp_d, ("limine*.efi",)):
                    bump("limine", 90, f"EFI {bnum} ({efi_p}) runs Limine", esp_path=esp["path"], esp_fstype=esp["fstype"])
                if (esp_d / "grub.cfg").is_file() or _find_any_file(esp_d, ("grub*.efi",)):
                    bump("grub", 90, f"EFI {bnum} ({efi_p}) runs GRUB2", esp_path=esp["path"], esp_fstype=esp["fstype"])

    # ---- 2. GRUB2 on-disk probe
    grub_cfgs = [root_path(root, p) for p in ("/boot/grub/grub.cfg", "/boot/grub2/grub.cfg")]
    grub_cfg = next((p for p in grub_cfgs if os.path.isfile(p)), None)
    def_grub = root_path(root, "/etc/default/grub")
    for path in grub_cfgs:
        if os.path.isfile(path):
            bump("grub", 25, f"Found {path}", config_path=path, install_dir=path.parent)
    if os.path.isfile(def_grub):
        txt = _read_text(def_grub)
        bump("grub", 15, f"Found {def_grub}", config_path=grub_cfg or def_grub, install_dir=(grub_cfg.parent if grub_cfg else root_path(root, "/boot/grub")))
        if "# >>> bootloom >>>" in txt:
            bump("grub", 15, "Bootloom GRUB2 block active in /etc/default/grub")
    # Before Python 3.14, Path.is_file can raise under a protected parent.
    # Unreadable hints are not evidence. Keep inaccessible ESPs in the report
    # so the installer can still refuse a write to an unverified target.
    if os.path.isfile(root_path(root, "/etc/grub.d/41_bootloom")):
        bump("grub", 15, "Found /etc/grub.d/41_bootloom")

    for esp in esps:
        ep = Path(esp["path"])
        efi_dir = ep / "EFI"
        if searchable(efi_dir):
            for vendor in sorted(efi_dir.iterdir()):
                if not vendor.is_dir():
                    continue
                gbin = _find_any_file(vendor, ("grub*.efi",))
                if gbin:
                    bump("grub", 25, f"Found EFI binary {gbin}", esp_path=esp["path"], esp_fstype=esp["fstype"])
                    break

    # ---- 3. rEFInd on-disk probe
    for esp in esps:
        ep = Path(esp["path"])
        for rel in ("EFI/refind", "EFI/BOOT", "EFI/boot"):
            rdir = ep / rel
            rcfg = rdir / "refind.conf"
            rbin = _find_any_file(rdir, ("refind*.efi",))
            if os.path.isfile(rcfg):
                bump("refind", 30, f"Found {rcfg}", config_path=rcfg, install_dir=rdir, esp_path=esp["path"], esp_fstype=esp["fstype"])
                if "# >>> bootloom >>>" in _read_text(rcfg):
                    bump("refind", 15, "Bootloom include block active in refind.conf")
            if rbin:
                bump("refind", 25, f"Found rEFInd binary {rbin}", install_dir=rdir, esp_path=esp["path"], esp_fstype=esp["fstype"])

    # ---- 4. Limine v8+ on-disk & ESP probe
    limine_search_dirs = [
        root_path(root, "/boot/limine"),
        root_path(root, "/boot"),
    ]
    for esp in esps:
        ep = Path(esp["path"])
        limine_search_dirs.extend([ep / "limine", ep / "EFI/limine", ep / "boot/limine", ep])

    seen_lcfg = set()
    for ldir in limine_search_dirs:
        if not searchable(ldir):
            continue
        lcfg = ldir / "limine.conf"
        lbin = _find_any_file(ldir, ("limine*.efi", "limine-bios.sys", "limine.sys"))
        esp_match = next((e for e in esps if str(ldir).startswith(e["path"].rstrip("/") + "/") or str(ldir) == e["path"]), None)
        epath = esp_match["path"] if esp_match else ""
        efst = esp_match["fstype"] if esp_match else ""
        if lcfg.is_file():
            key = str(lcfg.resolve())
            if key not in seen_lcfg:
                seen_lcfg.add(key)
                bump("limine", 30, f"Found {lcfg}", config_path=lcfg, install_dir=ldir, esp_path=epath, esp_fstype=efst)
                if "# >>> bootloom >>>" in _read_text(lcfg):
                    bump("limine", 15, "Bootloom block active in limine.conf")
        if lbin:
            bump("limine", 25, f"Found Limine binary {lbin}", install_dir=ldir, esp_path=epath, esp_fstype=efst)
    if os.path.isfile(root_path(root, "/etc/default/limine")) and "limine" in buckets:
        bump("limine", 10, "Found /etc/default/limine")

    # ---- 5. Unsupported bootloaders (detect cleanly, never customize)
    for esp in esps:
        ep = Path(esp["path"])
        sd_cfg = ep / "loader/loader.conf"
        sd_bin = _find_any_file(ep / "EFI/systemd", ("systemd-boot*.efi",))
        if os.path.isfile(sd_cfg):
            bump("systemd-boot", 30, f"Found {sd_cfg}", config_path=sd_cfg, install_dir=sd_cfg.parent, esp_path=esp["path"], esp_fstype=esp["fstype"])
        if sd_bin:
            bump("systemd-boot", 25, f"Found {sd_bin}", install_dir=sd_bin.parent, esp_path=esp["path"], esp_fstype=esp["fstype"])

        cl_bin = _find_any_file(ep / "EFI/CLOVER", ("CLOVER*.efi",))
        if cl_bin or os.path.isfile(ep / "EFI/CLOVER/config.plist"):
            bump("clover", 40, f"Found Clover in {ep / 'EFI/CLOVER'}", install_dir=ep / "EFI/CLOVER", esp_path=esp["path"], esp_fstype=esp["fstype"])

        oc_bin = _find_any_file(ep / "EFI/OC", ("OpenCore*.efi",))
        if oc_bin or os.path.isfile(ep / "EFI/OC/config.plist"):
            bump("opencore", 40, f"Found OpenCore in {ep / 'EFI/OC'}", install_dir=ep / "EFI/OC", esp_path=esp["path"], esp_fstype=esp["fstype"])

        zbm_bin = _find_any_file(ep / "EFI/zbm", ("*.efi", "vmlinuz*"))
        if zbm_bin:
            bump("zfsbootmenu", 45, f"Found ZFSBootMenu in {ep / 'EFI/zbm'}", install_dir=ep / "EFI/zbm", esp_path=esp["path"], esp_fstype=esp["fstype"])

    for spath in ("/boot/syslinux/syslinux.cfg", "/boot/extlinux/extlinux.conf", "/syslinux.cfg", "/extlinux.conf"):
        sp = root_path(root, spath)
        if os.path.isfile(sp):
            bump("syslinux", 35, f"Found {sp}", config_path=sp, install_dir=sp.parent)
            break

    if not grub_cfg:
        for leg in ("/boot/grub/menu.lst", "/boot/grub/grub.conf"):
            lp = root_path(root, leg)
            if os.path.isfile(lp):
                bump("grub-legacy", 35, f"Found {lp}", config_path=lp, install_dir=lp.parent)
                break

    if root_path(root, "/etc/zfsbootmenu").is_dir():
        bump("zfsbootmenu", 35, "Found /etc/zfsbootmenu")

    cands = sorted(buckets.values(), key=lambda c: (-c.score, 0 if c.supported else 1, c.id))
    for c in cands:
        if any(e.startswith("EFI LoaderInfo:") or e.startswith("EFI Boot") for e in c.evidence):
            c.confidence = "runtime-verified"
        elif c.score >= 50:
            c.confidence = "high"
        elif c.score >= 25:
            c.confidence = "medium"
        else:
            c.confidence = "low"

    # Scores rank hints for display. Repeated on-disk hints never settle a conflict.
    runtime = [c for c in cands if c.confidence == "runtime-verified"]
    eligible = runtime or cands
    active = eligible[0] if len(eligible) == 1 else None
    ambiguity = ""
    if "nixos" in buckets:
        active = buckets["nixos"]
    elif len(eligible) > 1:
        why = "conflicting EFI runtime evidence" if runtime else "multiple on-disk bootloaders"
        ambiguity = f"Ambiguous bootloader ({why}): " + ", ".join(c.name for c in eligible)
    if ambiguity:
        supported = False
        hint = " Check ./bootloom detect" + (" and efibootmgr -v." if fw == "uefi" else ".")
        msg = ambiguity + ". Installation blocked." + hint
    elif active is None:
        supported = False
        msg = "No bootloader detected."
    elif active.supported:
        supported = True
        msg = f"Detected active bootloader: {active.name} ({active.confidence})."
        if len(active.config_paths) > 1:
            msg += " Multiple configuration paths found. Verify the target before installing."
    else:
        supported = False
        msg = f"Detected {active.name}: {UNSUPPORTED_REASON}"

    inaccessible = [e["mountpoint"] for e in mounts if e not in esps]
    if inaccessible:
        msg += " EFI storage not readable: " + ", ".join(inaccessible) + ". Detection is incomplete."
    return DetectionReport(
        firmware=fw,
        esps=mounts,
        efi_vars=efi,
        candidates=cands,
        active=active,
        supported=supported,
        message=msg,
        ambiguity=ambiguity,
    )
