"""Curated icon pack registry, cross-bootloader PNG resolver, and safe GitHub pack downloader."""
from functools import lru_cache
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request

from . import __version__, pngio

REPO_ICONPACKS_DIR = Path(__file__).resolve().parents[2] / "iconpacks"
USER_AGENT = f"bootloom/{__version__}"
SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")
SAFE_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
MAX_ARCHIVE_BYTES = 180_000_000
MAX_ICON_BYTES = 2_000_000
CACHE_TTL = 3600

CATEGORIES = ("all", "color", "palette", "minimal", "scifi", "builtin")

REPOS = {
    "hyperfluent": dict(
        repo="Coopydood/HyperFluent-GRUB-Theme", branch="main", subdir="arch/icons",
        label="HyperFluent", license="GPL-3.0",
        note="Clean modern gradient OS icons with wide distro coverage",
    ),
    "darkmatter": dict(
        repo="VandalByte/darkmatter-grub2-theme", branch="main", subdir="assets/icons-1440p/color",
        label="Darkmatter Color", license="GPL-3.0",
        note="Crisp 48px Darkmatter color OS badges",
    ),
    "darkmatter-white": dict(
        repo="VandalByte/darkmatter-grub2-theme", branch="main", subdir="assets/icons-1440p/white",
        label="Darkmatter White", license="GPL-3.0",
        note="Minimalist white Darkmatter OS silhouettes",
    ),
    "distro-grub": dict(
        repo="AdisonCavani/distro-grub-themes", branch="master", subdir="assets/icons",
        label="Distro GRUB", license="GPL-3.0",
        note="Popular clean white distro-grub-themes icon collection (87 icons)",
    ),
    "argon-color": dict(
        repo="stuarthayhurst/argon-grub-theme", branch="master", subdir="assets/icons/64px",
        label="Argon Color", license="GPL-3.0",
        note="Vibrant circular Argon 64px color badges",
    ),
    "vince-white": dict(
        repo="vinceliuice/grub2-themes", branch="master", subdir="assets/assets-white/icons-4k",
        label="Tela White", license="GPL-3.0",
        note="High-res 64px white flat distro silhouettes",
    ),
    "catppuccin-latte": dict(
        repo="catppuccin/grub", branch="main", subdir="src/catppuccin-latte-grub-theme/icons",
        label="Catppuccin Latte", license="MIT",
        note="Charcoal monochrome icons tuned for light Latte themes",
    ),
    "catppuccin-frappe": dict(
        repo="catppuccin/refind", branch="main", subdir="assets/frappe/icons",
        label="Catppuccin Frappe", license="MIT",
        note="Pastel Frappe emblems from catppuccin/refind",
    ),
    "catppuccin-macchiato": dict(
        repo="catppuccin/refind", branch="main", subdir="assets/macchiato/icons",
        label="Catppuccin Macchiato", license="MIT",
        note="Pastel Macchiato emblems from catppuccin/refind",
    ),
    "dracula-grub": dict(
        repo="dracula/grub", branch="master", subdir="dracula/icons",
        label="Dracula GRUB", license="MIT",
        note="Classic Dracula dark monochrome GRUB glyphs",
    ),
    "dedsec": dict(
        repo="ChrisTitusTech/Top-5-Bootloader-Themes", branch="main", subdir="themes/dedsec/icons",
        label="DedSec Color", license="MIT",
        note="Crisp colorful badges from Top-5-Bootloader-Themes",
    ),
    "vimix": dict(
        repo="ChrisTitusTech/Top-5-Bootloader-Themes", branch="main", subdir="themes/Vimix/icons",
        label="Vimix Minimal", license="MIT",
        note="Clean minimalist white Vimix OS emblems",
    ),
    "refind-regular": dict(
        repo="bobafetthotmail/refind-theme-regular", branch="master", subdir="icons/128-48",
        label="rEFInd Regular", license="AGPL-3.0",
        note="Classic high-res unboxed OS logos (128px/48px, 100+ icons)",
    ),
}

