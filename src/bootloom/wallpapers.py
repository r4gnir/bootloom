"""Curated 4K/ricing wallpaper repository catalog & stdlib downloader."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import __version__
from .build import IMAGE_EXT, MAX_IMAGE_BYTES

USER_AGENT = f"bootloom/{__version__}"
CACHE_TTL = 86400

REPOS = {
    "d3ext-aesthetic": dict(
        repo="D3Ext/aesthetic-wallpapers", branch="main",
        label="D3Ext Aesthetic Wallpapers",
        tags=("aesthetic", "4k", "minimal", "anime", "dark", "cyberpunk"),
        note="Curated aesthetic, dark, minimal, anime, and cyberpunk backgrounds",
    ),
    "dharmx-walls": dict(
        repo="dharmx/walls", branch="main",
        label="dharmx/walls (r/unixporn staple)",
        tags=("unixporn", "abstract", "monochrome", "dark", "minimal", "4k"),
        note="Categorized high-res Linux ricing wallpapers favored on r/unixporn",
    ),
    "jakoolit-bank": dict(
        repo="JaKooLit/Wallpaper-Bank", branch="main",
        label="JaKooLit Wallpaper Bank",
        tags=("hyprland", "fantasy", "dark", "anime", "landscape", "4k"),
        note="High-resolution dark, fantasy, and landscape wallpapers for Hyprland",
    ),
    "ml4w-walls": dict(
        repo="mylinuxforwork/wallpaper", branch="main",
        label="MyLinuxForWork Wallpapers",
        tags=("hyprland", "minimal", "modern", "4k"),
        note="Clean modern desktop and tiling-WM wallpapers from ML4W",
    ),
    "catppuccin-walls": dict(
        repo="zhichaoh/catppuccin-wallpapers", branch="main",
        label="Catppuccin Wallpapers",
        tags=("catppuccin", "pastel", "minimal", "anime"),
        note="Community wallpapers tailored to Catppuccin Mocha/Macchiato/Frappe/Latte",
    ),
    "catppuccin-mocha": dict(
        repo="Orangci/walls-catppuccin-mocha", branch="main",
        label="Catppuccin Mocha Walls",
        tags=("catppuccin", "mocha", "dark"),
        note="Curated dark pastel wallpapers for Catppuccin Mocha",
    ),
    "nordic-walls": dict(
        repo="linuxdotexe/nordic-wallpapers", branch="master",
        label="Nordic Wallpapers",
        tags=("nord", "arctic", "minimal"),
        note="Cool arctic Nord-palette wallpapers",
    ),
    "michaelscopic": dict(
        repo="michaelScopic/Wallpapers", branch="main",
        label="michaelScopic Unixporn Archive",
        tags=("tokyo-night", "pastel", "space", "anime"),
        note="Large categorized archive (>1.6 GB; browse and download individual picks)",
    ),
    "frenzy-walls": dict(
        repo="FrenzyExists/wallpapers", branch="main",
        label="FrenzyExists Wallpapers",
        tags=("4k", "aesthetic", "dark"),
        note="High-resolution minimalist and dark ricing wallpapers",
    ),
}

SKIP_DIR_PARTS = ("cached", "thumb", "thumbs", "thumbnails", ".github", "preview", "previews")
SAFE_FILE_RE = re.compile(r"[^A-Za-z0-9._-]+")


class WallpaperError(Exception):
    pass


def cache_dir():
    base = Path(os.environ.get("XDG_CACHE_HOME", "~/.cache")).expanduser()
    d = base / "bootloom" / "repos"
    d.mkdir(parents=True, exist_ok=True)
    return d


def resolve_repo_spec(spec):
    """Map catalog key or 'owner/repo' string -> (repo_slug, branch)."""
    s = (spec or "d3ext-aesthetic").strip()
    if s in REPOS:
        return REPOS[s]["repo"], REPOS[s]["branch"]
    if re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", s):
        return s, None
    raise WallpaperError(f"unknown wallpaper repo '{spec}'. Use a catalog key ({', '.join(sorted(REPOS))}) or owner/repo")


def _http_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 429 or (e.code == 403 and e.headers.get("X-RateLimit-Remaining") == "0"):
            raise WallpaperError("GitHub API rate limit reached; try again later or pass a direct image URL")
        if e.code == 403:
            raise WallpaperError(f"GitHub HTTP 403 (forbidden) for {url}")
        if e.code == 404:
            raise WallpaperError(f"GitHub resource not found: {url}")
        raise WallpaperError(f"GitHub HTTP {e.code} for {url}")
    except urllib.error.URLError as e:
        raise WallpaperError(f"network error contacting GitHub: {e.reason}")


def fetch_tree(spec, refresh=False):
    """Return list of image dicts from a curated or custom GitHub repository (cached 24h)."""
    repo, branch = resolve_repo_spec(spec)
    cf = cache_dir() / f"{repo.replace('/', '__')}.json"
    if not refresh and cf.is_file():
        try:
            cached = json.loads(cf.read_text(encoding="utf-8"))
            if time.time() - cached.get("fetched_at", 0) < CACHE_TTL:
                return cached["files"]
        except (OSError, ValueError):
            pass

    if branch is None:
        meta = _http_json(f"https://api.github.com/repos/{repo}")
        branch = meta.get("default_branch") or "main"

    try:
        tree = _http_json(f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1")
    except WallpaperError as e:
        if "not found" in str(e).lower():
            meta = _http_json(f"https://api.github.com/repos/{repo}")
            branch = meta.get("default_branch") or "master"
            tree = _http_json(f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1")
        else:
            raise

    files = []
    for item in tree.get("tree", []):
        if item.get("type") != "blob":
            continue
        p = item.get("path", "")
        low = p.lower()
        if not low.endswith(IMAGE_EXT):
            continue
        parts = low.split("/")
        if any(part in SKIP_DIR_PARTS for part in parts[:-1]):
            continue
        sz = int(item.get("size") or 0)
        if sz > MAX_IMAGE_BYTES:
            continue
        encoded_path = "/".join(urllib.parse.quote(seg) for seg in p.split("/"))
        raw_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{encoded_path}"
        files.append(dict(
            repo=repo,
            branch=branch,
            path=p,
            name=Path(p).name,
            category=parts[0] if len(parts) > 1 else "root",
            ext=Path(p).suffix.lower(),
            size=sz,
            raw_url=raw_url,
        ))
    # Prefer PNGs first (full color/blur analysis), then larger/higher-res files
    files.sort(key=lambda f: (0 if f["ext"] == ".png" else 1, f["path"].lower()))
    cf.write_text(json.dumps(dict(repo=repo, branch=branch, fetched_at=time.time(), files=files)), encoding="utf-8")
    return files


def filter_wallpapers(files, query="", png_only=False, limit=60):
    q = (query or "").strip().lower()
    out = []
    for f in files:
        if png_only and f["ext"] != ".png":
            continue
        if q and q not in f["path"].lower() and q not in f["category"].lower():
            continue
        out.append(f)
        if limit and len(out) >= limit:
            break
    return out


def _save_unique(dest, data):
    """Reserve a fresh name atomically, including when another upload is in flight."""
    if dest.parent.is_symlink():
        raise WallpaperError("wallpaper directory must not be a symlink")
    for n in range(10000):
        path = dest if n == 0 else dest.with_name(f"{dest.stem}-{n}{dest.suffix}")
        try:
            stream = path.open("xb")
        except FileExistsError:
            continue
        with stream:
            stream.write(data)
        return path
    raise WallpaperError("too many wallpapers with the same filename")


def convert_to_png(src_path, dst_png=None):
    """Optionally convert a downloaded JPEG to PNG using system magick/convert/ffmpeg if present."""
    src = Path(src_path)
    dst = Path(dst_png) if dst_png else src.with_suffix(".png")
    magick = shutil.which("magick") or shutil.which("convert")
    ffmpeg = shutil.which("ffmpeg")
    if not (magick or ffmpeg):
        return None
    with tempfile.TemporaryDirectory(prefix="bootloom-convert-") as tmp:
        target = Path(tmp) / "converted.png"
        cmd = ([magick, str(src.absolute()), str(target)] if magick else
               [ffmpeg, "-n", "-i", str(src.absolute()), str(target)])
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0 and target.is_file() and target.stat().st_size <= MAX_IMAGE_BYTES:
            data = target.read_bytes()
            if data.startswith(b"\x89PNG\r\n\x1a\n"):
                return _save_unique(dst, data)
    return None


def resize_cover_native(src_path, dst_png, width, height, stretch=False):
    """Fast cover-scale (or stretch) conversion to PNG using magick/convert/ffmpeg if available."""
    src = Path(src_path)
    dst = Path(dst_png)
    magick = shutil.which("magick") or shutil.which("convert")
    ffmpeg = shutil.which("ffmpeg")
    if not (magick or ffmpeg):
        return None
    with tempfile.TemporaryDirectory(prefix="bootloom-resize-", dir=dst.parent) as tmp:
        target = Path(tmp) / "scaled.png"
        if magick:
            geom = f"{width}x{height}!" if stretch else f"{width}x{height}^"
            cmd = [magick, str(src.absolute()), "-resize", geom, "-gravity", "center", "-extent", f"{width}x{height}", str(target)]
        else:
            vf = (f"scale={width}:{height}" if stretch else
                  f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}")
            cmd = [ffmpeg, "-loglevel", "error", "-n", "-i", str(src.absolute()), "-vf", vf, "-frames:v", "1", str(target)]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0 and target.is_file() and target.stat().st_size <= MAX_IMAGE_BYTES:
            data = target.read_bytes()
            if data.startswith(b"\x89PNG\r\n\x1a\n"):
                target.replace(dst)
                return dst
    return None


def save_image(data, out_dir, filename, to_png=False):
    """Use the detected format and never give a converter an existing user file."""
    if len(data) > MAX_IMAGE_BYTES:
        raise WallpaperError("image exceeds 40 MB limit")
    name = SAFE_FILE_RE.sub("_", Path(filename).name).strip("._") or "wallpaper.png"
    dest = Path(out_dir) / name
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        dest = dest.with_suffix(".png")
    elif data.startswith(b"\xff\xd8"):
        if dest.suffix.lower() not in (".jpg", ".jpeg"):
            dest = dest.with_suffix(".jpg")
    else:
        raise WallpaperError(f"{name}: not a valid PNG or JPEG image")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if to_png and dest.suffix.lower() != ".png":
        with tempfile.TemporaryDirectory(prefix="bootloom-upload-") as tmp:
            src = Path(tmp) / "source.jpg"
            src.write_bytes(data)
            converted = convert_to_png(src, dest.with_suffix(".png"))
            if converted is not None:
                return converted
    return _save_unique(dest, data)


def download_image(url, out_dir, filename=None, to_png=False):
    """Download one PNG/JPEG wallpaper safely into out_dir and return the saved Path."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise WallpaperError(f"only https:// wallpaper URLs are allowed, got '{url}'")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_name = filename or Path(urllib.parse.unquote(parsed.path)).name or "wallpaper.png"
    safe_name = SAFE_FILE_RE.sub("_", Path(raw_name).name).strip("._") or "wallpaper.png"
    if Path(safe_name).suffix.lower() not in IMAGE_EXT:
        safe_name += ".png"

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            chunks, total = [], 0
            while True:
                buf = resp.read(65536)
                if not buf:
                    break
                total += len(buf)
                if total > MAX_IMAGE_BYTES:
                    raise WallpaperError(f"{safe_name} exceeds {MAX_IMAGE_BYTES // 1_000_000} MB limit")
                chunks.append(buf)
            data = b"".join(chunks)
    except urllib.error.HTTPError as e:
        raise WallpaperError(f"download failed (HTTP {e.code}) for {url}")
    except urllib.error.URLError as e:
        raise WallpaperError(f"download error for {url}: {e.reason}")

    return save_image(data, out_dir, safe_name, to_png)
