"""Install / apply / uninstall / doctor. Every privileged action goes through
Priv so --dry-run can print it and tests can run against a fake root."""
from contextlib import contextmanager
import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from . import __version__, build, distro, fonts, grub_guard, output, password

NAME = "bootloom"
BEGIN = "# >>> bootloom >>> (managed block; `bootloom uninstall` removes it)"
END = "# <<< bootloom <<<"
PATCHER = "/usr/local/sbin/bootloom-patch"
STATE_DIR = "/etc/bootloom"
JOURNAL = f"{STATE_DIR}/recovery.json"
PENDING = f"Pending Bootloom transaction at {JOURNAL}. Stop before rebooting and run bootloom doctor."
GRUB_D = "/etc/grub.d"
SCRIPT_MAIN = f"{GRUB_D}/41_bootloom"
SCRIPT_PASS = f"{GRUB_D}/01_bootloom_password"
DEFAULT_GRUB = "/etc/default/grub"
HOOKS = ("/etc/kernel/postinst.d/zzz-bootloom-patch", "/etc/kernel/postrm.d/zzz-bootloom-patch")
HELPERS = Path(__file__).resolve().parent.parent.parent / "helpers"


class InstallError(Exception):
    pass


class GrubConflict(InstallError):
    """An incompatible integration was found before changing GRUB."""


def _decode_utf8(raw, path):
    if not raw:
        return ""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InstallError(
            f"Could not read {path} as UTF-8 text: {exc}. Save or convert the file to UTF-8 and retry."
        ) from exc


def check_grub_conflicts(priv):
    problems = grub_guard.conflicts(priv)
    if problems:
        raise GrubConflict("GRUB installation blocked. " + " ".join(problems))