# Maps normalized lookup keys -> ordered candidate filenames (stems, lowercase, without .png)
# Only equivalent names belong here. A derivative should keep its own logo
# even when it is missing from a particular pack.
_EQUIVALENTS = (
    "arch archlinux arch-linux", "linuxmint linux-mint mint lmde", "manjaro manjarolinux manjaro.x86_64 manjaro.i686",
    "opensuse suse sles opensuse-leap opensuse-tumbleweed", "pop popos pop-os pop_os",
    "endeavouros endeavour", "garuda garudalinux", "kali kalilinux", "nixos nix",
    "elementary elementaryos", "zorin zorinos", "void voidlinux void_linux", "alpine alpinelinux",
    "rocky rockylinux", "alma almalinux", "rhel redhat", "raspbian raspios",
    "linux gnu-linux gnulinux tux", "windows windows11 windows10 win win8 win10 win7 windows7",
    "macos macosx mac apple osx darwin", "steamos steam", "chromeos chrome",
    "arcolinux arco", "mx-linux mx mxlinux", "neon kdeneon", "linux-lite linuxlite lite",
    "ubuntu-mate ubuntu_mate ubuntumate", "ubuntu-budgie ubuntu_budgie ubuntubudgie",
    "ubuntu-studio ubuntustudio", "vanilla-os vanillaos", "android android-x86 x86android",
    "efi uefi firmware func_firmware bios system-setup system_setup systemsetup",
    "memtest86 memtest memtest86+ tool_memtest", "recovery recover rescue systemrescuecd",
    "tool settings func_about tool_shell", "submenu advanced settings",
    "restart reboot reset func_reset", "shutdown poweroff halt power func_shutdown", "func_exit cancel",
)
CLASS_SYNONYMS = {key: group.split() for group in _EQUIVALENTS for key in group.split()}
# Quick styles point to real, attributed artwork. Selecting an explicit pack
# keeps its original pixels and only fills gaps from the other local sets.
LOGO_STYLES = {
    "brand": ("Tela Color", "tela-color"),
    "neon": ("Midnight", "cyberpunk"),
    "candy": ("Pastel", "catppuccin-pastel"),
    "glass": ("WhiteSur", "whitesur"),
    "outline": ("Minimal", "minimal-white"),
    "filled": ("Breeze", "breeze"),
    "tinted": ("Polar Night", "refind-nord"),
    "mono-badge": ("Medallion", "argon-mono"),
}
OS_CLASSES = frozenset("""
absolute academix aegeanlinux aix alt-linux anarchy anthonos aosc aryalinux asteroidos astra backbox
bedrock bluestar brunch bunsenlabs calculate-linux chimera clear condres crux crystal endless feren
fuduntu gameros gnome-os hyperbola knoppix korora lfs lineage lxle mabox midnightbsd netrunner pardus
peppermint pisilinux reborn redos salentos septor simply smartos solusos sparky tinycore trueos tuxedo-os
ubuntu-unity ubuntudde ultramarine voyager xerolinux batocera fydeos mandriva phoenixos pikaos remixos
4mlinux alma alpine android antergos antix arch archbang archcraft archlabs archman arcolinux artix asahi
bazzite blackarch bodhi cachyos centos chakra chromeos debian deepin devuan dragonflybsd elementary
endeavouros fedora freebsd freedos garuda gentoo ghostbsd guix haiku kali kaos kubuntu linux linux-lite
linuxmint lubuntu macos mageia manjaro mx-linux neon netbsd nixos nobara openbsd openmandriva opensuse
parrot pclinuxos pop puppy pureos q4os qubes raspbian reactos regolith rhel rocky rosa sabayon siduction
silverblue slackware solus steamos tails ubuntu ubuntu-budgie ubuntu-gnome ubuntu-mate ubuntu-studio
vanilla-os ventoy void windows xubuntu zorin
""".split())


def os_label(name):
    special = {"windows": "Windows", "macos": "macOS", "arch": "Arch Linux", "linuxmint": "Linux Mint",
               "nixos": "NixOS", "opensuse": "openSUSE", "kali": "Kali Linux", "pop": "Pop!_OS",
               "freebsd": "FreeBSD", "openbsd": "OpenBSD", "netbsd": "NetBSD", "steamos": "SteamOS",
               "cachyos": "CachyOS", "endeavouros": "EndeavourOS", "rhel": "Red Hat Enterprise Linux",
               "zorin": "Zorin OS", "chromeos": "ChromeOS", "mx-linux": "MX Linux", "alpine": "Alpine Linux"}
    return special.get(name, name.replace("-", " ").title())


