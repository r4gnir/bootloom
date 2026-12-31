"""Distro detection, /boot filesystem checks, resolution probing, and grub.cfg entry listing."""
import os
import re
import shutil

FAMILIES = {
    "debian": dict(label="Debian / Ubuntu / Mint family", cfg="/boot/grub/grub.cfg", themes="/boot/grub/themes",
                   mkconfig=("grub-mkconfig",), hint="sudo apt install grub-common python3", kernel_hooks=True),
    "arch": dict(label="Arch / Manjaro / EndeavourOS family", cfg="/boot/grub/grub.cfg", themes="/boot/grub/themes",
                 mkconfig=("grub-mkconfig",), hint="sudo pacman -S grub freetype2 python", kernel_hooks=False),
    "fedora": dict(label="Fedora / RHEL / CentOS / Rocky / Alma family", cfg="/boot/grub2/grub.cfg",
                   themes="/boot/grub2/themes", mkconfig=("grub2-mkconfig", "grub-mkconfig"),
                   hint="sudo dnf install grub2-tools grub2-tools-extra python3", kernel_hooks=False),
    "suse": dict(label="openSUSE / SLE family", cfg="/boot/grub2/grub.cfg", themes="/boot/grub2/themes",
                 mkconfig=("grub2-mkconfig", "grub-mkconfig"), hint="sudo zypper install grub2 python3", kernel_hooks=False),
    "void": dict(label="Void Linux", cfg="/boot/grub/grub.cfg", themes="/boot/grub/themes",
                 mkconfig=("grub-mkconfig",), hint="sudo xbps-install -S grub python3", kernel_hooks=False),
    "gentoo": dict(label="Gentoo", cfg="/boot/grub/grub.cfg", themes="/boot/grub/themes",
                   mkconfig=("grub-mkconfig",), hint="sudo emerge sys-boot/grub dev-lang/python", kernel_hooks=False),
    "alpine": dict(label="Alpine", cfg="/boot/grub/grub.cfg", themes="/boot/grub/themes",
                   mkconfig=("grub-mkconfig",), hint="sudo apk add grub python3", kernel_hooks=False),
    "solus": dict(label="Solus", cfg="/boot/grub/grub.cfg", themes="/boot/grub/themes",
                  mkconfig=("grub-mkconfig",), hint="sudo eopkg install grub2 python3", kernel_hooks=False),
    "generic": dict(label="Other (GRUB in /boot/grub)", cfg="/boot/grub/grub.cfg", themes="/boot/grub/themes",
                    mkconfig=("grub-mkconfig", "grub2-mkconfig"), hint="install GRUB and Python 3 with your package manager",
                    kernel_hooks=False),
}

IDS = {
    "debian": "debian", "ubuntu": "debian", "linuxmint": "debian", "pop": "debian", "elementary": "debian",
    "zorin": "debian", "kali": "debian", "raspbian": "debian", "devuan": "debian", "neon": "debian",
    "mx": "debian", "deepin": "debian", "parrot": "debian", "lmde": "debian",
    "arch": "arch", "archarm": "arch", "manjaro": "arch", "endeavouros": "arch", "garuda": "arch",
    "artix": "arch", "cachyos": "arch", "arcolinux": "arch",
    "fedora": "fedora", "rhel": "fedora", "centos": "fedora", "rocky": "fedora", "almalinux": "fedora",
    "ol": "fedora", "nobara": "fedora", "amzn": "fedora",
    "opensuse": "suse", "opensuse-leap": "suse", "opensuse-tumbleweed": "suse", "sles": "suse", "sled": "suse",
    "void": "void", "gentoo": "gentoo", "alpine": "alpine", "solus": "solus",
}
LIKE = {"debian": "debian", "ubuntu": "debian", "arch": "arch", "fedora": "fedora", "rhel": "fedora",
        "centos": "fedora", "suse": "suse", "opensuse": "suse", "gentoo": "gentoo"}
UNSUPPORTED = {"nixos": "NixOS configures GRUB declaratively (boot.loader.grub.*); a script cannot change that "
                        "safely. Use your configuration.nix instead."}

_WORD = r"""(?:'[^']*'|"(?:[^"\\]|\\.)*"|\\.|[^\s'"\\{])+"""
_ENTRY_RE = re.compile(r"^(?P<ind>\s*)(?P<kw>menuentry|submenu)\s+(?P<title>" + _WORD + r")(?P<rest>.*)$")


def parse_os_release(text):
    d = {}
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            d[k.strip()] = v.strip().strip('"').strip("'")
    return d


def detect(os_release_text):
    """Return (family_key or None, os_name). family None means: ask the user."""
    d = parse_os_release(os_release_text or "")
    name = d.get("PRETTY_NAME") or d.get("NAME") or "unknown"
    ident = d.get("ID", "").lower()
    if ident in UNSUPPORTED:
        return "unsupported:" + ident, name
    if ident in IDS:
        return IDS[ident], name
    for like in d.get("ID_LIKE", "").lower().split():
        if like in UNSUPPORTED:
            return "unsupported:" + like, name
        if like in LIKE:
            return LIKE[like], name
    return None, name