# ----------------------------------------------------------------- privileged ops
class Priv:
    def __init__(self, root="/", dry=False, log=print):
        if not os.fspath(root) or (os.path.abspath(root) == "/" and os.fspath(root) != "/"):
            raise InstallError("invalid installation root")
        self.root, self.dry, self.log = root, dry, log
        self.fake = os.path.abspath(root) != "/"
        self.sudo = (not self.fake) and os.geteuid() != 0
        self._warmed = False
        self._undo = None
        self._observed = {}
        self.unknown = set()

    def path(self, p):
        return os.path.join(self.root, p.lstrip("/")) if self.fake else p

    @property
    def patcher(self):
        # Fedora's merged layout ships /usr/local/sbin -> bin. Choose the
        # fixed canonical destination explicitly, never follow an arbitrary link.
        parent = Path(self.path(PATCHER)).parent
        if parent.is_symlink() and os.readlink(parent) == "bin":
            return "/usr/local/bin/bootloom-patch"
        return PATCHER

    def _is_vfat(self, p):
        if self.fake:
            return False
        fs, _, _ = distro.boot_filesystem(os.path.dirname(os.path.abspath(p)), mounts_file="/proc/mounts")
        return (fs or "").lower() in ("vfat", "msdos", "fat32", "fat")

    def _sudo(self, cmd, **kw):
        if self.dry or self.fake:
            raise InstallError("privileged operations are unavailable during inspection or fixture runs")
        if self.sudo:
            if not self._warmed:
                self.log("  (administrator rights are needed; sudo may ask for your password)")
                subprocess.run(["sudo", "-v"], check=True)
                self._warmed = True
            cmd = ["sudo", "--"] + cmd
        return subprocess.run(cmd, **kw)

    def read(self, p):
        data = self._read(p)
        if self._undo is None and not self.dry:
            self._observed.setdefault(p, data)
        return data

    def _read(self, p):
        try:
            return Path(self.path(p)).read_bytes()
        except FileNotFoundError:
            return None
        except PermissionError:
            if self.dry:
                self.unknown.add(p)
                self.log(f"  unknown: permission denied reading {p}")
                return None
            if self.fake:
                raise
            return self._sudo(["cat", p], capture_output=True, check=True).stdout

    def stat_kind(self, p):
        """Return 'missing', 'unknown', 'file', 'dir', 'link', or 'other'."""
        import stat as stat_mod
        target = self.path(p)
        try:
            mode = os.lstat(target).st_mode
        except FileNotFoundError:
            return "missing"
        except PermissionError:
            if self.dry:
                self.unknown.add(p)
                self.log(f"  unknown: permission denied inspecting {p}")
                return "unknown"
            if self.fake:
                raise
            res = self._sudo(["stat", "-c", "%F", "--", p], capture_output=True, text=True)
            if res.returncode != 0:
                return "missing"
            kind = res.stdout.strip().lower()
            if "regular" in kind:
                return "file"
            if "directory" in kind:
                return "dir"
            if "symbolic link" in kind:
                return "link"
            return "other"
        if stat_mod.S_ISREG(mode):
            return "file"
        if stat_mod.S_ISDIR(mode):
            return "dir"
        if stat_mod.S_ISLNK(mode):
            return "link"
        return "other"

    def exists(self, p):
        return self.stat_kind(p) not in ("missing", "unknown")

    def file_mode(self, p):
        """Keep existing access bits when updating a distribution-owned file."""
        try:
            return os.stat(self.path(p)).st_mode & 0o777
        except FileNotFoundError:
            return 0o644
        except PermissionError:
            if self.dry:
                self.unknown.add(p)
                self.log(f"  unknown: permission denied checking mode of {p}")
                return 0o644
            if self.fake:
                raise
            res = self._sudo(["stat", "-c", "%a", "--", p], capture_output=True, text=True, check=True)
            try:
                return int(res.stdout.strip(), 8) & 0o777
            except ValueError:
                return 0o644

    def _safe_path(self, path):
        """Only operate on absolute, canonical paths below the selected root."""
        if not path.startswith("/") or path.startswith("//") or ".." in Path(path).parts:
            raise InstallError(f"invalid destination {path}")
        real = Path(self.path(path)).absolute()
        if real == Path(self.root).absolute() or real.resolve() != real:
            raise InstallError(f"refusing to replace linked or unsafe path {path}")
        return real

    def _mkdir(self, path):
        # A top-level file has the existing installation root as its parent.
        # Never create or replace that root. The destination still goes through _safe_path.
        if path == "/" and self.fake:
            root = Path(self.root).absolute()
            if root.resolve() == root and root.is_dir():
                return
        real = self._safe_path(path)
        if self.fake:
            real.mkdir(parents=True, exist_ok=True)
        else:
            self._sudo(["mkdir", "-p", "--", path], check=True)

    def _sync(self, *paths):
        if self.fake:
            for path in paths:
                fd = os.open(self.path(path), os.O_RDONLY | os.O_NOFOLLOW)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
        else:
            self._sudo(["sync", "--", *paths], check=True)

    def _atomic_write(self, path, data, mode):
        """Stage the complete file on its own filesystem, including on a FAT ESP."""
        dest = self._safe_path(path)
        parent = os.path.dirname(path)
        self._mkdir(parent)
        stage = os.path.join(parent, ".bootloom-stage-" + uuid.uuid4().hex)
        try:
            if self.fake:
                with open(self.path(stage), "xb") as stream:
                    os.fchmod(stream.fileno(), mode)
                    if isinstance(data, Path):
                        with data.open("rb") as src:
                            shutil.copyfileobj(src, stream)
                    else:
                        stream.write(data)
            else:
                with tempfile.NamedTemporaryFile() as tmp:
                    source = tmp.name
                    if isinstance(data, Path):
                        source = str(data)
                    else:
                        tmp.write(data)
                        tmp.flush()
                    if self._is_vfat(path):
                        self._sudo(["cp", "--no-preserve=all", "--", source, stage], check=True)
                    else:
                        owner = dest.stat() if dest.exists() else None
                        self._sudo(["install", "-m", f"{mode:o}", "-o", str(owner.st_uid if owner else 0),
                                    "-g", str(owner.st_gid if owner else 0), "--", source, stage], check=True)
            self._sync(stage)
            self._move(stage, path)
            self._sync(parent)
        finally:
            if self.exists(stage):
                self._discard(stage)

    def _journal(self, status):
        # Metadata only. Never serialize configuration contents or password material.
        record = dict(version=1, bootloader=self._backend, status=status, changes=[
            dict(path=path, backup=backup) for path, backup in self._undo.items()
        ])
        self._atomic_write(JOURNAL, json.dumps(record, indent=2).encode(), 0o600)

    def _rollback(self):
        failures = []
        for dest, backup in reversed(list(self._undo.items())):
            try:
                if backup:
                    if not self.exists(backup):
                        raise InstallError(f"missing rollback copy for {dest}")
                    if dest.endswith("/grub.cfg"):
                        if self._read(dest) == self._read(backup):
                            self._discard(backup)
                            self._sync(os.path.dirname(dest))
                            continue
                        if not self.fake:
                            checker = distro.find_command(["grub-script-check", "grub2-script-check"])
                            if not checker:
                                raise InstallError("GRUB validator required to restore grub.cfg")
                            self.run([checker, backup])
                    if Path(self.path(backup)).is_dir() and self.exists(dest):
                        self._discard(dest)
                    self._move(backup, dest)
                elif self.exists(dest):
                    self._discard(dest)
                self._sync(os.path.dirname(dest))
            except (OSError, subprocess.SubprocessError, InstallError) as error:
                failures.append(f"{dest} (backup {backup}): {error}")
        if failures:
            raise InstallError(f"Rollback incomplete. Inspect {JOURNAL}: " + ", ".join(failures))

    @contextmanager
    def transaction(self, backend="theme", paths=()):
        """Serialize writers and persist the undo list before each destructive change."""
        if self._undo is not None:
            raise InstallError("nested installation transaction")
        self.log("  Planned destinations: " + ", ".join(dict.fromkeys(paths)))
        self.log(f"  If interrupted, stop before rebooting. Run bootloom doctor and inspect {JOURNAL}.")
        self._safe_path(JOURNAL)
        if self.exists(JOURNAL):
            raise InstallError(PENDING)
        if self.dry:
            yield
            return
        self._mkdir(STATE_DIR)
        try:
            fd = os.open(self.path(STATE_DIR), os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        except PermissionError as exc:
            raise InstallError(f"Permission denied accessing {STATE_DIR}. Run this command with sudo.") from exc
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise InstallError("Another Bootloom installation is in progress") from exc
            if self.exists(JOURNAL):
                raise InstallError(PENDING)
            for path, original in self._observed.items():
                if self._read(path) != original:
                    raise InstallError(f"{path} changed during preparation. Review the installation again.")
            self._backend = backend
            self._undo = {}
            self._journal("active")
            try:
                yield
                self._journal("committed")
            except BaseException:
                # A late sync error can arrive after the commit rename. In that
                # case leave both versions for inspection instead of undoing it.
                if json.loads(self._read(JOURNAL))["status"] == "committed":
                    raise InstallError(PENDING)
                self._rollback()
                self._discard(JOURNAL)
                self._sync(STATE_DIR)
                if backend == "grub" and self._undo:
                    self.log("Rolled back GRUB file changes. Run ./bootloom doctor --bootloader grub before rebooting.")
                raise
            # Only discard rollback copies after durable confirmation of success.
            for backup in self._undo.values():
                if backup:
                    self._discard(backup)
                    self._sync(os.path.dirname(backup))
            self._discard(JOURNAL)
            self._sync(STATE_DIR)
        finally:
            self._undo = None
            self._observed.clear()
            os.close(fd)

    def _move(self, src, dst):
        if self.fake:
            os.replace(self.path(src), self.path(dst))
        else:
            self._sudo(["mv", "-T", "--", src, dst], check=True)

    def _discard(self, path):
        if self.fake:
            item = Path(self.path(path))
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item)
            else:
                item.unlink()
        else:
            self._sudo(["rm", "-r", "--", path], check=True)

    def _snapshot(self, path, move=False):
        if self._undo is None or path in self._undo:
            return
        real = self._safe_path(path)
        parent = os.path.dirname(path)
        self._mkdir(parent)
        backup = None
        if self.exists(path):
            if not real.is_file() and not (move and real.is_dir() and path.endswith("/themes/bootloom")):
                raise InstallError(f"unexpected type for {path}")
            backup = os.path.join(parent, f".bootloom-backup-{uuid.uuid4().hex}")
            if not move:
                if self.fake:
                    shutil.copy2(self.path(path), self.path(backup))
                else:
                    self._sudo(["cp", "-a", "--", path, backup], check=True)
                self._sync(backup, parent)
        self._undo[path] = backup
        try:
            self._journal("active")
            if move and backup:
                self._move(path, backup)
        except BaseException:
            # A failed rename has not changed the original. A delivered signal
            # after a successful rename still leaves a backup to restore.
            if not (move and backup and self.exists(backup)):
                del self._undo[path]
                if backup and self.exists(backup):
                    self._discard(backup)
            raise
        if move and backup:
            self._sync(parent)

    def write(self, p, data, mode=0o644):
        if isinstance(data, str):
            data = data.encode("utf-8")
        size = data.stat().st_size if isinstance(data, Path) else len(data)
        self.log(f"  write   {p}  (mode {mode:o}, {size} bytes)")
        if self.dry:
            return
        self._snapshot(p)
        self._atomic_write(p, data, mode)

    def copytree(self, src, dst):
        if not dst.rstrip("/").endswith("/themes/" + NAME):
            raise InstallError(f"refusing to replace unexpected path {dst}")
        self._safe_path(dst)
        is_vfat = self._is_vfat(dst)
        self.log(f"  replace {dst}  (copy of the built theme{', vfat ESP' if is_vfat else ', root-owned'})")
        if self.dry:
            return
        if self._undo is None:
            with self.transaction(paths=[dst]):
                return self.copytree(src, dst)
        if not Path(src).is_dir() or not any(Path(src).iterdir()):
            raise InstallError("refusing an empty theme")
        if Path(src).is_symlink() or any(p.is_symlink() for p in Path(src).rglob("*")):
            raise InstallError("refusing a theme containing links")
        stage = dst + ".bootloom-stage-" + uuid.uuid4().hex
        try:
            if self.fake:
                shutil.copytree(src, self.path(stage))
            else:
                self._sudo(["mkdir", "-p", os.path.dirname(dst)], check=True)
                flags = ["--no-preserve=all"] if is_vfat else []
                self._sudo(["cp", "-r", *flags, str(src), stage], check=True)
                if not is_vfat:
                    self._sudo(["chown", "-R", "root:root", stage], check=True)
                    for kind, mode in (("d", "755"), ("f", "644")):
                        self._sudo(["find", stage, "-type", kind, "-exec", "chmod", mode, "{}", "+"], check=True)
            for source in Path(src).rglob("*"):
                if source.is_file():
                    copied = Path(self.path(stage)) / source.relative_to(src)
                    if copied.stat().st_size != source.stat().st_size:
                        raise InstallError("incomplete staged theme")
            if not self.fake:
                self._sudo(["sync", "-f", "--", stage], check=True)
            self._snapshot(dst, move=True)
            self._move(stage, dst)
            self._sync(os.path.dirname(dst))
        finally:
            if self.exists(stage):
                self._discard(stage)

    def remove(self, p, tree=False):
        self._safe_path(p)
        if tree and not p.endswith("/themes/" + NAME):
            raise InstallError(f"unexpected removal destination {p}")
        if not self.exists(p):
            return
        self.log(f"  remove  {p}")
        if self.dry:
            return
        if self._undo is not None and p not in self._undo:
            self._snapshot(p, move=True)
            return
        if self.fake:
            real = Path(self.path(p))
            shutil.rmtree(real) if tree else real.unlink()
        else:
            self._sudo(["rm", "-rf" if tree else "-f", "--", p], check=True)
        self._sync(os.path.dirname(p))

    def run(self, cmd, check=True):
        self.log("  run     " + " ".join(shlex.quote(c) for c in cmd))
        if self.dry:
            return 0
        if self.fake:
            self.log("          (skipped: test root)")
            return 0
        res = self._sudo(cmd)
        if check and res.returncode != 0:
            raise InstallError(f"command failed ({res.returncode}): {' '.join(cmd)}")
        return res.returncode