def style_pack(key, style):
    return LOGO_STYLES.get(style, LOGO_STYLES["brand"])[1] if key in ("builtin", "auto", None, "") else key


class IconPackError(RuntimeError):
    pass


def user_iconpacks_dir():
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "bootloom" / "iconpacks"


def cache_dir():
    xdg = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    d = Path(xdg) / "bootloom" / "iconpacks"
    d.mkdir(parents=True, exist_ok=True)
    return d


def bundled_manifest():
    """key -> metadata dict from iconpacks/MANIFEST.tsv."""
    out = {}
    mf = REPO_ICONPACKS_DIR / "MANIFEST.tsv"
    if not mf.is_file():
        return out
    with open(mf, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            key = (row.get("key") or "").strip()
            if not key:
                continue
            out[key] = {
                "key": key,
                "label": row.get("label") or key,
                "category": row.get("category") or "color",
                "license": row.get("asset_terms") or row.get("license_spdx") or "unknown",
                "repo": row.get("source_repo") or "",
                "icon_count": int(row.get("icon_count") or 0),
                "native_px": row.get("native_px") or "",
                "bytes": int(row.get("bytes") or 0),
                "tree_sha256": row.get("tree_sha256") or "",
                "notes": row.get("notes") or "",
                "source": "bundled",
                "dir": REPO_ICONPACKS_DIR / key,
            }
    return out


def _scan_dir_packs(parent, source_tag):
    out = {}
    if not parent or not parent.is_dir():
        return out
    for sub in sorted(parent.iterdir()):
        if not sub.is_dir() or sub.name.startswith("."):
            continue
        pngs = list(sub.glob("*.png"))
        if not pngs:
            continue
        src_line = ""
        sf = sub / "SOURCE.txt"
        if sf.is_file():
            src_line = sf.read_text(encoding="utf-8", errors="replace").strip()
        out[sub.name] = {
            "key": sub.name,
            "label": sub.name.replace("-", " ").title(),
            "category": "downloaded",
            "license": "check LICENSE",
            "repo": "",
            "icon_count": len(pngs),
            "native_px": "",
            "bytes": sum(p.stat().st_size for p in pngs),
            "tree_sha256": "",
            "notes": src_line or f"Custom {source_tag} PNG icon pack ({len(pngs)} icons)",
            "source": source_tag,
            "dir": sub,
        }
    return out


def _rows_to_png_bytes(w, h, canvas):
    buf = io.BytesIO()
    pngio.encode_png(buf, w, h, canvas, compress_level=6)
    return buf.getvalue()


_LIGHT_BG_CACHE = {}


def pack_needs_light_bg(pack_dir):
    """Return True if a pack's opaque foreground glyphs are dark and read best on a light well."""
    if not pack_dir or not Path(pack_dir).is_dir():
        return False
    key = str(Path(pack_dir).resolve())
    if key in _LIGHT_BG_CACHE:
        return _LIGHT_BG_CACHE[key]
    stems = _pack_stem_map(Path(pack_dir))
    samples = []
    for cls in ("arch", "ubuntu", "fedora", "windows"):
        p = resolve_pack_icon(Path(pack_dir), cls, stem_map=stems)
        if p is not None:
            samples.append(p)
    if not samples:
        samples = sorted(Path(pack_dir).glob("*.png"))[:4]
    tot_luma = 0.0
    tot_w = 0.0
    for p in samples:
        try:
            w, h, rows = pngio.read_png(p)
        except Exception:
            continue
        step = max(1, min(w, h) // 16)
        for y in range(0, h, step):
            r = rows[y]
            for x in range(0, w, step):
                a = r[x * 4 + 3]
                if a < 96:
                    continue
                wt = a / 255.0
                luma = (0.299 * r[x * 4] + 0.587 * r[x * 4 + 1] + 0.114 * r[x * 4 + 2]) / 255.0
                tot_luma += luma * wt
                tot_w += wt
    res = bool(tot_w > 0 and (tot_luma / tot_w) < 0.38)
    _LIGHT_BG_CACHE[key] = res
    return res


def available(base_dir=None):
    """All usable icon packs (bundled + user/downloaded + project-local + builtin)."""
    packs = {}
    packs.update(bundled_manifest())
    for k, meta in _scan_dir_packs(user_iconpacks_dir(), "downloaded").items():
        if k not in packs:
            packs[k] = meta
    if base_dir is not None:
        for local_dir in (Path(base_dir) / "iconpacks", Path(base_dir) / "assets" / "iconpacks"):
            if local_dir.resolve() != REPO_ICONPACKS_DIR.resolve():
                for k, meta in _scan_dir_packs(local_dir, "local").items():
                    if k not in packs:
                        packs[k] = meta
    packs["builtin"] = {
        "key": "builtin",
        "label": "OS logo styles",
        "category": "builtin",
        "license": "Mixed",
        "repo": "bootloom",
        "icon_count": len(logo_items()),
        "native_px": "64x64",
        "bytes": 0,
        "tree_sha256": "",
        "notes": "OS logos from local packs. Each pack retains its own license.",
        "source": "builtin",
        "dir": None,
        "light_bg": False,
    }
    for v in packs.values():
        if "light_bg" not in v:
            v["light_bg"] = pack_needs_light_bg(v.get("dir"))
    return packs


def find_pack_dir(key, base_dir=None):
    """Return directory Path for `key`, or None when `key == 'builtin'`. Raises ValueError if missing."""
    k = (key or "builtin").strip().lower()
    if not k or k == "builtin":
        return None
    if k == "auto":
        k = "tela-color"
    # Resolving one key must not decode thumbnails for every other installed pack.
    bundled = bundled_manifest().get(k)
    if bundled and bundled["dir"].is_dir():
        return bundled["dir"]
    base_roots = [Path(base_dir) / "iconpacks", Path(base_dir) / "assets" / "iconpacks"] if base_dir else []
    for candidate_root in [user_iconpacks_dir(), *base_roots, REPO_ICONPACKS_DIR]:
        p = candidate_root / k
        if p.is_dir() and any(p.glob("*.png")):
            return p
    packs = available(base_dir=base_dir)
    raise IconPackError(f"icon pack '{key}' not found (available: {', '.join(sorted(packs))})")


def _pack_stem_map(pack_dir):
    return {p.stem.lower(): p for p in sorted(pack_dir.glob("*.png"))}


def resolve_pack_icon(pack_dir, name, stem_map=None):
    """Find best matching PNG Path inside `pack_dir` for GRUB class or rEFInd icon name."""
    if not pack_dir or not pack_dir.is_dir():
        return None
    stems = stem_map if stem_map is not None else _pack_stem_map(pack_dir)
    return _lookup(stems, name)


def _lookup(stems, name):
    raw = name.lower()
    short = raw[3:] if raw.startswith("os_") else raw
    keys = (raw, short, *CLASS_SYNONYMS.get(short, ()))
    for key in keys:
        for candidate in (key, "os_" + key):
            if candidate in stems:
                return stems[candidate]
    return None


@lru_cache(maxsize=1)
def _fallback_logos():
    result = {}
    for meta in bundled_manifest().values():
        for name, path in _pack_stem_map(meta["dir"]).items():
            result.setdefault(name, path)
    return result


def logo_for(stems, name):
    """Prefer a matching logo in this pack, then an exact mark from the bundled catalog."""
    match = _lookup(stems, name)
    # The Cyberpunk macOS mark is black on black. Use the light Apple silhouette on dark menus.
    if match and isinstance(match, Path) and match.parent == REPO_ICONPACKS_DIR / "cyberpunk" and (
            name.removeprefix("os_") in CLASS_SYNONYMS["macos"]):
        white = resolve_pack_icon(REPO_ICONPACKS_DIR / "minimal-white", "macos")
        if white:
            return white
    return match or _lookup(_fallback_logos(), name)


def logo_pixels(path, size, trim=False):
    """Remove oversized transparent gutters for quick styles, keeping native pack art intact."""
    w, h, rows = pngio.read_png(path)
    if trim:
        bounds = []
        for y, row in enumerate(rows):
            alpha = row[3::4]
            if alpha.strip(b"\0"):
                bounds.append((y, w - len(alpha.lstrip(b"\0")), len(alpha.rstrip(b"\0"))))
        if bounds:
            x0, x1 = min(b[1] for b in bounds), max(b[2] for b in bounds)
            y0, y1 = bounds[0][0], bounds[-1][0] + 1
            pad = max(1, round(max(x1 - x0, y1 - y0) * 0.05))
            x0, x1 = max(0, x0 - pad), min(w, x1 + pad)
            y0, y1 = max(0, y0 - pad), min(h, y1 + pad)
            rows = [row[4*x0:4*x1] for row in rows[y0:y1]]
            w, h = x1 - x0, y1 - y0
    return pngio.resize_rgba_contain(w, h, rows, size, size)


def logo_items():
    return sorted(OS_CLASSES | {"submenu", "recovery", "efi", "memtest", "restart", "shutdown"})


def pack_sample_strip(pack_key, base_dir=None, icon_style="brand", tile=24, gap=4):
    """Build a crisp horizontal 6-icon PNG sample strip (bytes) for Browser Studio cards."""
    from . import icons
    sample_classes = ("arch", "ubuntu", "fedora", "debian", "windows", "shutdown")
    n = len(sample_classes)
    W = n * tile + (n - 1) * gap
    H = tile
    canvas = [bytearray(W * 4) for _ in range(H)]
    pack_dir = find_pack_dir(style_pack(pack_key, icon_style), base_dir=base_dir)
    stems = _pack_stem_map(pack_dir) if pack_dir else None
    eff_style = "brand" if icon_style == "none" else icon_style
    for idx, cls in enumerate(sample_classes):
        x0 = idx * (tile + gap)
        src = logo_for(stems, cls)
        if src is not None:
            try:
                scaled = logo_pixels(src, tile, trim=pack_key in ("builtin", "auto"))
            except Exception:
                scaled = icons.render(icons.GLYPHS[cls], eff_style, (235, 240, 248), (110, 175, 255), (255, 255, 255), size=tile, panel=(20, 26, 38), icon_name=cls)
        else:
            scaled = icons.render(icons.GLYPHS[cls], eff_style, (235, 240, 248), (110, 175, 255), (255, 255, 255), size=tile, panel=(20, 26, 38), icon_name=cls)
        for j in range(tile):
            canvas[j][x0 * 4:(x0 + tile) * 4] = bytes(scaled[j])
    return _rows_to_png_bytes(W, H, canvas)


def list_pack_items(pack_key, base_dir=None):
    """Sorted list of safe icon names present in `pack_key`."""
    if (pack_key or "builtin").strip().lower() in ("", "builtin"):
        return logo_items()
    pack_dir = find_pack_dir(pack_key, base_dir=base_dir)
    return sorted(p.stem for p in pack_dir.glob("*.png"))


def pack_icon_bytes(pack_key, name, base_dir=None, icon_style="brand", tile=36):
    """Render/scale a single icon tile PNG from `pack_key` cleanly for Studio inspection."""
    clean = (name or "").strip()
    if not clean or "/" in clean or "\\" in clean or ".." in clean:
        raise IconPackError(f"invalid icon name '{name}'")
    pack_dir = find_pack_dir(style_pack(pack_key, icon_style), base_dir=base_dir)
    src = logo_for(_pack_stem_map(pack_dir), clean)
    if src is None:
        raise IconPackError(f"icon '{clean}' not found in pack '{pack_key}'")
    scaled = logo_pixels(src, tile, trim=pack_key in ("builtin", "auto"))
    return _rows_to_png_bytes(tile, tile, scaled)


def _http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        remaining = e.headers.get("X-RateLimit-Remaining") if e.headers else None
        if e.code == 429 or (e.code == 403 and (remaining == "0" or "rate limit" in (e.reason or "").lower())):
            raise IconPackError("GitHub API rate limit exceeded; wait a few minutes or use a known pack key directly")
        raise IconPackError(f"GitHub request failed (HTTP {e.code}) for {url}")
    except urllib.error.URLError as e:
        raise IconPackError(f"network error fetching {url}: {e.reason}")


def resolve_repo_spec(spec):
    """Map curated REPOS key or `owner/repo` string -> (repo, branch, subdir, label)."""
    s = (spec or "").strip()
    if s in REPOS:
        r = REPOS[s]
        return r["repo"], r["branch"], r.get("subdir", ""), r["label"]
    parts = [p for p in s.split("/") if p]
    if len(parts) >= 2 and all(re.match(r"^[A-Za-z0-9._-]+$", p) for p in parts[:2]):
        repo = f"{parts[0]}/{parts[1]}"
        subdir = "/".join(parts[2:]) if len(parts) > 2 else ""
        return repo, None, subdir, parts[1]
    raise IconPackError(f"unknown icon repo '{spec}'. Use a catalog key ({', '.join(sorted(REPOS))}) or owner/repo")


def list_repo_icon_dirs(spec, refresh=False):
    """Browse GitHub repo tree (read-only) to find directories containing PNG icons."""
    repo, branch, _, _ = resolve_repo_spec(spec)
    cf = cache_dir() / f"tree_{repo.replace('/', '__')}.json"
    if cf.is_file() and not refresh:
        try:
            cached = json.loads(cf.read_text(encoding="utf-8"))
            if time.time() - cached.get("fetched_at", 0) < CACHE_TTL:
                return cached["dirs"]
        except (OSError, ValueError):
            pass
    if branch is None:
        meta = _http_json(f"https://api.github.com/repos/{repo}")
        branch = meta.get("default_branch") or "main"
    tree = _http_json(f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1")
    counts = {}
    samples = {}
    for item in tree.get("tree", []):
        if item.get("type") != "blob":
            continue
        p = item.get("path", "")
        low = p.lower()
        if not low.endswith(".png") or ("icon" not in low and "/os_" not in low):
            continue
        d = p.rsplit("/", 1)[0] if "/" in p else "."
        counts[d] = counts.get(d, 0) + 1
        samples.setdefault(d, []).append(Path(p).name)
    dirs = [
        dict(repo=repo, branch=branch, subdir=d, count=c, samples=sorted(samples[d])[:8])
        for d, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    cf.write_text(json.dumps(dict(repo=repo, branch=branch, fetched_at=time.time(), dirs=dirs)), encoding="utf-8")
    return dirs


def download_pack(spec, subdir="", pack_key=None, dest_root=None, max_px=128):
    """Download PNGs and available notices from a GitHub archive without executing scripts."""
    repo, branch, cfg_sub, label = resolve_repo_spec(spec)
    chosen_sub = (subdir or cfg_sub or "").strip("/")
    key_raw = (pack_key or (spec if spec in REPOS else f"{repo.split('/')[1]}-{chosen_sub.split('/')[-1] or 'icons'}")).lower()
    safe_key = SAFE_NAME_RE.sub("-", key_raw).strip(".-_")[:48] or "custom-pack"
    if not SAFE_KEY_RE.match(safe_key):
        safe_key = "pack-" + safe_key.lstrip("-_")[:42]

    root = Path(dest_root) if dest_root else user_iconpacks_dir()
    dest = root / safe_key

    branches = [branch] if branch else ["main", "master"]
    data = None
    used_branch = branches[0]
    for br in branches:
        url = f"https://codeload.github.com/{repo}/tar.gz/refs/heads/{br}"
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https":
            raise IconPackError(f"only https:// downloads allowed, got {url}")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                chunks, total = [], 0
                while True:
                    buf = resp.read(65536)
                    if not buf:
                        break
                    total += len(buf)
                    if total > MAX_ARCHIVE_BYTES:
                        raise IconPackError(f"archive for {repo} exceeds {MAX_ARCHIVE_BYTES // 1_000_000} MB limit")
                    chunks.append(buf)
                data = b"".join(chunks)
                used_branch = br
                break
        except urllib.error.HTTPError as e:
            if e.code == 404 and br != branches[-1]:
                continue
            raise IconPackError(f"download failed (HTTP {e.code}) for {url}")
        except urllib.error.URLError as e:
            raise IconPackError(f"download error for {url}: {e.reason}")

    if not data:
        raise IconPackError(f"empty archive from {repo}")

    tf = tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
    notices = []
    dir_blobs = {}
    for m in tf.getmembers():
        if not m.isfile() or m.issym() or m.islnk():
            continue
        norm = m.name.replace("\\", "/")
        if ".." in norm.split("/"):
            continue
        rel = norm.split("/", 1)[1] if "/" in norm else norm
        low = rel.lower()
        fname = Path(rel).name
        if not low.endswith(".png") and re.fullmatch(
                r"(?:licen[cs]e|copying|notice|credits)(?:[._-][\w.-]+)?", fname, re.I):
            notices.append((Path(rel), m))
            continue
        if not low.endswith(".png"):
            continue
        d = str(Path(rel).parent).replace("\\", "/")
        if d == ".":
            d = ""
        if chosen_sub and d != chosen_sub:
            continue
        if m.size > MAX_ICON_BYTES:
            continue
        f = tf.extractfile(m)
        if not f:
            continue
        raw = f.read(MAX_ICON_BYTES + 1)
        if len(raw) > MAX_ICON_BYTES or raw[:8] != pngio.PNG_SIG:
            continue
        safe_fn = SAFE_NAME_RE.sub("_", fname).strip("._")
        if not safe_fn.lower().endswith(".png"):
            continue
        dir_blobs.setdefault(d, {})[safe_fn] = raw

    if not dir_blobs:
        raise IconPackError(f"no valid PNG icons found in {repo}" + (f" subdir '{chosen_sub}'" if chosen_sub else ""))
    best_dir = chosen_sub if chosen_sub in dir_blobs else max(dir_blobs, key=lambda k: len(dir_blobs[k]))
    blobs = dir_blobs[best_dir]

    # Retain all applicable notices, even when COPYING precedes LICENSE or the
    # selected theme has its own license below the collection's root.
    selected = Path(best_dir)
    documents = {"LICENSE": [], "COPYING.txt": []}
    budget = 200_000
    for path, member in notices:
        if path.parent != selected and path.parent not in selected.parents:
            continue
        if member.size > budget:
            raise IconPackError("icon pack notices exceed 200000 bytes")
        budget -= member.size
        target = "LICENSE" if path.name.lower().startswith(("license", "licence")) else "COPYING.txt"
        with tf.extractfile(member) as stream:
            documents[target].append(stream.read(member.size))
    if not documents["LICENSE"] and documents["COPYING.txt"]:
        documents["LICENSE"] = documents.pop("COPYING.txt")

    if dest.is_symlink() or any((dest / name).is_symlink() for name in (*blobs, *documents, "SOURCE.txt")):
        raise IconPackError("refusing a symlink in the icon pack destination")
    dest.mkdir(parents=True, exist_ok=True)
    saved_count = 0
    for fname, raw in sorted(blobs.items()):
        tmp_buf = io.BytesIO(raw)
        # Validate and optionally normalize oversized/sub-8-bit PNGs to 8-bit RGBA
        tpath = dest / fname
        tpath.write_bytes(raw)
        try:
            w, h, rows = pngio.read_png(tpath)
            if max_px and (w > max_px or h > max_px):
                scaled = pngio.resize_rgba_contain(w, h, rows, max_px, max_px)
                pngio.write_png(tpath, max_px, max_px, scaled)
        except pngio.PngError:
            tpath.unlink(missing_ok=True)
            continue
        saved_count += 1

    if not saved_count:
        raise IconPackError(f"no decodable PNG icons extracted from {repo}")
    for name, parts in documents.items():
        if parts:
            (dest / name).write_bytes(b"\n\n".join(parts))
    (dest / "SOURCE.txt").write_text(
        f"{label} | https://github.com/{repo} ({used_branch}:{best_dir or '.'}) | {saved_count} PNG icons\n",
        encoding="utf-8",
    )
    return dict(key=safe_key, label=label, dir=str(dest), count=saved_count, subdir=best_dir)
