"""Fetch one official GRUB appearance as data, using the installed Bootloom code."""
from contextlib import contextmanager
from dataclasses import replace
import hashlib
import http.client
from pathlib import Path
import tempfile
import urllib.request

from . import __version__, artwork, bundles

GRUB_RELEASE = "https://github.com/r4gnir/bootloom/releases/download/grub-v2"
LAUNCHER_SHA256 = "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b"
# Keep setup addressable before merge and stable if the default branch changes.
SETUP_COMMIT = "faec321cc4469d3b842a5f3c69245179762c14f4"
SETUP_SHA256 = "493274aa1275c95bdf1bf7b989461b3797c99af8c29adbd3a9e889d194eb29c8"
GALLERY = "https://github.com/r4gnir/bootloom/tree/main/themes/"
RAW = "https://raw.githubusercontent.com/r4gnir/bootloom/main/"


def shortcut(slug):
    if not bundles.SAFE_SLUG_RE.fullmatch(slug):
        raise ValueError("Invalid theme name")
    return f"bootloom-grub {slug}"


def install_command(slug):
    if not bundles.SAFE_SLUG_RE.fullmatch(slug):
        raise ValueError("Invalid theme name")
    return _verified_download(GRUB_RELEASE + "/get.sh", LAUNCHER_SHA256) + f" bootloom {slug}"


def setup_command():
    url = f"https://raw.githubusercontent.com/r4gnir/bootloom/{SETUP_COMMIT}/packaging/setup-grub.sh"
    return _verified_download(url, SETUP_SHA256) + " bootloom-setup"


def _verified_download(url, digest):
    # Verify the complete script before execution, even on first use.
    command = (
        'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || '
        '{ echo "Install $t and retry" >&2; exit 1; }; done; '
        'f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; '
        f'curl -qfsSL --proto =https --retry 2 --max-time 90 {url} -o "$f"; '
        f'echo "{digest}  $f" | sha256sum -c -; sh "$f" "$@"'
    )
    return f"sh -c '{command}'"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise bundles.BundleError("Unexpected redirect while downloading a Bootloom theme")


def _download(path, limit):
    req = urllib.request.Request(RAW + path, headers={"User-Agent": f"bootloom/{__version__}"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=30) as response:
            data = response.read(limit + 1)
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
