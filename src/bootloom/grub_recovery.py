"""One offline recovery point for the last local GRUB theme installation.

The archive contains only the files Bootloom can replace. Recovery never
executes an archived script, follows a stored destination or runs mkconfig.
"""
import hashlib
import json
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import zipfile

from . import distro, installer as inst, output

ARCHIVE = "/etc/bootloom/grub-previous.zip"
RECORD = "/etc/bootloom/grub-previous.json"
PREVIEW = "sudo ./bootloom recover --dry-run"
RESTORE = "sudo ./bootloom recover"
INVALID = "Invalid GRUB recovery point. Preserve both grub-previous files and check your independent backup."


def _files(priv, cfg):
    # Restore the menu last, after its matching assets are back in place.
    return (inst.DEFAULT_GRUB, inst.SCRIPT_MAIN, inst.SCRIPT_PASS, priv.patcher, *inst.HOOKS,
            f"{inst.STATE_DIR}/patch.json", inst.state_path("grub"), cfg)


def _digest(path):
    result = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def _protected(priv, name):
    path = priv._safe_path(name)
    if not priv.fake:
        try:
            parent_exists = path.parent.exists()
            if parent_exists:
                parent = path.parent.stat()
                if parent.st_uid != 0 or parent.st_mode & 0o022:
                    raise inst.InstallError(f"{inst.STATE_DIR} must be root-owned and writable only by root.")
        except PermissionError:
            if priv.dry:
                priv.unknown.add(name)
                priv.log(f"  unknown: permission denied inspecting {name}")
                return None
            raise inst.InstallError(f"Cannot inspect protected GRUB backup in {inst.STATE_DIR}. Run with sudo.")
    try:
        st = path.lstat()
    except FileNotFoundError:
        return path
    except PermissionError:
        if priv.dry:
            priv.unknown.add(name)
            priv.log(f"  unknown: permission denied inspecting {name}")
            return None
        raise inst.InstallError(f"Cannot inspect protected GRUB backup at {name}. Run with sudo.")
    if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_mode & 0o077
            or (not priv.fake and st.st_uid != 0)):
        raise inst.InstallError(f"Expected a private, root-owned backup at {name}. Preserve it for inspection.")
    return path


def _archive_digest(priv):
    archive = _protected(priv, ARCHIVE)
    if priv.sudo:
        result = priv._sudo(["sha256sum", "--", ARCHIVE], capture_output=True, check=True)
        return result.stdout.split()[0].decode()
    return _digest(archive)


def available(priv):
    archive = _protected(priv, ARCHIVE)
    record = _protected(priv, RECORD)
    if archive is None or record is None:
        return False
    if archive.exists() != record.exists():
        raise inst.InstallError(INVALID)
    return record.exists()


def _record(priv):
    if not available(priv):
        return None
    try:
        data = json.loads(priv.read(RECORD))
        if data["version"] != 1 or data["sha256"] != _archive_digest(priv):
            raise inst.InstallError(INVALID)
        return data
    except (KeyError, TypeError, ValueError) as exc:
        raise inst.InstallError(INVALID) from exc


def _regular(priv, name):
    path = priv._safe_path(name)
    try:
        st = path.lstat()
    except FileNotFoundError:
        return None
    except PermissionError:
        if priv.dry:
            priv.unknown.add(name)
            priv.log(f"  unknown: permission denied inspecting {name}")
            return None
        if priv.sudo:
            mode = priv.file_mode(name)
            if mode is not None:
                return priv.read(name)
        raise inst.InstallError(f"Cannot inspect protected file {name}. Run with sudo.")
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        raise inst.InstallError(f"Expected an independent regular file at {name}")
    return priv.read(name)


def _fingerprint(priv, cfg, theme):
    files = {}
    for name in _files(priv, cfg):
        data = _regular(priv, name)
        files[name] = None if data is None else [hashlib.sha256(data).hexdigest(), priv.file_mode(name)]
    folder = priv._safe_path(theme)
    try:
        info = output.inspect_output(folder)
    except output.BuildError as exc:
        raise inst.InstallError(f"The installed theme changed. Preserve your edits before recovery. {exc}") from exc
    if not info or not info[1]:
        raise inst.InstallError("Cannot verify the installed Bootloom theme. Check the boot partition.")
    files[theme] = _digest(folder / output.MANIFEST)
    return files


