"""Offline wallpaper catalog. Resolve only manifest keys, never user paths."""
import csv
from functools import lru_cache
import hashlib
from pathlib import Path
import re

from .output import BuildError

ROOT = Path(__file__).resolve().parents[2] / "artwork"


@lru_cache(maxsize=1)
def catalog():
    """Keep the neutral canvas and local files usable in an artwork-free checkout."""
    manifest = ROOT / "MANIFEST.tsv"
    if ROOT.is_symlink() or manifest.is_symlink() or not manifest.is_file():
        return {}
    items = {}
    with manifest.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            key = row["key"]
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key) or key in items:
                raise BuildError("Invalid wallpaper catalog key")
            items[key] = row
    return items


def image(key, *, thumbnail=False):
    if key not in catalog():
        raise BuildError(f"unknown built-in wallpaper: {key}")
    folder = ROOT / "thumbs" if thumbnail else ROOT
    path = folder / (key + ".png")
    if ROOT.is_symlink() or folder.is_symlink() or path.is_symlink() or not path.is_file():
        raise BuildError(f"missing built-in wallpaper: {key}")
    return path


def thumbnail_bytes(key):
    with image(key, thumbnail=True).open("rb") as stream:
        data = stream.read(256 * 1024)
    if hashlib.sha256(data).hexdigest() != catalog()[key]["thumbnail_sha256"]:
        raise BuildError("Invalid wallpaper thumbnail")
    return data


def credits(paths):
    """Recognize the same PNG after theme import, where it has a new filename."""
    by_digest = {item["png_sha256"]: item["title"] for item in catalog().values()}
    matches = set()
    for path in paths:
        if path.suffix.lower() != ".png" or not by_digest or path.stat().st_size > 8 * 1024 * 1024:
            continue
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(131072), b""):
                digest.update(block)
        if digest.hexdigest() in by_digest:
            matches.add(by_digest[digest.hexdigest()])
    if not matches:
        return ""
    notice = ROOT / "LICENSE"
    if ROOT.is_symlink() or notice.is_symlink() or not notice.is_file() or notice.stat().st_size > 16384:
        raise BuildError("Missing wallpaper license")
    terms = notice.read_text(encoding="utf-8")
    return "\nBootloom artwork — " + ", ".join(sorted(matches)) + "\n" + terms