def read_os_release(root="/"):
    for p in ("etc/os-release", "usr/lib/os-release"):
        try:
            with open(os.path.join(root, p), encoding="utf-8") as f:
                return f.read()
        except OSError:
            continue
    return ""


def find_command(names, extra_dirs=("/usr/sbin", "/usr/bin", "/sbin", "/bin", "/usr/local/sbin")):
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    for d in extra_dirs:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return p
    return None


def resolve_cfg(family, root="/"):
    """Match the probe's two managed paths. An EFI forwarding stub is never a target."""
    primary = FAMILIES[family]["cfg"]
    for path in (primary, "/boot/grub/grub.cfg", "/boot/grub2/grub.cfg"):
        if os.path.isfile(os.path.join(root, path.lstrip("/"))):
            return path
    return primary


def detect_resolution():
    """Native panel size from the framebuffer or DRM, or None."""
    try:
        with open("/sys/class/graphics/fb0/virtual_size", encoding="ascii") as f:
            w, h = f.read().strip().split(",")
            if int(w) >= 640 and int(h) >= 480:
                return int(w), int(h)
    except (OSError, ValueError):
        pass
    try:
        base = "/sys/class/drm"
        for card in sorted(os.listdir(base)):
            st = os.path.join(base, card, "status")
            md = os.path.join(base, card, "modes")
            if os.path.exists(st) and open(st).read().strip() == "connected" and os.path.exists(md):
                first = open(md).readline().strip()
                if "x" in first:
                    w, h = first.split("x")
                    return int(w), int(h)
    except (OSError, ValueError):
        pass
    return None


def boot_filesystem(target="/boot/grub", mounts_file="/proc/mounts"):
    """Return (fs_type, device, mountpoint) owning `target`, or (None, None, None)."""
    try:
        with open(mounts_file, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return None, None, None
    best_mp = ""
    best = (None, None, None)
    probe = os.path.normpath(target)
    for ln in lines:
        parts = ln.split()
        if len(parts) < 3:
            continue
        dev, mp, fs = parts[0], parts[1].replace("\\040", " "), parts[2]
        if fs in ("autofs", "rootfs", "devtmpfs", "tmpfs"):
            continue
        if probe == mp or probe.startswith(mp.rstrip("/") + "/") or mp == "/":
            if len(mp) > len(best_mp):
                best_mp = mp
                best = (fs, dev, mp)
    return best


def is_unwritable_grubenv_fs(fs_type, device=""):
    """True when GRUB cannot safely write grubenv at boot (would emit 'sparse file not allowed')."""
    if not fs_type:
        return False
    fs = fs_type.lower()
    if fs in ("btrfs", "zfs", "f2fs", "squashfs", "overlay"):
        return True
    if device and ("/mapper/" in device or device.startswith("/dev/dm-")):
        return True
    return False


def _unquote_word(word):
    out, i = [], 0
    while i < len(word):
        c = word[i]
        if c == "'":
            j = word.index("'", i + 1)
            out.append(word[i + 1:j])
            i = j + 1
        elif c == '"':
            i += 1
            while word[i] != '"':
                if word[i] == "\\" and word[i + 1] in '"\\$`':
                    i += 1
                out.append(word[i])
                i += 1
            i += 1
        elif c == "\\":
            out.append(word[i + 1])
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def list_menu_entries_status(cfg_path=None):
    """Read-only parse of grub.cfg returning (entries, error_kind: ''|'missing'|'permission'|'error')."""
    if cfg_path is None:
        fam, _ = detect(read_os_release("/"))
        cfg_path = resolve_cfg(fam if fam and not fam.startswith("unsupported:") else "generic", "/")
    try:
        with open(cfg_path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except PermissionError:
        return [], "permission"
    except FileNotFoundError:
        return [], "missing"
    except OSError:
        return [], "error"
    entries = []
    top_idx = 0
    for ln in text.splitlines():
        m = _ENTRY_RE.match(ln)
        if not m:
            continue
        try:
            title = _unquote_word(m.group("title"))
        except (ValueError, IndexError):
            continue
        classes = re.findall(r"--class\s+([A-Za-z0-9._-]+)", m.group("rest"))
        top_level = len(m.group("ind")) == 0
        entries.append(dict(
            index=top_idx if top_level else None,
            title=title,
            primary_class=classes[0] if classes else "gnu-linux",
            classes=classes,
            kind=m.group("kw"),
            top_level=top_level,
        ))
        if top_level:
            top_idx += 1
    return entries, ""


def list_menu_entries(cfg_path=None):
    """Read-only parse of grub.cfg returning top-level/submenu entries for UI/wizard selection."""
    return list_menu_entries_status(cfg_path)[0]
