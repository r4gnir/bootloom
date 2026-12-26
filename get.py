#!/usr/bin/env python3
"""Standalone Bootloom GRUB installer. Run from a file or pipe to python3 -I - NAME."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

REPOSITORY = "https://github.com/r4gnir/bootloom.git"
GALLERY = "https://github.com/r4gnir/bootloom/tree/main/themes/"


def git(directory, *args):
    # Ignore any enclosing repository and local hooks, URL rewrites and filters.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    cmd = ["git", "-c", "core.hooksPath=/dev/null", "-c", "http.followRedirects=false"]
    if shutil.which("gh"):
        cmd += ["-c", "credential.https://github.com.helper=!gh auth git-credential"]
    return subprocess.check_output([*cmd, *args], cwd=directory, env=env, timeout=180)


def fetch_runtime(directory, slug):
    # Fetch only the latest tree, then batch downloads with sparse checkout.
    git(directory, "clone", "-q", "--no-checkout", "--filter=blob:none", "--depth=1",
        "--single-branch", "--no-tags", "--branch=main", REPOSITORY, ".")
    paths = ["src/bootloom", "helpers/bootloom-patch", "LICENSE", "THIRD_PARTY.md"]
    if slug:
        paths.extend(["artwork/MANIFEST.tsv", "artwork/LICENSE", "fonts/MANIFEST.tsv",
                      "iconpacks/MANIFEST.tsv", f"themes/{slug}/manifest.json", f"themes/{slug}/appearance.conf"])
    git(directory, "sparse-checkout", "set", "--no-cone", *("/" + p for p in paths))
    git(directory, "checkout", "-q")
    if not all((directory / path).exists() for path in paths):
        raise ValueError("Bootloom files or theme missing on GitHub. Check the selected name.")


def fetch_assets(directory, paths):
    git(directory, "sparse-checkout", "add", *("/" + p for p in paths))
    if not all((directory / path).exists() for path in paths):
        raise ValueError("Missing theme assets on GitHub")


def main(argv):
    if sys.version_info < (3, 9):
        raise ValueError("Bootloom requires Python 3.9 or newer")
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
    if not maintenance and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", slug):
        raise ValueError("Expected a Bootloom theme name or official GitHub theme URL")
    if not shutil.which("git"):
        raise ValueError("Install Git to download Bootloom")
    if not maintenance and not (shutil.which("grub-mkfont") or shutil.which("grub2-mkfont")):
        raise ValueError("Install the GRUB font tools (grub-mkfont or grub2-mkfont)")

    print(f"Fetching {slug or action} from r4gnir/bootloom on GitHub…", flush=True)
    with tempfile.TemporaryDirectory(prefix="bootloom-github-") as tmp:
        root = Path(tmp)
        fetch_runtime(root, slug)
        sys.path.insert(0, str(root / "src"))
        from bootloom import artwork, build, bundles, cli, config, github
        if maintenance:
            command = [action, *options, "--bootloader", "grub"]
        else:
            try:
                names = git(root, "ls-tree", "-r", "--name-only", "HEAD", "--", "iconpacks")
                paths = github.asset_paths(slug, names.decode().splitlines())
                fetch_assets(root, paths)
                github.verify_wallpaper(slug, artwork.image(slug).read_bytes())
            except (bundles.BundleError, config.ConfigError, build.BuildError) as exc:
                raise ValueError(str(exc)) from exc
            # Never infer boot preferences from an unrelated working directory.
            command = ["theme", "install", slug, "--conf", str(root / "theme.conf"), *options]
        # In a pipeline stdin held the Python program. Prompt on the controlling terminal.
        if sys.argv[0] == "-" and command[0] != "doctor" and not {"--dry-run", "--yes", "-y"}.intersection(options):
            try:
                sys.stdin = open("/dev/tty", encoding="utf-8")
            except OSError as exc:
                raise ValueError("Confirmation requires a terminal. Use --dry-run to inspect changes.") from exc
        return cli.main(command)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, EOFError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"Bootloom: {exc}")
    except KeyboardInterrupt:
        sys.exit(130)
