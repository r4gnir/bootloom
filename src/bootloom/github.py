"""Fetch one official GRUB appearance as data, using the installed Bootloom code."""
from contextlib import contextmanager
from dataclasses import replace
import hashlib
import http.client
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request

from . import __version__, artwork, bundles, config, iconpacks

GALLERY = "https://github.com/r4gnir/bootloom/tree/main/themes/"
RAW = "https://raw.githubusercontent.com/r4gnir/bootloom/main/"
CONTENTS = "repos/r4gnir/bootloom/contents/"
ACCEPT = "Accept:application/vnd.github.raw+json"


def install_command(slug):
    if not bundles.SAFE_SLUG_RE.fullmatch(slug):
        raise ValueError("Invalid theme name")
    return f"gh api {CONTENTS}get.py -H {ACCEPT} | python3 -I - {slug}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise bundles.BundleError("Unexpected redirect while downloading a Bootloom theme")


def _download(path, limit):
    req = urllib.request.Request(RAW + path, headers={"User-Agent": f"bootloom/{__version__}"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=30) as response:
            data = response.read(limit + 1)
    except urllib.error.HTTPError as exc:
        # GitHub returns 404 for private content. Let gh handle authentication
        # without reading a token into Bootloom or putting one in command lines.
        if exc.code != 404 or not shutil.which("gh"):
            raise bundles.BundleError(f"Cannot download {path} from GitHub: {exc}. Check repository access.") from exc
        with tempfile.TemporaryFile() as out:
            # gh can apply a text transform to raw+json and reject binary PNGs.
            # Request a byte stream so the wallpaper retains its exact checksum.
            res = subprocess.run(["gh", "api", "--hostname", "github.com", CONTENTS + path + "?ref=main",
                                  "-H", "Accept:application/vnd.github.raw"], stdout=out, timeout=60)
            if res.returncode:
                raise bundles.BundleError(f"Cannot download {path}. Check gh auth status and repository access.")
            out.seek(0)
            data = out.read(limit + 1)
    except (OSError, http.client.HTTPException) as exc:
        raise bundles.BundleError(f"Cannot download {path} from GitHub: {exc}") from exc
    if not data or len(data) > limit:
        raise bundles.BundleError(f"Invalid download size for {path}")
    return data


def verify_wallpaper(slug, data):
    if hashlib.sha256(data).hexdigest() != artwork.catalog()[slug]["png_sha256"]:
        raise bundles.BundleError(f"Wallpaper checksum mismatch for {slug}. Check your Bootloom version.")


@contextmanager
def theme_source(target):
    """Keep downloads private and alive only until the installer has finished."""
    if not target.startswith(GALLERY):
        slug = target.removesuffix("/")
        yield slug, bundles.grub_theme(slug)
        return

    slug = target[len(GALLERY):].removesuffix("/")
    if not bundles.SAFE_SLUG_RE.fullmatch(slug) or not artwork.catalog().get(slug, {}).get("folder"):
        raise bundles.BundleError("Unknown Bootloom GRUB theme URL")
    print(f"Downloading {slug} from GitHub (r4gnir/bootloom)")
    with tempfile.TemporaryDirectory(prefix="bootloom-theme-") as tmp:
        folder = Path(tmp) / slug
        folder.mkdir()
        for name in ("manifest.json", "appearance.conf"):
            (folder / name).write_bytes(_download(f"themes/{slug}/{name}", 65536))
        cfg = bundles.read_grub_appearance(folder)
        # The installed catalog supplies both the allowed path and expected digest.
        path = f"artwork/{artwork.catalog()[slug]['folder']}/{slug}.png"
        data = _download(path, artwork.MAX_ARTWORK_BYTES)
        verify_wallpaper(slug, data)
        wallpaper = folder / f"{slug}.png"
        wallpaper.write_bytes(data)
        yield slug, replace(cfg, wallpaper=str(wallpaper))


def _fallback_paths(pack, filenames):
    """Mirror the renderer's first match in catalog order using Git tree names only."""
    packs = {name: {} for name in iconpacks.bundled_manifest()}
    for filename in filenames:
        parts = filename.split("/")
        if len(parts) == 3 and parts[0] == "iconpacks" and parts[1] in packs and filename.endswith(".png"):
            packs[parts[1]][Path(filename).stem.lower()] = filename
    seen = set(packs[pack])
    extra = set()
    for name, icons in packs.items():
        for stem, filename in icons.items():
            if stem not in seen or (pack == "cyberpunk" and name == "minimal-white" and stem == "macosx"):
                seen.add(stem)
                extra.add(filename)
                extra.update(f"iconpacks/{name}/{notice}" for notice in ("LICENSE", "SOURCE.txt"))
    return sorted(extra)


def asset_paths(slug, filenames=()):
    """The standalone installer has fetched the appearance and catalogs, but no media."""
    item = artwork.catalog().get(slug)
    if not item or not item["folder"]:
        raise bundles.BundleError("Unknown 4K wallpaper")
    cfg = config.load(bundles.repo_themes_dir() / slug / "appearance.conf")
    if cfg.wallpaper != "builtin:" + slug or cfg.icon_pack != "builtin" or cfg.icon_map:
        raise bundles.BundleError("Invalid catalog design")
    paths = [f"artwork/{item['folder']}/{slug}.png"]
    for key in sorted({cfg.font, cfg.title_font} - {""}):
        if not bundles.SAFE_SLUG_RE.fullmatch(key):
            raise bundles.BundleError("Invalid catalog font")
        paths.append("fonts/" + key)
    if cfg.icon_style != "none" or cfg.layout == "split":
        pack = iconpacks.style_pack(cfg.icon_pack, cfg.icon_style)
        paths.append("iconpacks/" + pack)
        paths.extend(_fallback_paths(pack, filenames))
    return paths
