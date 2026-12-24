"""Publish a complete build without claiming unrelated or edited directories."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile


class BuildError(Exception):
    pass


MANIFEST = ".bootloom-output.json"


def _inventory(root):
    """Record directories too. Even an added empty folder belongs to the user."""
    files = {}

    def visit(directory):
        for path in directory.iterdir():
            name = path.relative_to(root).as_posix()
            st = path.lstat()
            if stat.S_ISDIR(st.st_mode) and not path.is_mount():
                files[name] = None
                visit(path)
            elif stat.S_ISREG(st.st_mode) and st.st_nlink == 1:
                if name == MANIFEST:
                    continue
                digest = hashlib.sha256()
                with path.open("rb") as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(block)
                files[name] = digest.hexdigest()
            else:
                raise BuildError(f"Refusing a link, mount or special file in build output: {path}")

    visit(root)
    return files


def inspect_output(out):
    try:
        st = out.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(st.st_mode) or out.is_mount():
        raise BuildError(f"Expected a dedicated output directory at {out}")
    identity = (st.st_dev, st.st_ino)
    if not any(out.iterdir()):
        return identity, None
    marker = out / MANIFEST
    if marker.is_file() and not marker.is_symlink() and marker.stat().st_size <= 4_000_000:
        try:
            record = json.loads(marker.read_bytes())
        except (ValueError, RecursionError):
            record = None
        if isinstance(record, dict) and record.get("version") == 1:
            files = _inventory(out)
            if "build.json" in files and files == record.get("files"):
                return identity, files
    raise BuildError(f"Unrecognized or modified output at {out}. Choose a new empty directory.")


def _replace(stage, out, before):
    if before != inspect_output(out):
        raise BuildError(f"Output changed while building: {out}")
    if before is None or before[1] is None:
        stage.rename(out)  # The OS refuses to replace a nonempty directory.
        return
    # Keep the previous tree out of automatic cleanup until publication succeeds.
    saved = Path(tempfile.mkdtemp(dir=out.parent, prefix=".bootloom-previous-")) / "theme"
    out.rename(saved)
    try:
        if before != inspect_output(saved):
            raise BuildError(f"Output changed during publication: {out}")
        stage.rename(out)
    except BaseException:
        if os.path.lexists(out):
            raise BuildError(f"Output occupied. Previous build preserved at {saved}")
        try:
            saved.rename(out)
        except OSError as exc:
            raise BuildError(f"Restore the previous build from {saved}") from exc
        saved.parent.rmdir()
        raise
    shutil.rmtree(saved.parent)


def publish(out, render):
    """Render beside the destination and serialize only the final publication."""
    out = Path(out)
    if ".." in out.parts or out.absolute() != out.resolve() or out.resolve() in (Path.cwd(), *Path.cwd().parents):
        raise BuildError(f"Refusing unsafe output path: {out}")
    before = inspect_output(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".bootloom-build-") as tmp:
        stage = Path(tmp) / "theme"
        stage.mkdir()
        result = render(stage)
        files = _inventory(stage)
        if "build.json" not in files:
            raise BuildError("Missing build metadata")
        with (stage / MANIFEST).open("x", encoding="utf-8") as stream:
            json.dump({"version": 1, "files": files}, stream, sort_keys=True)
        fd = os.open(out.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            _replace(stage, out, before)
        finally:
            os.close(fd)
    result.out = out
    for font in result.pf2.values():
        font.path = out / font.path.name
    return result