# ----------------------------------------------------------------- /etc/default/grub
def managed_block(theme_file, res, cfg):
    lines = [
        BEGIN,
        "unset GRUB_TERMINAL",
        f'GRUB_THEME="{theme_file}"',
        f'GRUB_GFXMODE="{res[0]}x{res[1]},auto"',
        "GRUB_GFXPAYLOAD_LINUX=keep",
        'GRUB_TERMINAL_OUTPUT="gfxterm"',
    ]
    if cfg.write_timeout:
        lines.extend(["GRUB_TIMEOUT_STYLE=menu", f"GRUB_TIMEOUT={cfg.timeout}"])
    if cfg.remember_last:
        lines.append("GRUB_DEFAULT=saved")
        lines.append("GRUB_SAVEDEFAULT=true")
    elif cfg.write_default:
        de = cfg.default_entry.strip()
        if de != "saved":
            lines.append("GRUB_SAVEDEFAULT=false")
        if de.isdigit() or de == "saved":
            lines.append(f"GRUB_DEFAULT={de}")
        else:
            lines.append("GRUB_DEFAULT=" + shlex.quote(de))
    if cfg.flatten_submenus:
        lines.append("GRUB_DISABLE_SUBMENU=y")
    if cfg.hide_recovery:
        lines.append("GRUB_DISABLE_RECOVERY=true")
    if cfg.enable_os_prober:
        lines.append("GRUB_DISABLE_OS_PROBER=false")
    lines.append(END)
    return "\n".join(lines) + "\n"


BLOCK_RE = re.compile(r"^" + re.escape(BEGIN) + r"\r?\n.*?^" + re.escape(END) + r"\r?$\n?", re.S | re.M)


def check_block(text):
    if BEGIN in text or END in text:
        if text.count(BEGIN) != 1 or text.count(END) != 1 or not BLOCK_RE.search(text):
            raise InstallError("Incomplete or duplicate Bootloom markers. Inspect the configuration before editing.")


def with_block(text, block):
    # Add exactly one separator, preserving the user's original line endings.
    return without_block(text) + "\n" + block


def without_block(text):
    check_block(text)
    match = BLOCK_RE.search(text)
    if not match:
        return text
    before, after = text[:match.start()], text[match.end():]
    # Keep a line break if the user added settings after a block that
    # originally followed an unterminated line.
    if before.endswith("\n") and (not after or before == "\n" or before.endswith("\n\n")):
        before = before[:-1]
    return before + after


# ----------------------------------------------------------------- generated scripts
GRUB_D_SCRIPT = r'''#!/bin/sh
# bootloom (generated, do not edit): theme helpers for grub.cfg.
#  - makes the "Loading Linux ..." console show your wallpaper instead of a black box
#  - picks one wallpaper variant at random when several were installed
set -e
. "$pkgdatadir/grub-mkconfig_lib"

case "${GRUB_THEME:-}" in
  */themes/bootloom/theme.txt) ;;
  *) exit 0 ;;
esac
THEME_DIR="$(dirname "$GRUB_THEME")"
PICK="$THEME_DIR"
count=1
list="$THEME_DIR"
for d in "$THEME_DIR"/variants/*/ ; do
  [ -f "${d}theme.txt" ] || continue
  list="$list
${d%/}"
  count=$((count + 1))
done
if [ "$count" -gt 1 ]; then
  r="$(od -An -N4 -tu4 /dev/urandom | tr -d ' \n')"
  n=$((r % count + 1))
  PICK="$(printf '%s\n' "$list" | sed -n "${n}p")"
  echo "bootloom: using wallpaper variant ${PICK##*/}" >&2
fi
BG=background.png
[ -f "$PICK/$BG" ] || BG=background.jpg
REL="$(make_system_path_relative_to_its_root "$PICK")"

cat << EOF
insmod png
insmod jpeg
EOF
for f in "$THEME_DIR"/*.pf2; do
  [ -f "$f" ] || continue
  cat << EOF
loadfont (\$root)$(make_system_path_relative_to_its_root "$f")
EOF
done
# Some distributions source console-only defaults after /etc/default/grub.
# Their header skips gfxterm and the theme even when GRUB_THEME is exported.
case " ${GRUB_TERMINAL_OUTPUT:-} " in
  *" gfxterm "*) ;;
  *)
    cat << 'EOF'
set gfxmode=@MODE@
insmod all_video
insmod gfxterm
EOF
    # Firmware text output and gfxterm share the framebuffer. Keep a
    # requested serial console but never paint both VGA terminals over it.
    case " ${GRUB_TERMINAL_OUTPUT:-} " in
      *" serial "*) echo 'terminal_output serial gfxterm' ;;
      *) echo 'terminal_output gfxterm' ;;
    esac
    ;;
esac
cat << EOF
set theme=(\$root)${REL}/theme.txt
export theme
EOF
@TIMEOUT@
CC="$(cat "$PICK/console" 2>/dev/null | tr -d ' \n')"
cat << EOF
${CC:+set color_normal=${CC}/black}
${CC:+set color_highlight=black/light-gray}
background_image -m stretch (\$root)${REL}/${BG}
@POWER_ENTRIES@EOF
'''


POWER_ENTRIES = r'''menuentry "Restart" --class restart --class tool {
    reboot
}
menuentry "Shutdown" --class shutdown --class tool {
    halt
}
'''


def grub_d_script(family=None, *, resolution=None, timeout=None, power_entries=True):
    mode = "%dx%d,auto" % resolution if resolution else "auto"
    # Only correct a disabled menu for an explicit positive timeout. Leave
    # failure recovery, one-shot boots and inherited boot policy alone.
    override = ""
    if timeout is not None and timeout > 0:
        override = r"""cat << 'EOF'
if [ "x${timeout}" = x0 -a "x${recordfail}" != x1 -a "x${boot_once}" != xtrue ]; then
  set timeout_style=menu
  set timeout=%d
fi
EOF""" % timeout
    return (GRUB_D_SCRIPT.replace("@MODE@", mode).replace("@TIMEOUT@", override)
            .replace("@POWER_ENTRIES@", POWER_ENTRIES if power_entries else ""))


def hook_script(patcher=PATCHER):
    return f"""#!/bin/sh
# bootloom: re-apply entry rules / password exemptions after a kernel change regenerates grub.cfg.
[ -x {patcher} ] && {patcher} --quiet || true
"""


def active_hide_list(cfg):
    return [k for k, v in (cfg.hide_entries or {}).items() if v]


