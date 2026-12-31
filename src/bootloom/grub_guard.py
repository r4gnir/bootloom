"""Read-only checks shared by GRUB installation, Studio and doctor."""
import os
from pathlib import Path
import re


def boot_mount_problems(priv, boot_dir="/boot/grub"):
    """Verify /etc/fstab-declared /boot paths are actually mounted."""
    if priv.fake and not os.path.isfile(priv.path("/etc/fstab")):
        return []
    fstab = priv._safe_path("/etc/fstab")
    # /proc/mounts is a kernel symlink to self/mounts on Linux; read it directly.
    mounts = Path(priv.path("/proc/mounts"))
    if not (os.path.isfile(fstab) and os.path.isfile(mounts)):
        return []
    try:
        fstab_lines = fstab.read_text(encoding="utf-8", errors="replace").splitlines()
        mount_lines = mounts.read_text(encoding="utf-8", errors="replace").splitlines()
    except PermissionError:
        if priv.dry:
            priv.unknown.add("/etc/fstab")
            priv.log("  unknown: permission denied reading /etc/fstab or /proc/mounts")
            return []
        return ["Cannot verify /boot mount against /etc/fstab. Run with sudo or check mount permissions."]
    mounted = {parts[1].replace("\\040", " ") for ln in mount_lines if len((parts := ln.split())) >= 2}
    problems = []
    for target in ("/boot", boot_dir):
        declared = any(
            len((parts := ln.split())) >= 2 and not parts[0].startswith("#") and parts[1].replace("\\040", " ") == target
            for ln in fstab_lines
        )
        if declared and target not in mounted:
            problems.append(f"Missing mount {target} declared in /etc/fstab. Mount the boot filesystem before continuing.")
    return problems


def bls_problems(priv, text):
    """When grub.cfg delegates to blscfg, verify at least one entry references an existing kernel."""
    if not any(re.match(r"^\s*blscfg(?:\s|$)", ln) for ln in text.splitlines() if not ln.lstrip().startswith("#")):
        return ""
    entries_dir = priv._safe_path("/boot/loader/entries")
    try:
        if not entries_dir.is_dir():
            return "GRUB uses blscfg but /boot/loader/entries is missing. Verify /boot is mounted."
        confs = sorted(entries_dir.glob("*.conf"))
    except PermissionError:
        if priv.dry:
            priv.unknown.add("/boot/loader/entries")
            return ""
        return "Cannot inspect /boot/loader/entries. Run with sudo."
    for item in confs:
        try:
            if item.is_symlink() or not item.is_file() or item.stat().st_size == 0:
                continue
            raw = item.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        kernel = ""
        for line in raw.splitlines():
            parts = line.split(None, 1)
            if len(parts) == 2 and parts[0] in ("linux", "efi"):
                kernel = parts[1].strip()
                break
        if not kernel or ".." in kernel or "memtest" in kernel.lower():
            continue
        rel = kernel.lstrip("/")
        candidates = [priv._safe_path("/boot/" + rel)]
        if rel.startswith("boot/"):
            # Single-partition installs (e.g. Fedora Cloud btrfs) emit `linux /boot/vmlinuz-...`.
            candidates.append(priv._safe_path("/" + rel))
        for kpath in candidates:
            try:
                if kpath.is_file() and kpath.stat().st_size > 0:
                    return ""
            except OSError:
                continue
    return "No usable BLS entries with an existing kernel file under /boot. Verify /boot/loader/entries before rebooting."