def _validate_menu(priv, path):
    if not priv.fake:
        checker = distro.find_command(["grub-script-check", "grub2-script-check"])
        if not checker:
            raise inst.InstallError("A GRUB script checker is required to verify the previous menu.")
        cmd = [checker, str(path)]
        result = subprocess.run(cmd).returncode if priv.dry else priv.run(cmd, check=False)
        if result:
            raise inst.InstallError("The previous GRUB menu failed validation. Stop and inspect it before continuing.")


def save(priv, cfg, theme):
    """Called under the transaction lock, before any live GRUB file changes."""
    if available(priv):
        priv.log("  This install replaces the previous GRUB recovery point on success.")
    priv.log(f"  Back up the current menu, defaults and managed files to {ARCHIVE} before installation.")
    priv.log(f"  To inspect the previous setup after installation, run {PREVIEW}")
    if priv.dry:
        return None
    previous = _record(priv)
    if previous and (previous.get("cfg"), previous.get("theme")) != (cfg, theme):
        raise inst.InstallError("The existing GRUB backup belongs to another target. Preserve it before switching.")
    _validate_menu(priv, priv._safe_path(cfg))
    with tempfile.TemporaryDirectory(prefix="bootloom-save-") as tmp:
        archive = Path(tmp) / "previous.zip"
        with zipfile.ZipFile(archive, "x") as z:
            modes = {}
            for name in _files(priv, cfg):
                data = _regular(priv, name)
                if data is None:
                    if name == cfg or (name == inst.DEFAULT_GRUB and not priv.fake):
                        raise inst.InstallError(f"Cannot back up {name}. Installation stopped.")
                    modes[name] = None
                else:
                    modes[name] = priv.file_mode(name)
                    z.writestr(name[1:], data)
            folder = priv._safe_path(theme)
            info = output.inspect_output(folder)
            if info is not None and info[1] is not None:
                for rel in [output.MANIFEST, *sorted(info[1])]:
                    z.write(folder / rel, "theme/" + rel)
            z.writestr("settings.json", json.dumps(dict(modes=modes, theme_present=info is not None)))
        digest = _digest(archive)
        priv.write(ARCHIVE, archive, 0o600)
        if _archive_digest(priv) != digest:
            raise inst.InstallError(INVALID)
        return digest


def seal(priv, cfg, theme, digest):
    if priv.dry:
        return
    record = dict(version=1, cfg=cfg, theme=theme, sha256=digest, installed=_fingerprint(priv, cfg, theme))
    priv.write(RECORD, json.dumps(record, sort_keys=True), 0o600)
    if _record(priv) != record:
        raise inst.InstallError(INVALID)


def retire(priv):
    if not available(priv):
        return
    priv.log("  Removing Bootloom also removes the previous GRUB recovery point.")
    if priv.dry:
        return
    _record(priv)
    priv.remove(RECORD)
    priv.remove(ARCHIVE)


def _unpack(priv, cfg, directory):
    """Only read fixed file names and validated relative theme members."""
    with zipfile.ZipFile(priv.path(ARCHIVE)) as z:
        settings = json.loads(z.read("settings.json"))
        modes = settings["modes"]
        if (set(modes) != set(_files(priv, cfg)) or modes[cfg] is None
                or not isinstance(settings["theme_present"], bool)):
            raise inst.InstallError(INVALID)
        files = {}
        for name in _files(priv, cfg):
            mode = modes[name]
            if mode is not None:
                if type(mode) is not int or not 0 <= mode <= 0o777:
                    raise inst.InstallError(INVALID)
                files[name] = (z.read(name[1:]), mode)
        source = directory / "theme"
        if settings["theme_present"]:
            source.mkdir()
            for entry in z.infolist():
                if not entry.filename.startswith("theme/"):
                    continue
                rel = Path(entry.filename[6:])
                if rel.is_absolute() or ".." in rel.parts or not rel.parts:
                    raise inst.InstallError(INVALID)
                dst = source / rel
                if entry.is_dir():
                    dst.mkdir(parents=True, exist_ok=True)
                else:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(entry) as src, dst.open("xb") as out:
                        shutil.copyfileobj(src, out)
            output.inspect_output(source)
        menu = directory / "grub.cfg"
        menu.write_bytes(files[cfg][0])
        _validate_menu(priv, menu)
        return files, source if settings["theme_present"] else None