def needs_patcher(cfg, lock, console=False):
    return bool(cfg.names) or bool(active_hide_list(cfg)) or lock or console


def patch_json(cfg, cfg_path, mkconfig, lock, console=False):
    return json.dumps(dict(
        names=cfg.names,
        hide=active_hide_list(cfg),
        default_entry="saved" if cfg.remember_last else cfg.default_entry.strip(),
        unrestricted=bool(lock),
        console=bool(console),
        cfg=cfg_path,
        mkconfig=mkconfig,
    ), indent=2) + "\n"


def _uses_saved_default(text):
    """Track the two independent saved-default settings without sourcing shell code."""
    saved = remember = False
    for line in text.splitlines():
        try:
            words = shlex.split(line, comments=True)
        except ValueError:
            # An unmatched quote can span lines. Keep reporting visible risks.
            words = line.partition("#")[0].split()
        if words[:1] == ["export"]:
            words = words[1:]
        for word in words:
            key, sep, value = word.rstrip(";").partition("=")
            if not sep:
                continue
            # A simple unconditional literal can override an earlier setting.
            # Never clear a detected risk on a conditional or dynamic expression.
            literal = len(words) == 1 and not any(c in value for c in "$`;&|")
            if key == "GRUB_SAVEDEFAULT":
                if value == "true":
                    remember = True
                elif literal and value == "false":
                    remember = False
            elif key == "GRUB_DEFAULT":
                if value == "saved":
                    saved = True
                elif literal and value:
                    saved = False
    return saved or remember


def _default_grub_dropins(priv):
    """Read /etc/default/grub.d/*.cfg safely for saved-default checks."""
    dropins = priv._safe_path("/etc/default/grub.d")
    try:
        files = sorted(dropins.glob("*.cfg")) if dropins.is_dir() else []
    except PermissionError:
        if priv.dry:
            priv.unknown.add("/etc/default/grub.d")
            priv.log("  unknown: permission denied inspecting /etc/default/grub.d")
            return ""
        raise InstallError("Cannot inspect /etc/default/grub.d. Run with sudo.")
    chunks = []
    for item in files:
        raw = priv.read("/etc/default/grub.d/" + item.name)
        if raw:
            chunks.append(raw.decode("utf-8", "replace"))
    return "\n".join(chunks)


def _check_inherited_default(priv, opts, cfg_path, defaults):
    """Check the proposed or installed file too, including distribution defaults."""
    if priv.fake and not opts.get("mounts_file"):
        return
    combined = defaults + "\n" + _default_grub_dropins(priv)
    if _uses_saved_default(combined):
        fs, dev, mp = distro.boot_filesystem(os.path.dirname(cfg_path), opts.get("mounts_file", "/proc/mounts"))
        if distro.is_unwritable_grubenv_fs(fs, dev or ""):
            raise InstallError(
                f"Unsafe saved GRUB default on {mp} ({fs}, {dev}). Choose a fixed entry in Boot settings. "
                "If the first entry is correct, use --set default_entry=0 for both the dry run and installation."
            )


def check_btrfs_savedefault(cfg, mounts_file="/proc/mounts", boot_path="/boot/grub"):
    """Raise InstallError if remember_last/saved is set on an unwritable /boot filesystem."""
    if not (cfg.remember_last or cfg.default_entry.strip().lower() == "saved"):
        return
    fs, dev, mp = distro.boot_filesystem(boot_path, mounts_file=mounts_file)
    if distro.is_unwritable_grubenv_fs(fs, dev or ""):
        raise InstallError(
            f"cannot enable remember_last / GRUB_DEFAULT=saved: {mp} uses {fs} ({dev}). "
            f"GRUB cannot write grubenv on {fs} during boot and would display 'sparse file not allowed'. "
            "Set remember_last = false and choose an explicit default_entry index or title instead."
        )


# ----------------------------------------------------------------- orchestration
def pick_family(opts, os_text, ask):
    if opts.get("distro"):
        if opts["distro"] not in distro.FAMILIES:
            raise InstallError(f"unknown --distro '{opts['distro']}'. Choose: {', '.join(distro.FAMILIES)}")
        return opts["distro"], "(from --distro)"
    fam, name = distro.detect(os_text)
    if fam and fam.startswith("unsupported:"):
        raise InstallError(distro.UNSUPPORTED[fam.split(":", 1)[1]])
    if fam:
        return fam, name
    keys = list(distro.FAMILIES)
    if not ask:
        raise InstallError(f"Could not recognise this distribution ({name}). Re-run with --distro one of: {', '.join(keys)}")
    print(f"Could not recognise this distribution ({name}). Which family is closest?")
    for i, k in enumerate(keys, 1):
        print(f"  {i}) {distro.FAMILIES[k]['label']}")
    pick = input("Number: ").strip()
    if not pick.isdigit() or not 1 <= int(pick) <= len(keys):
        raise InstallError("no valid choice")
    return keys[int(pick) - 1], name


def confirm_timeout(cfg, opts, ask, log):
    if cfg.timeout is None or cfg.timeout != 0:
        return
    log("  warning: timeout = 0 boots immediately without showing the boot menu.")
    if opts.get("dry_run") or opts.get("allow_zero_timeout"):
        return
    if ask and input("Enable immediate boot? [y/N] ").strip().lower() in ("y", "yes"):
        return
    raise InstallError("immediate boot requires explicit confirmation (--allow-zero-timeout)")


def check_target(priv, backend, cfg_file, opts):
    """Recheck the actual destination after building, even on direct backend calls."""
    from . import bootloaders

    if priv.dry:
        return
    _, report = _resolve(opts=dict(opts, bootloader=backend))
    target = bootloaders.checked_config(report, priv.root, opts.get("esp"))
    if not target or target != cfg_file:
        raise InstallError(f"Cannot confirm {cfg_file} as the active {backend} configuration "
                           f"(detected {target or 'none'}). Check ./bootloom detect.")


def check_theme(priv, dest, state):
    """Do not replace an unrelated or locally edited installed theme."""
    try:
        directory = priv._safe_path(dest)
        # Path.exists() swallows permission errors on newer Python releases.
        # A hidden directory must never be treated as an empty destination.
        directory.stat()
        occupied = not directory.is_dir() or any(directory.iterdir())
    except FileNotFoundError:
        return
    except PermissionError:
        if not priv.dry:
            raise InstallError(f"Cannot verify ownership of the protected theme directory {dest}")
        priv.unknown.add(dest)
        priv.log(f"  unknown: permission denied inspecting {dest}")
        return
    if occupied:
        if not state:
            raise InstallError(f"No Bootloom installation owns {dest}. Preserve it before installing.")
        try:
            output.inspect_output(directory)
        except build.BuildError as exc:
            raise InstallError(f"Preserve the existing theme before continuing: {exc}") from exc


def check_grub_files(priv, state):
    """Never adopt an existing script or remove a file outside the recorded install."""
    owned = set()
    patcher = priv.patcher
    if state:
        owned.add(SCRIPT_MAIN)
        if state.get("lock"):
            owned.add(SCRIPT_PASS)
        if state.get("patcher"):
            if state.get("patcher_path", PATCHER) != patcher:
                raise InstallError("GRUB helper location changed. Inspect the previous installation.")
            owned.update((patcher, f"{STATE_DIR}/patch.json"))
        if state.get("hooks"):
            owned.update(HOOKS)
    for path in (SCRIPT_MAIN, SCRIPT_PASS, patcher, f"{STATE_DIR}/patch.json", *HOOKS):
        priv._safe_path(path)
        if priv.exists(path) and path not in owned:
            raise InstallError(f"Untracked GRUB integration file {path}. Inspect it before continuing.")
    if state and state.get("lock") and not priv.exists(SCRIPT_PASS):
        raise InstallError("Recorded GRUB password script missing. Restore it before changing the theme.")