def conflicts(priv):
    """Look for conflicting owners, never source shell settings or run generators."""
    problems = []
    legacy = []
    for path in ("/etc/onepiece-grub", "/usr/local/sbin/onepiece-grub-patch",
                 "/usr/local/bin/onepiece-grub-patch", "/etc/kernel/postinst.d/zzz-onepiece-patch",
                 "/etc/kernel/postrm.d/zzz-onepiece-patch"):
        if os.path.lexists(priv.path(path)):
            legacy.append(path)

    generators = priv._safe_path("/etc/grub.d")
    try:
        gen_is_dir = generators.is_dir()
        gen_entries = sorted(generators.iterdir()) if gen_is_dir else []
    except PermissionError:
        gen_entries = []
        if priv.dry:
            priv.unknown.add("/etc/grub.d")
            priv.log("  unknown: permission denied inspecting /etc/grub.d")
        else:
            problems.append("Cannot inspect /etc/grub.d. Run with sudo.")
    for path in gen_entries:
        if ("onepiece" in path.name.lower() and not path.name.startswith(".")
                and path.is_file() and path.stat().st_mode & 0o111):
            legacy.append("/etc/grub.d/" + path.name)

    settings = ["/etc/default/grub"]
    dropins = priv._safe_path("/etc/default/grub.d")
    try:
        if dropins.is_dir():
            settings.extend("/etc/default/grub.d/" + p.name for p in sorted(dropins.glob("*.cfg")))
    except PermissionError:
        if priv.dry:
            priv.unknown.add("/etc/default/grub.d")
            priv.log("  unknown: permission denied inspecting /etc/default/grub.d")
        else:
            problems.append("Cannot inspect /etc/default/grub.d. Run with sudo.")
    for path in settings:
        settings_file = priv._safe_path(path)
        try:
            exists = settings_file.exists()
            is_file = settings_file.is_file() if exists else False
        except PermissionError:
            if priv.dry:
                priv.unknown.add(path)
                priv.log(f"  unknown: permission denied reading {path}")
                continue
            problems.append(f"Cannot read {path}. Have an administrator check the GRUB settings.")
            continue
        if exists and not is_file:
            problems.append(f"Expected a regular GRUB settings file at {path}.")
            continue
        raw = priv.read(path)
        if raw is None:
            if path in priv.unknown:
                problems.append(f"Cannot read {path}. Have an administrator check the GRUB settings.")
            continue
        text = raw.decode("utf-8", "replace")
        if re.search(r"(?m)^\s*#\s*(?:>>>|<<<)\s*onepiece-grub\b", text, re.I):
            legacy.append(path)
        # An ordinary theme in /etc/default/grub is safe to supersede. A
        # later override can silently undo Bootloom's managed setting.
        if path != settings[0] and re.search(r"(?m)^\s*(?:export\s+)?GRUB_THEME\s*=", text):
            problems.append(f"{path} sets GRUB_THEME after /etc/default/grub. "
                            "Resolve the override with its owner, then refresh Review.")
    if legacy:
        problems.append("Legacy onepiece-grub integration detected at " + ", ".join(legacy) +
                        ". Back it up and use its original installer to disable the integration "
                        "before switching. Keep the old theme files. See docs/BOOTLOADERS.md.")

    state_dir = priv._safe_path("/etc/bootloom")
    try:
        state_exists = state_dir.exists()
        state_entries = os.listdir(state_dir) if state_exists and state_dir.is_dir() else []
    except PermissionError:
        if priv.dry:
            priv.unknown.add("/etc/bootloom")
            priv.log("  unknown: permission denied inspecting /etc/bootloom")
        else:
            problems.append("Cannot inspect /etc/bootloom (protected by root). Run with sudo to check gallery ownership.")
        state_entries = []
    for name in ("gallery-pending", "gallery", "gallery-backup", "gallery-awaiting"):
        if name in state_entries:
            problems.append(f"The prebuilt gallery owns /etc/bootloom/{name}. "
                            "Use bootloom-grub doctor and the gallery recovery guide before switching installers.")
            break
    return problems


def menu_problem(text, priv=None):
    """Check the final generator output too, including third-party scripts."""
    themes = re.findall(r"(?m)^\s*set\s+theme=(.+)$", text)
    if not themes or not re.search(r"""/themes/bootloom/(?:[^/\s]+/)*theme\.txt['"]?\s*(?:#.*)?$""", themes[-1]):
        return "Generated GRUB menu does not select Bootloom. Check other theme generators in /etc/grub.d."
    for action in ("Restart", "Shutdown"):
        title = rf"""(?:"{action}"|'{action}'|{action})"""
        if len(re.findall(rf"(?mi)^\s*menuentry\s+{title}\s", text)) > 1:
            return f"Multiple {action} entries in the generated menu. Check other generators in /etc/grub.d."
    boot = r"(?:^|[;{])\s*(?:linux(?:efi|16)?|chainloader|multiboot2?|blscfg)\b"
    if not any(re.search(boot, line) for line in text.splitlines()
               if not line.lstrip().startswith("#") and "memtest" not in line.lower()):
        return "No OS boot commands found in the generated GRUB menu. Check /boot and the OS generators."
    if priv is not None:
        return bls_problems(priv, text)
    return ""