def recover(opts, log=print, ask=True):
    priv = inst.Priv(opts.get("root", "/"), opts.get("dry_run", False), log)
    if priv.sudo:
        raise inst.InstallError(f"Recovery needs the protected GRUB backup. Start with {PREVIEW}")
    _, report = inst._resolve(opts=dict(opts, bootloader="grub"))
    from .bootloaders import checked_config
    cfg = checked_config(report, priv.root)
    record = _record(priv)
    if not record:
        raise inst.InstallError("No retained local GRUB recovery point. Older installs only saved "
                                "/etc/default/grub.bak-bootloom. Check ./bootloom uninstall --dry-run.")
    state = inst.read_state(priv)
    if not state or state.get("cfg") != cfg or record.get("cfg") != cfg:
        raise inst.InstallError("The backup does not match the active GRUB installation.")
    theme = inst.grub_theme_dir(state.get("family"), cfg)
    if record.get("theme") != theme or state.get("theme_dir") != theme:
        raise inst.InstallError("The backup does not match the active GRUB theme directory.")
    log(f"Previous GRUB setup saved in {ARCHIVE}. A confirmed restore consumes this recovery point.")
    log("Your saved Studio design stays in place.")
    with tempfile.TemporaryDirectory(prefix="bootloom-restore-") as tmp:
        try:
            files, source = _unpack(priv, cfg, Path(tmp))
        except (KeyError, TypeError, ValueError, zipfile.BadZipFile) as exc:
            raise inst.InstallError(INVALID) from exc
        names = _files(priv, cfg)
        targets = [theme, *names, RECORD, ARCHIVE]
        log(f"  {'restore' if source is not None else 'remove'} {theme}")
        for name in names:
            if name in files:
                log(f"  restore {name}")
            elif priv.exists(name):
                log(f"  remove {name}")
        if _fingerprint(priv, cfg, theme) != record.get("installed"):
            raise inst.InstallError("GRUB files changed since installation. Preserve newer edits and kernel "
                                    "updates. Recovery stopped without overwriting them.")
        if not priv.dry and not opts.get("yes"):
            try:
                confirmed = ask and input("Restore the previous GRUB setup? [y/N] ").strip().lower() in ("y", "yes")
            except EOFError:
                confirmed = False
            if not confirmed:
                raise inst.InstallError("Recovery cancelled. No changes made.")
        with priv.transaction("grub", targets):
            if priv.dry:
                log(f"Backup verified. No changes made. To restore, run {RESTORE}")
                return
            if _record(priv) != record or _fingerprint(priv, cfg, theme) != record.get("installed"):
                raise inst.InstallError("GRUB changed during recovery preparation. Check the plan again.")
            if source is None or not any(source.iterdir()):
                priv.remove(theme, tree=True)
                if source is not None:
                    priv._mkdir(theme)
            else:
                priv.copytree(source, theme)
                output.inspect_output(priv._safe_path(theme))
            for name in names:
                if name in files:
                    priv.write(name, *files[name])
                else:
                    priv.remove(name)
                if _regular(priv, name) != (files[name][0] if name in files else None):
                    raise inst.InstallError(f"Could not verify restored file {name}.")
            _validate_menu(priv, priv._safe_path(cfg))
            priv.remove(RECORD)
            priv.remove(ARCHIVE)
    log("Previous GRUB configuration restored and syntax checked. Verify your boot entries before rebooting.")