def grub_theme_dir(family, cfg_path):
    if cfg_path not in ("/boot/grub/grub.cfg", "/boot/grub2/grub.cfg"):
        raise InstallError("Unexpected GRUB configuration path. Check ./bootloom detect.")
    # Keep the fixed package location on Fedora and SUSE, including existing installs.
    if family in ("fedora", "suse"):
        return f"{distro.FAMILIES[family]['themes']}/{NAME}"
    return f"{os.path.dirname(cfg_path)}/themes/{NAME}"


def install_grub(cfg, opts, log=print, ask=True):
    from . import grub_recovery

    root = opts.get("root", "/")
    dry = opts.get("dry_run", False)
    priv = Priv(root, dry, log)
    check_grub_conflicts(priv)
    grub_recovery.available(priv)
    existing = read_state(priv) or {}
    check_grub_files(priv, existing)
    set_lock = bool(opts.get("lock"))
    lock = set_lock or existing.get("lock", False)
    os_text = distro.read_os_release(root if priv.fake else "/")
    fam, osname = pick_family(opts, os_text, ask)
    F = distro.FAMILIES[fam]
    log(f"Detected: {osname}  ->  {F['label']}")
    mkconfig = distro.find_command(F["mkconfig"]) or ("/usr/sbin/" + F["mkconfig"][0])
    if not priv.fake and not distro.find_command(F["mkconfig"]):
        raise InstallError(f"{F['mkconfig'][0]} not found. Install GRUB's tools: {F['hint']}")
    if not fonts.find_mkfont():
        raise InstallError(f"grub-mkfont not found. Install GRUB's tools: {F['hint']}")

    cfg_path = opts.get("grub_cfg") or distro.resolve_cfg(fam, root if priv.fake else "/")
    theme_dir = grub_theme_dir(fam, cfg_path)
    if (not priv.fake) or opts.get("mounts_file"):
        check_btrfs_savedefault(
            cfg,
            mounts_file=opts.get("mounts_file", "/proc/mounts"),
            boot_path=os.path.dirname(cfg_path),
        )

    auto = (None if priv.fake else distro.detect_resolution()) or (1920, 1080)
    confirm_timeout(cfg, opts, ask, log)
    if not priv.fake and not opts.get("no_regen") and not distro.find_command(["grub-script-check", "grub2-script-check"]):
        raise InstallError("grub-script-check or grub2-script-check is required for regeneration")

    with tempfile.TemporaryDirectory(prefix="bootloom-build-") as tmp:
        built = Path(tmp) / NAME
        res = build.build_grub(cfg, built, auto, log=log, root=root)
        for w in res.warnings:
            log(f"  note: {w}")
        theme_file = f"{theme_dir}/theme.txt"
        check_target(priv, "grub", cfg_path, opts)
        if existing and (existing.get("cfg") != cfg_path or existing.get("theme_dir") != theme_dir):
            raise InstallError("Recorded GRUB installation does not match the selected destination")

        log("\nPlan:")
        old = _decode_utf8(priv.read(DEFAULT_GRUB), DEFAULT_GRUB)
        if BEGIN in old and not existing:
            raise InstallError("Bootloom GRUB block found without a matching installation record")
        if not old and not priv.fake and DEFAULT_GRUB not in priv.unknown:
            raise InstallError(f"{DEFAULT_GRUB} not found; this does not look like a GRUB system")
        new = with_block(old, managed_block(theme_file, (res.W, res.H), cfg))
        _check_inherited_default(priv, opts, cfg_path, new)
        defaults_mode = priv.file_mode(DEFAULT_GRUB)
        if dry:
            log(f"  {DEFAULT_GRUB} will get this block appended (your own lines are untouched):")
            log("    " + managed_block(theme_file, (res.W, res.H), cfg).replace("\n", "\n    ").rstrip())
        console = any(res.info["console"])
        patch_needed = needs_patcher(cfg, lock, console)
        targets = [theme_dir, SCRIPT_MAIN, DEFAULT_GRUB, state_path("grub"),
                   grub_recovery.ARCHIVE, grub_recovery.RECORD]
        if old and not priv.exists(DEFAULT_GRUB + ".bak-bootloom"):
            targets.append(DEFAULT_GRUB + ".bak-bootloom")
        if set_lock:
            targets.append(SCRIPT_PASS)
        if patch_needed or existing.get("patcher"):
            targets.extend([priv.patcher, f"{STATE_DIR}/patch.json"])
            if F["kernel_hooks"] or existing.get("hooks"):
                targets.extend(HOOKS)
        if not opts.get("no_regen"):
            targets.append(cfg_path)
        check_theme(priv, theme_dir, existing)
        with priv.transaction("grub", targets):
            if not dry:
                check_grub_conflicts(priv)
                check_grub_files(priv, existing)
                check_theme(priv, theme_dir, existing)
            digest = grub_recovery.save(priv, cfg_path, theme_dir)
            if old and not priv.exists(DEFAULT_GRUB + ".bak-bootloom"):
                priv.write(DEFAULT_GRUB + ".bak-bootloom", old, defaults_mode)
            priv.copytree(built, theme_dir)
            script = grub_d_script(fam, resolution=(res.W, res.H), timeout=cfg.timeout if cfg.write_timeout else None)
            priv.write(SCRIPT_MAIN, script, 0o755)
            priv.write(DEFAULT_GRUB, new, defaults_mode)
            if set_lock:
                pw = opts.get("password_value")
                if pw is None and not dry:
                    pw = password.ask_password()
                enc = password.make_hash(pw) if pw else "<hash computed at install time>"
                priv.write(SCRIPT_PASS, password.grub_d_script(cfg.lock_user, enc), 0o700)
            if patch_needed:
                priv.write(priv.patcher, (HELPERS / "bootloom-patch").read_bytes(), 0o755)
                priv.write(f"{STATE_DIR}/patch.json", patch_json(cfg, cfg_path, mkconfig, lock, console), 0o644)
                if F["kernel_hooks"]:
                    for d in ("postinst.d", "postrm.d"):
                        priv.write(f"/etc/kernel/{d}/zzz-bootloom-patch", hook_script(priv.patcher), 0o755)
            elif existing.get("patcher"):
                for old in (priv.patcher, f"{STATE_DIR}/patch.json", "/etc/kernel/postinst.d/zzz-bootloom-patch",
                            "/etc/kernel/postrm.d/zzz-bootloom-patch"):
                    priv.remove(old)
            priv.write(f"{STATE_DIR}/install.json", json.dumps(dict(
                version=__version__, bootloader="grub", family=fam, cfg=cfg_path, theme_dir=theme_dir, mkconfig=mkconfig,
                patcher=patch_needed, patcher_path=priv.patcher, lock=bool(lock),
                hooks=bool(patch_needed and F["kernel_hooks"])), indent=2) + "\n")
            _regen(priv, patch_needed, mkconfig, cfg_path, opts)
            if not dry and not priv.fake and not opts.get("no_regen"):
                verify_grub_install(priv, cfg_path)
            grub_recovery.seal(priv, cfg_path, theme_dir, digest)
    if dry:
        log("\nDry run: nothing was changed.")
    else:
        if opts.get("no_regen"):
            log("\nTheme files installed. Menu regeneration and final checks were skipped. Do not reboot yet.")
        else:
            log("\nInstalled. Before rebooting, run ./bootloom doctor --bootloader grub")
        log(f"To undo this install, inspect {grub_recovery.PREVIEW} and then run {grub_recovery.RESTORE}")
        if patch_needed:
            log("Tip: after editing /etc/default/grub run `bootloom apply` instead of plain update-grub, "
                "so entry rules / password exemptions are re-applied.")
        if lock:
            log("Password lock is on: 'e' and 'c' now ask for the password; booting entries does not.")
    return res


