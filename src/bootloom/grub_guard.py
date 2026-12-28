"""Read-only checks shared by GRUB installation, Studio and doctor."""
import os
import re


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
    if generators.is_dir():
        for path in sorted(generators.iterdir()):
            if ("onepiece" in path.name.lower() and not path.name.startswith(".")
                    and path.is_file() and path.stat().st_mode & 0o111):
                legacy.append("/etc/grub.d/" + path.name)

    settings = ["/etc/default/grub"]
    dropins = priv._safe_path("/etc/default/grub.d")
    if dropins.is_dir():
        settings.extend("/etc/default/grub.d/" + p.name for p in sorted(dropins.glob("*.cfg")))
    for path in settings:
        settings_file = priv._safe_path(path)
        if settings_file.exists() and not settings_file.is_file():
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
    for name in ("gallery-pending", "gallery", "gallery-backup", "gallery-awaiting"):
        if os.path.lexists(priv.path("/etc/bootloom/" + name)):
            problems.append(f"The prebuilt gallery owns /etc/bootloom/{name}. "
                            "Use bootloom-grub doctor and the gallery recovery guide before switching installers.")
            break
    return problems


def menu_problem(text):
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
    return ""
