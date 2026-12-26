#!/usr/bin/env python3
"""Download one Bootloom GRUB theme and its dependencies from public GitHub."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import errno
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

try:
    import ssl
except ImportError:
    sys.exit("Bootloom: Python HTTPS support is missing. Install Python 3 with SSL support and CA certificates.")

HOST = "raw.githubusercontent.com"
PREFIX = "/r4gnir/bootloom/main/"
GALLERY = "https://github.com/r4gnir/bootloom/tree/main/themes/"
GUIDE = "https://github.com/r4gnir/bootloom/blob/main/docs/BOOTLOADERS.md"
SLUG = r"[a-z0-9][a-z0-9-]{0,47}"
RUNTIME = (r"src/bootloom/(?:bootloaders/)?[a-z_][a-z0-9_]*\.py|helpers/bootloom-patch|"
           r"(?:artwork|fonts|iconpacks)/MANIFEST\.tsv|artwork/LICENSE|LICENSE|THIRD_PARTY\.md")
ICONS = r"iconpacks/[a-z0-9-]+/(?:[a-zA-Z0-9_+.-]+\.png|LICENSE|SOURCE\.txt)"
MIB = 1024 * 1024


class DownloadError(Exception):
    pass


def download(conn, path, limit):
    """Only accept complete files from the fixed HTTPS origin. Never follow redirects."""
    for attempt in range(3):
        try:
            conn.request("GET", PREFIX + path, headers={"User-Agent": "Bootloom-GRUB"})
            with conn.getresponse() as response:
                if response.status != 200:
                    conn.close()
                    if response.status in (500, 502, 503, 504) and attempt < 2:
                        time.sleep(attempt + 1)
                        continue
                    if response.status == 404 and path.startswith("installer/themes/"):
                        raise DownloadError(f"Unknown theme '{Path(path).stem}'. Check its name at {GALLERY}")
                    hint = ("GitHub is limiting requests. Wait a few minutes and retry."
                            if response.status in (403, 429) else
                            "Check access to raw.githubusercontent.com and retry in a few minutes.")
                    raise DownloadError(f"GitHub returned HTTP {response.status} for {path}. {hint}")
                data = response.read(limit + 1)
                if not data or len(data) > limit:
                    raise DownloadError(f"Empty or oversized download for {path}. Check your connection and retry.")
                return data
        except ssl.SSLCertVerificationError as exc:
            raise DownloadError(f"Cannot verify the certificate for {HOST}. Check the clock and CA certificates.") from exc
        except (OSError, http.client.HTTPException) as exc:
            conn.close()
            if attempt == 2:
                raise DownloadError(f"Cannot download {path} from {HOST}: {exc}. Check the network and DNS, then retry.") from exc
            time.sleep(attempt + 1)


def index(path):
    conn = http.client.HTTPSConnection(HOST, timeout=30)
    try:
        data = json.loads(download(conn, "installer/" + path + ".json", 128 * 1024))
        if not isinstance(data, dict) or not data:
            raise ValueError
        return data
    except ValueError as exc:
        raise DownloadError(f"Invalid GitHub file list for {path}. Retry with the latest gallery command.") from exc
    finally:
        conn.close()


def validate_files(files, pattern):
    if not isinstance(files, dict) or not 1 <= len(files) <= 400:
        raise DownloadError("Invalid file list. Retry with the latest gallery command.")
    for path, digest in files.items():
        if not re.fullmatch(pattern, path) or not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
            raise DownloadError(f"Invalid GitHub file or checksum: {path!r}. Check the latest gallery command.")


def theme_files(slug):
    selection = index("themes/" + slug)
    files = selection.get("files")
    validate_files(files, rf"themes/{slug}/(?:appearance\.conf|manifest\.json)|artwork/[a-z0-9-]+/{slug}\.png|"
                   r"fonts/[a-z0-9-]+/(?:LICENSE|SOURCE\.txt|(?:Regular|Bold)\.(?:ttf|otf))")
    if (not all(f"themes/{slug}/{name}" in files for name in ("manifest.json", "appearance.conf"))
            or sum(path.startswith("artwork/") for path in files) != 1):
        raise DownloadError(f"Incomplete theme file list for {slug}. Retry with the latest gallery command.")
    pack = selection.get("icons")
    if pack is not None:
        if not isinstance(pack, str) or not re.fullmatch(SLUG, pack):
            raise DownloadError("Invalid menu icon set. Check the latest gallery command.")
        icons = index("icons/" + pack)
        validate_files(icons, ICONS)
        files.update(icons)
    return files


def fetch(root, files):
    """Reuse a bounded number of HTTPS connections and stop on the first failure."""
    stopped = threading.Event()

    def worker(batch):
        conn = http.client.HTTPSConnection(HOST, timeout=30)
        try:
            for path in batch:
                if stopped.is_set():
                    return
                limit = 16 * MIB if path.startswith("artwork/") else 2 * MIB
                data = download(conn, path, limit)
                if hashlib.sha256(data).hexdigest() != files[path]:
                    raise DownloadError(f"Checksum mismatch for {path}. Download rejected. Retry in a few minutes.")
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        finally:
            conn.close()

    paths = list(files)
    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks = [pool.submit(worker, paths[i::6]) for i in range(min(6, len(paths)))]
        try:
            for task in as_completed(tasks):
                task.result()
        finally:
            stopped.set()


def check_tools(args, action, distro):
    if action == "doctor" or Path(args.root).resolve() != Path("/"):
        return
    if not args.dry_run and os.geteuid() != 0 and not shutil.which("sudo"):
        raise ValueError("sudo is missing. Ask your administrator to install and configure sudo, or use --dry-run.")
    family, _ = distro.detect(distro.read_os_release())
    if family and family.startswith("unsupported:"):
        raise ValueError(distro.UNSUPPORTED[family.split(":", 1)[1]])
    info = distro.FAMILIES[family or "generic"]
    required = [info["mkconfig"]]
    if not args.no_regen:
        required.append(("grub-script-check", "grub2-script-check"))
    for names in required:
        if not distro.find_command(names):
            raise ValueError(f"Missing {' or '.join(names)}. Install your GRUB tools: {info['hint']}")


def main(argv):
    if sys.version_info < (3, 9):
        raise ValueError("Python 3.9 or newer is required. Upgrade python3 and check python3 --version.")
    install = argv[:2] == ["theme", "install"]
    if install:
        argv = argv[2:]
    if not argv or argv[0] in ("-h", "--help"):
        print("Usage: get.py NAME_OR_GITHUB_URL [--resolution 4k] [--dry-run] [--yes]\n"
              "       get.py doctor | uninstall [--dry-run]")
        return 0 if argv else 2
    action, *options = argv
    maintenance = not install and action in ("doctor", "uninstall")
    slug = "" if maintenance else action.removeprefix(GALLERY).removesuffix("/")
    if not maintenance and not re.fullmatch(SLUG, slug):
        raise ValueError(f"Expected a theme name or official URL from {GALLERY}")
    if not maintenance and not (shutil.which("grub-mkfont") or shutil.which("grub2-mkfont")):
        raise ValueError("Missing grub-mkfont or grub2-mkfont. Install the GRUB font tools and retry.\n"
                         "Debian/Ubuntu: sudo apt install grub-common\nArch: sudo pacman -S grub freetype2\n"
                         "Fedora: sudo dnf install grub2-tools grub2-tools-extra")
    print(f"Fetching the Bootloom installer for {slug or action} from GitHub…", flush=True)
    with tempfile.TemporaryDirectory(prefix="bootloom-github-") as tmp:
        root = Path(tmp)
        runtime = index("runtime")
        validate_files(runtime, RUNTIME)
        fetch(root, runtime)
        sys.path.insert(0, str(root / "src"))
        from bootloom import artwork, cli, distro, github
        command = ([action, *options, "--bootloader", "grub"] if maintenance else
                   ["theme", "install", slug, "--conf", str(root / "theme.conf"), *options])
        args = cli.build_parser().parse_args(command)
        check_tools(args, action, distro)
        if sys.argv[0] == "-" and action != "doctor" and not (args.dry_run or args.yes):
            try:
                sys.stdin = open("/dev/tty", encoding="utf-8")
            except OSError as exc:
                raise ValueError("Confirmation needs a terminal. Run interactively or append --dry-run.") from exc
        if not maintenance:
            files = theme_files(slug)
            print(f"Downloading {slug} and its assets ({len(files)} files)…", flush=True)
            fetch(root, files)
            github.verify_wallpaper(slug, artwork.image(slug).read_bytes())
        return args.fn(args) or 0


def failure(exc):
    if isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, errno.EDQUOT):
        return f"{exc}. Check free space in your temporary directory and /boot before retrying."
    if isinstance(exc, PermissionError):
        return f"{exc}. Check directory permissions and whether your account can use sudo."
    if isinstance(exc, FileNotFoundError) and exc.filename and "/" not in exc.filename:
        return f"Missing command '{exc.filename}'. Install it with your package manager and check PATH."
    if isinstance(exc, OSError) and exc.errno == errno.EROFS:
        return f"{exc}. Check the affected mount and filesystem health before retrying."
    if isinstance(exc, subprocess.CalledProcessError) and exc.cmd[:2] == ["sudo", "-v"]:
        return "sudo authentication failed. Check your account permissions with sudo -v and try again."
    if isinstance(exc, ImportError):
        return f"{exc}. Check your Python 3 installation and retry with the latest gallery command."
    if isinstance(exc, EOFError):
        return "Terminal input ended. Re-run the command interactively or append --dry-run."
    message = str(exc) or type(exc).__name__
    if isinstance(exc, (DownloadError, ValueError)):
        return message
    return f"{message}\nCheck your GRUB installation and recovery steps before rebooting: {GUIDE}"


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        sys.exit(f"Bootloom: {failure(exc)}")