def verify_grub_install(priv, cfg_path):
    """A syntax-valid menu can still point to the wrong theme or lose its OS."""
    text = (priv.read(cfg_path) or b"").decode("utf-8", "replace")
    problem = grub_guard.menu_problem(text, priv=priv)
    if problem:
        raise InstallError(problem)
    if not doctor_grub(dict(root=priv.root, verifying=True), log=priv.log):
        raise InstallError("Post-install GRUB checks failed. Rolling back before reboot.")


def _regen(priv, patch_needed, mkconfig, cfg_path, opts):
    if opts.get("no_regen"):
        priv.log("  (skipping grub.cfg regeneration: --no-regen)")
        return
    # The checked helper replaces grub.cfg outside Priv.write.
    if not priv.dry:
        priv._snapshot(cfg_path)
    if priv.fake or priv.dry:
        priv.run([priv.patcher, "--regen"])
        return
    if not distro.find_command(["grub-script-check", "grub2-script-check"]):
        raise InstallError("grub-script-check or grub2-script-check is required")
    if patch_needed:
        raw = priv.read(f"{STATE_DIR}/patch.json")
        if not raw:
            raise InstallError("missing patch configuration")
        plan = json.loads(raw)
        if plan.get("cfg") != cfg_path:
            raise InstallError("GRUB configuration path mismatch")
    else:
        plan = {"cfg": cfg_path}
    plan["mkconfig"] = mkconfig
    stem = f"{STATE_DIR}/.check-{uuid.uuid4().hex}"
    try:
        priv.write(stem, (HELPERS / "bootloom-patch").read_bytes(), 0o700)
        priv.write(stem + ".json", json.dumps(plan), 0o600)
        priv.run([stem, "--config", stem + ".json", "--regen"])
        priv._sync(cfg_path, os.path.dirname(cfg_path))
    finally:
        for file in (stem, stem + ".json"):
            try:
                priv.remove(file)
            except (OSError, subprocess.SubprocessError) as exc:
                priv.log(f"  cleanup required for {file}: {exc}")


def state_path(backend):
    return f"{STATE_DIR}/" + ("install.json" if backend == "grub" else f"{backend}.json")


def load_state(priv, backend=None):
    """Read a matching backend record, including legacy EFI state when unambiguous."""
    records = {}
    keys = ("grub", "refind", "limine") if not backend else (backend,)
    paths = [(key, state_path(key)) for key in keys]
    if backend != "grub":
        paths.append((None, f"{STATE_DIR}/state.json"))
    for expected, path in paths:
        raw = priv.read(path)
        if raw is None:
            continue
        try:
            doc = json.loads(raw)
        except ValueError as exc:
            raise InstallError(f"invalid installation state at {path}") from exc
        if not isinstance(doc, dict):
            raise InstallError(f"invalid installation state at {path}")
        actual = doc.get("bootloader", "grub" if "family" in doc else "")
        if actual not in ("grub", "refind", "limine") or (expected and actual != expected):
            raise InstallError(f"mismatched installation state at {path}")
        if not expected and actual == "grub":
            raise InstallError("invalid legacy EFI state")
        if actual in keys and actual not in records:
            records[actual] = dict(doc, bootloader=actual)
    if len(records) > 1:
        raise InstallError("multiple installations found, select --bootloader explicitly")
    return next(iter(records.values()), None)


def read_state(priv):
    return load_state(priv, "grub")


def efi_state(priv, backend, paths, required=False):
    state = load_state(priv, backend)
    if required and not state:
        raise InstallError(f"no installation recorded for {backend}")
    if state and any(state.get(key) != paths[key] for key in ("cfg_file", "theme_dst")):
        raise InstallError(f"{backend} state does not match the selected EFI partition")
    return state


def read_efi_config(priv, backend, paths, required=False):
    if backend == "limine":
        from .bootloaders import probe
        sb = probe.secure_boot(priv.root)
        if sb in ("on", "unknown"):
            reason = "is on" if sb == "on" else "could not be verified"
            raise InstallError(
                f"Secure Boot {reason}. Changing limine.conf can invalidate an enrolled configuration "
                "checksum. Bootloom cannot re-enroll or sign Limine. Configuration changes are blocked.")
    state = efi_state(priv, backend, paths, required=required)
    raw = priv.read(paths["cfg_file"])
    if raw is None and not priv.dry:
        raise InstallError(f"Missing {backend} configuration {paths['cfg_file']}")
    text = _decode_utf8(raw, paths["cfg_file"])
    check_block(text)
    if not state and (BEGIN in text or (backend == "limine" and "# bootloom-orig:" in text)):
        raise InstallError("Bootloom markers found without a matching installation record")
    check_theme(priv, paths["theme_dst"], state)
    return raw


def efi_targets(backend, paths):
    cfg = paths["cfg_file"]
    return [cfg, cfg + ".bak-bootloom", paths["theme_dst"], state_path(backend), f"{STATE_DIR}/state.json"]


def retire_legacy_state(priv, backend):
    path = f"{STATE_DIR}/state.json"
    raw = priv.read(path)
    if raw and json.loads(raw).get("bootloader") == backend:
        priv.remove(path)


def apply_grub(opts, log=print):
    priv = Priv(opts.get("root", "/"), opts.get("dry_run", False), log)
    st = read_state(priv)
    if not st:
        raise InstallError("nothing installed yet; run `bootloom install` first")
    check_target(priv, "grub", st["cfg"], opts)
    check_grub_conflicts(priv)
    check_grub_files(priv, st)
    defaults = _decode_utf8(priv.read(DEFAULT_GRUB), DEFAULT_GRUB)
    _check_inherited_default(priv, opts, st["cfg"], defaults)
    with priv.transaction("grub", [st["cfg"]]):
        _regen(priv, st["patcher"], st["mkconfig"], st["cfg"], opts)
        if not priv.dry and not priv.fake and not opts.get("no_regen"):
            verify_grub_install(priv, st["cfg"])
    log("grub.cfg regenerated.")


def uninstall_grub(opts, log=print):
    from . import grub_recovery

    priv = Priv(opts.get("root", "/"), opts.get("dry_run", False), log)
    st = read_state(priv)
    if not st:
        raise InstallError("no GRUB installation recorded")
    fam = st.get("family") or distro.detect(distro.read_os_release(opts.get("root", "/") if priv.fake else "/"))[0] or "generic"
    if fam.startswith("unsupported"):
        fam = "generic"
    F = distro.FAMILIES[fam]
    cfg_path = st.get("cfg") or F["cfg"]
    theme_dir = grub_theme_dir(fam, cfg_path)
    mkconfig = st.get("mkconfig") or distro.find_command(F["mkconfig"]) or "/usr/sbin/grub-mkconfig"
    check_target(priv, "grub", cfg_path, opts)
    check_grub_files(priv, st)
    if st.get("theme_dir", theme_dir) != theme_dir:
        raise InstallError("unexpected recorded theme destination")
    log("Removing bootloom:")
    old = _decode_utf8(priv.read(DEFAULT_GRUB), DEFAULT_GRUB)
    check_block(old)
    check_theme(priv, theme_dir, st)
    targets = [DEFAULT_GRUB, SCRIPT_MAIN, SCRIPT_PASS, priv.patcher, *HOOKS, theme_dir,
               f"{STATE_DIR}/patch.json", state_path("grub"), cfg_path]
    if grub_recovery.available(priv):
        targets.extend((grub_recovery.RECORD, grub_recovery.ARCHIVE))
    with priv.transaction("grub", targets):
        grub_recovery.retire(priv)
        if BEGIN in old:
            priv.write(DEFAULT_GRUB, without_block(old), priv.file_mode(DEFAULT_GRUB))
        for p in (SCRIPT_MAIN, SCRIPT_PASS, priv.patcher, "/etc/kernel/postinst.d/zzz-bootloom-patch",
                  "/etc/kernel/postrm.d/zzz-bootloom-patch"):
            priv.remove(p)
        priv.remove(theme_dir, tree=True)
        priv.remove(f"{STATE_DIR}/patch.json")
        priv.remove(state_path("grub"))
        _regen(priv, False, mkconfig, cfg_path, opts)
    state_dir = Path(priv.path(STATE_DIR))
    if priv.fake and not priv.dry and state_dir.is_dir() and not any(state_dir.iterdir()):
        state_dir.rmdir()
    if opts.get("dry_run"):
        log("Dry run: nothing was changed.")
    else:
        log(f"Done. Your own /etc/default/grub lines were never edited; a copy of the pre-install file is "
            f"kept at {DEFAULT_GRUB}.bak-bootloom.")


def set_password(cfg, opts, log=print, remove=False):
    priv = Priv(opts.get("root", "/"), opts.get("dry_run", False), log)
    _resolve(opts=dict(opts, bootloader="grub"))
    check_grub_conflicts(priv)
    st = read_state(priv)
    if not st:
        raise InstallError("install the theme first (`bootloom install`)")
    fam_info = distro.FAMILIES.get(st.get("family"), distro.FAMILIES["generic"])
    check_target(priv, "grub", st["cfg"], opts)
    check_grub_files(priv, st)
    defaults = _decode_utf8(priv.read(DEFAULT_GRUB), DEFAULT_GRUB)
    _check_inherited_default(priv, opts, st["cfg"], defaults)
    raw = priv.read(f"{STATE_DIR}/patch.json")
    pj = json.loads(raw) if raw else json.loads(patch_json(cfg, st["cfg"], st["mkconfig"], not remove))
    targets = [SCRIPT_PASS, priv.patcher, f"{STATE_DIR}/patch.json", state_path("grub"), st["cfg"]]
    if fam_info["kernel_hooks"]:
        targets.extend(HOOKS)
    with priv.transaction("grub", targets):
        if not priv.dry:
            check_grub_conflicts(priv)
        if remove:
            priv.remove(SCRIPT_PASS)
            pj["unrestricted"] = False
            st["lock"] = False
        else:
            pw = opts.get("password_value") or password.ask_password()
            priv.write(SCRIPT_PASS, password.grub_d_script(cfg.lock_user, password.make_hash(pw)), 0o700)
            pj["unrestricted"] = True
            st["lock"] = True
        priv.write(priv.patcher, (HELPERS / "bootloom-patch").read_bytes(), 0o755)
        priv.write(f"{STATE_DIR}/patch.json", json.dumps(pj, indent=2) + "\n", 0o644)
        if fam_info["kernel_hooks"]:
            for d in ("postinst.d", "postrm.d"):
                priv.write(f"/etc/kernel/{d}/zzz-bootloom-patch", hook_script(priv.patcher), 0o755)
        st["patcher"] = True
        st["patcher_path"] = priv.patcher
        st["hooks"] = bool(fam_info["kernel_hooks"])
        priv.write(f"{STATE_DIR}/install.json", json.dumps(st, indent=2) + "\n", 0o644)
        _regen(priv, True, st["mkconfig"], st["cfg"], opts)
        if not priv.dry and not priv.fake and not opts.get("no_regen"):
            verify_grub_install(priv, st["cfg"])
    log("Password lock removed." if remove else
        f"Password lock set for user '{cfg.lock_user}'. 'e' and 'c' ask for it; booting entries does not.")


# ----------------------------------------------------------------- doctor
def doctor_grub(opts, log=print):
    priv = Priv(opts.get("root", "/"), False, lambda *a: None)
    ok = True

    def rep(good, msg, fix=""):
        nonlocal ok
        ok = ok and bool(good)
        log(("  [ ok ] " if good else "  [FAIL] ") + msg + (f"\n         -> {fix}" if (fix and not good) else ""))

    for problem in grub_guard.conflicts(priv):
        rep(False, problem)
    st = read_state(priv)
    rep(st is not None, "bootloom is installed", "run: bootloom install")
    fam = (st or {}).get("family") or distro.detect(distro.read_os_release(opts.get("root", "/") if priv.fake else "/"))[0] or "generic"
    F = distro.FAMILIES.get(fam, distro.FAMILIES["generic"])
    rep(fonts.find_mkfont() is not None, "grub-mkfont is available", F["hint"])
    theme_dir = (st or {}).get("theme_dir") or f"{F['themes']}/{NAME}"
    tdir = Path(priv.path(theme_dir))
    rep((tdir / "theme.txt").is_file(), f"theme files present in {theme_dir}", "run: bootloom install")
    if (tdir / "theme.txt").is_file():
        txt = (tdir / "theme.txt").read_text(encoding="utf-8", errors="replace")
        used = set(re.findall(r'(?:font|terminal-font|message-font|item_font|selected_item_font)\s*[:=]\s*"([^"]+)"', txt))
        have = {}
        for f in sorted(tdir.glob("*.pf2")):
            try:
                have[fonts.PF2(f).name] = f.name
            except fonts.FontError:
                pass
        for name in sorted(used):
            rep(name in have, f"font '{name}' exists as a .pf2 file",
                "re-run install: GRUB falls back to a tiny font when names differ")
        for f in sorted(tdir.glob("*.pf2")):
            try:
                fonts.verify(f)
            except fonts.FontError as e:
                rep(False, str(e), "rebuild with a different font")
        order = re.findall(r"^\+\s*(\w+)", txt, re.M)
        rep(bool(order) and order[-1] == "image", "panel image is listed last (drawn underneath the text)")
    default = (priv.read(DEFAULT_GRUB) or b"").decode("utf-8", "replace")
    rep(BEGIN in default, f"{DEFAULT_GRUB} has the managed block", "run: bootloom install")
    cfgp = (st or {}).get("cfg") or F["cfg"]
    for problem in grub_guard.boot_mount_problems(priv, os.path.dirname(cfgp)):
        rep(False, problem)
    combined_defaults = default + "\n" + _default_grub_dropins(priv)
    if _uses_saved_default(combined_defaults) and ((not priv.fake) or opts.get("mounts_file")):
        fs, dev, mp = distro.boot_filesystem(os.path.dirname(cfgp), mounts_file=opts.get("mounts_file", "/proc/mounts"))
        rep(not distro.is_unwritable_grubenv_fs(fs, dev or ""),
            f"GRUB_SAVEDEFAULT is compatible with {mp or '/boot'} filesystem ({fs or 'unknown'})",
            "disable remember_last / GRUB_SAVEDEFAULT on Btrfs/ZFS/LVM to prevent 'sparse file not allowed'")
    checker = distro.find_command(["grub-script-check", "grub2-script-check"])
    rep(checker is not None, "grub-script-check is available", F["hint"])
    cfgtxt = (priv.read(cfgp) or b"").decode("utf-8", "replace")
    if cfgtxt:
        if checker and not priv.fake and os.access(cfgp, os.R_OK):
            chk = subprocess.run([checker, cfgp], capture_output=True, text=True)
            rep(chk.returncode == 0, f"{cfgp} passes {os.path.basename(checker)}",
                (chk.stderr or chk.stdout or "").strip() or "run: sudo ./bootloom apply")
        if st and not opts.get("verifying"):
            problem = grub_guard.menu_problem(cfgtxt, priv=priv)
            if problem:
                rep(False, problem)
        rep("bootloom/theme.txt" in cfgtxt, "grub.cfg points at the theme", "run: bootloom apply")
        rep("background_image" in cfgtxt, "grub.cfg repaints the wallpaper behind the boot console (no black box)",
            "run: bootloom apply")
        rep(len(re.findall(r"^\s*loadfont .*bootloom.*\.pf2", cfgtxt, re.M)) >= 3,
            "grub.cfg loads the three theme fonts", "run: bootloom apply")
    else:
        rep(False, f"could not read {cfgp} (try with sudo)", "")
    if (st or {}).get("lock"):
        rep(priv.exists(SCRIPT_PASS), "password script present")
        if cfgtxt:
            bad = [n for n, ln in enumerate(cfgtxt.split("\n"), 1)
                   if re.match(r"\s*(menuentry|submenu)\s", ln) and "--unrestricted" not in ln and "--users" not in ln]
            rep(not bad, "every menu entry is exempt from the password (so booting never asks)",
                f"run: sudo {priv.patcher} --regen")
    native = distro.detect_resolution()
    if native and native[0] >= 2560 and 'GRUB_GFXMODE="3840' in default:
        log("  [info] 4K GRUB_GFXMODE detected; if menu text looks small, set resolution = 1080p or font_scale = 1.2")
    if not opts.get("verifying"):
        from . import grub_recovery
        try:
            if grub_recovery.available(priv):
                log(f"  [info] Inspect the previous GRUB recovery point with {grub_recovery.PREVIEW}")
        except InstallError as exc:
            rep(False, str(exc))
        log("\nAll good." if ok else "\nSome checks failed; see the hints above.")
    return ok


# ----------------------------------------------------------------- multi-bootloader dispatch
def _resolve(cfg=None, opts=None, fallback_when_none=None):
    from . import bootloaders

    opts = opts or {}
    root = opts.get("root", "/")
    probe = Priv(root, dry=True, log=lambda *_: None)
    if probe.stat_kind(JOURNAL) not in ("missing", "unknown"):
        raise InstallError(PENDING)
    esp = opts.get("esp")
    override = opts.get("bootloader")
    try:
        backend, report = bootloaders.resolve_backend(
            cfg, override=override, root=root, esp=esp, fallback_when_none=fallback_when_none)
    except bootloaders.UnsupportedBootloaderError as e:
        raise InstallError(str(e))
    if not opts.get("dry_run") and any(not bootloaders.detect_mod.searchable(e["path"]) for e in report.esps):
        raise InstallError("Cannot verify all EFI storage. Check permissions before changing boot files.")
    return backend, report


def install(cfg, opts=None, log=print, ask=True):
    opts = dict(opts or {})
    backend, report = _resolve(cfg, opts, fallback_when_none="grub" if opts.get("dry_run") else None)
    log(f"Bootloader: {backend.name} ({report.firmware.upper()})")
    if backend.id == "grub":
        return install_grub(cfg, opts, log=log, ask=ask)
    return backend.install(cfg, opts=opts, log=log, ask=ask)


def apply(opts=None, log=print, cfg=None):
    opts = dict(opts or {})
    priv = Priv(opts.get("root", "/"), opts.get("dry_run", False), log)
    st = load_state(priv, opts.get("bootloader"))
    if not st:
        raise InstallError("no matching installation recorded")
    backend, _ = _resolve(opts=dict(opts, bootloader=st["bootloader"]))
    if backend.id == "grub":
        return apply_grub(opts, log=log)
    if cfg is None:
        from . import config as cfg_mod
        conf_p = Path(opts.get("conf", "theme.conf"))
        cfg = cfg_mod.load(conf_p) if conf_p.is_file() else cfg_mod.Config().validate()
    return backend.apply(cfg, opts=opts, log=log)


def uninstall(opts=None, log=print):
    opts = dict(opts or {})
    priv = Priv(opts.get("root", "/"), opts.get("dry_run", False), log)
    st = load_state(priv, opts.get("bootloader"))
    if not st:
        raise InstallError("no matching installation recorded")
    backend, _ = _resolve(opts=dict(opts, bootloader=st["bootloader"]))
    return backend.uninstall(opts=opts, log=log)


def report_recovery(priv):
    """Report a recovery map only. Never replay paths from a file as commands."""
    kind = priv.stat_kind(JOURNAL)
    if kind == "unknown":
        priv.log(f"  [info] Cannot inspect {JOURNAL} without sudo; run `sudo ./bootloom doctor` to check recovery state.")
        return False
    if kind == "missing":
        return False
    priv.log(f"  [FAIL] {PENDING}")
    priv.log("  First confirm no operation is running. Keep copies of the journal and affected files.")
    raw = priv.read(JOURNAL)
    if not raw:
        priv.log("  Inspect the protected journal as administrator before continuing.")
        return True
    try:
        record = json.loads(raw)
        if (record["version"] != 1 or record["status"] not in ("active", "committed")
                or not isinstance(record["changes"], list)):
            raise ValueError
        priv.log(f"  Backend {record['bootloader']!r}, status {record['status']!r}")
        if record["status"] == "committed":
            priv.log("  Changes committed. Verify the installed files before retiring leftover backups.")
        else:
            priv.log("  Incomplete change. Inspect in reverse order. A missing backup can indicate an "
                     "untouched or already restored file. Never discard the only copy.")
        for item in reversed(record["changes"]):
            backup = item["backup"]
            detail = f"original copy {backup!r}" if backup else "previously absent"
            priv.log(f"    {item['path']!r} — {detail}")
        priv.log("  Validate the restored configuration and boot entries before archiving the journal.")
    except (KeyError, TypeError, ValueError):
        priv.log("  Invalid recovery journal. Preserve all copies for manual inspection.")
    return True


def doctor(opts=None, log=print):
    opts = dict(opts or {})
    from . import bootloaders

    root = opts.get("root", "/")
    override = opts.get("bootloader")
    if report_recovery(Priv(root, dry=True, log=log)):
        return False
    report = bootloaders.detect(root=root, mounts_file=opts.get("mounts_file"))
    log(f"Boot firmware: {report.firmware.upper()}")
    if report.ambiguity:
        log(f"  [FAIL] {report.message}")
        return False
    for esp in report.esps:
        log(f"  ESP: {esp['mountpoint']} ({esp['fstype']})")
    if report.active:
        log(f"Active bootloader: {report.active.name} ({'supported' if report.active.supported else bootloaders.UNSUPPORTED_REASON})")
    if override or (report.active and report.active.supported):
        try:
            backend, _ = bootloaders.resolve_backend(None, override=override, root=root, esp=opts.get("esp"))
        except bootloaders.UnsupportedBootloaderError as e:
            log(f"  [FAIL] {e}")
            return False
    else:
        if report.active and not report.active.supported:
            log(f"  [FAIL] Detected {report.active.name}: {bootloaders.UNSUPPORTED_REASON}")
            return False
        backend = bootloaders.get_backends()[report.active.id] if (report.active and report.active.supported) else bootloaders.get_backends()["grub"]
    return backend.doctor(opts=opts, log=log)
