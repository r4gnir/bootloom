# The launcher feeds this script to /bin/sh after download and consent.
set -eu
umask 077
LC_ALL=C
export LC_ALL
unset TAR_OPTIONS GZIP
action=$1 dry=$2 slug=$3 mode=$4 package=$5 checksum=$6
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
fail() { printf 'Bootloom: %s\n' "$*" >&2; exit 1; }

defaults=/etc/default/grub
helper=/etc/grub.d/41_bootloom
control=/etc/bootloom
state=$control/gallery
pending=$control/gallery-pending
boot=
for name in grub grub2; do
    [ -f "/boot/$name/grub.cfg" ] || continue
    [ -z "$boot" ] || fail "Found both GRUB configurations. Confirm which one boots before installing."
    boot=/boot/$name
done
[ -n "$boot" ] && [ -s "$defaults" ] || fail "No usable GRUB configuration. Check /etc/default/grub and mount the correct /boot."
cfg=$boot/grub.cfg
dest=$boot/themes/bootloom
for path in "/boot" "$boot" "$cfg" "$boot/themes" "$dest" "/etc" \
    "/etc/default" "$defaults" "/etc/grub.d" "$helper" "$control" "$state" "$pending"; do
    [ ! -L "$path" ] || fail "Refusing symbolic link $path. Check the boot paths."
done
[ -d "/etc/grub.d" ] || fail "Missing /etc/grub.d. Check the installed GRUB utilities."
if [ -d "$control" ] && [ ! -x "$control" ]; then
    fail "Cannot inspect $control. Ask an administrator to review this installation."
fi
[ ! -e "$pending" ] && [ ! -e "$control/recovery.json" ] ||
    fail "An interrupted change needs attention. Preserve the backups in $control and inspect them before rebooting."
for path in "$control/install.json" "$control/patch.json" "/etc/grub.d/01_bootloom_password"; do
    [ ! -e "$path" ] || fail "An existing Bootloom installation owns $path. Use its original installer to remove it first."
done
if [ -e "/etc/NIXOS" ] || grep -q '^ID=.*nixos' "/etc/os-release" 2>/dev/null; then
    fail "NixOS manages GRUB declaratively. Configure its theme in configuration.nix."
fi
# Firmware strings are UTF-16. Reject positive evidence of another active loader.
efi=/sys/firmware/efi/efivars
check_loader() {
    if tr -d '\000' < "$1" | grep -Eiq 'systemd-boot|gummiboot|refind|limine|zfsbootmenu|clover|bootmgfw\.efi'; then
        fail "A different EFI bootloader is active. Confirm that the machine boots from GRUB."
    fi
}
for info in "$efi"/LoaderInfo-*; do
    if [ -r "$info" ]; then check_loader "$info"; fi
done
for current in "$efi"/BootCurrent-*; do
    [ -r "$current" ] || continue
    # Four attribute bytes followed by a little-endian 16-bit Boot#### number.
    number=$(od -An -j4 -N2 -tx1 "$current" | tr -d ' \n' | sed -E 's/(..)(..)/\2\1/' | tr a-f A-F)
    [ "${#number}" = 4 ] || continue
    for entry in "$efi"/Boot"$number"-*; do
        if [ -r "$entry" ]; then check_loader "$entry"; fi
    done
done
checker=$(command -v grub-script-check || command -v grub2-script-check) ||
    fail "Install grub-script-check or grub2-script-check."
if [ "$action" != doctor ]; then
    generator=$(command -v grub-mkconfig || command -v grub2-mkconfig) ||
        fail "Install grub-mkconfig or grub2-mkconfig."
fi
if [ "$action" = install ] && grep -Eq '^[[:space:]]*GRUB_SAVEDEFAULT=.*true' "$defaults"; then
    if grep -Eq '^[^ ]+ /(|boot|boot/grub2?) (btrfs|zfs|f2fs) ' "/proc/mounts" 2>/dev/null; then
        fail "Check GRUB_SAVEDEFAULT on this filesystem. GRUB may not be able to update its saved entry."
    fi
fi

work=$(mktemp -d /tmp/bootloom-verify.XXXXXXXX) || fail "Check writable space in /tmp."
stage=
locked=no
editing=no
old=no
committed=no
rollback() {
    echo "Bootloom: reverting the incomplete change." >&2
    cp -p -- "$pending/defaults" "$defaults" || return 1
    if [ "$old" = yes ]; then
        cp -p -- "$pending/helper" "$helper" || return 1
    else
        rm -f -- "$helper" || return 1
    fi
    if [ -e "$stage/previous" ]; then
        if [ -e "$dest" ]; then mv -T -- "$dest" "$stage/rejected" || return 1; fi
        mv -T -- "$stage/previous" "$dest" || return 1
    elif [ "$old" = no ] && [ -e "$dest" ]; then
        mv -T -- "$dest" "$stage/rejected" || return 1
    fi
    if [ -e "$pending/previous" ]; then
        if [ -e "$state" ]; then mv -T -- "$state" "$pending/rejected" || return 1; fi
        mv -T -- "$pending/previous" "$state" || return 1
    elif [ "$old" = no ] && [ -e "$state" ]; then
        mv -T -- "$state" "$pending/rejected" || return 1
    fi
    if [ -e "$stage/grub.cfg.before" ]; then mv -fT -- "$stage/grub.cfg.before" "$cfg" || return 1; fi
    return 0
}
cleanup() {
    status=$?
    trap - EXIT HUP INT TERM
    if [ "$editing" = yes ] && [ "$committed" = no ]; then
        if ! rollback; then
            echo "Bootloom: rollback incomplete. Do not reboot. Preserve $pending and $stage for recovery." >&2
            exit 1
        fi
    fi
    if [ "$status" != 0 ]; then
        echo "Bootloom: stopped. Review the error above and check permissions and free space before retrying." >&2
    fi
    rm -rf -- "$work"
    if [ -n "$stage" ]; then rm -rf -- "$stage"; fi
    if [ "$locked" = yes ]; then rm -rf -- "$pending"; fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT HUP TERM

inventory() (
    cd "$1"
    find . ! -type d ! -type f -print > "$work/special"
    [ ! -s "$work/special" ] || fail "Unexpected links or devices in the theme directory. Preserve it first."
    find . -type f -exec sha256sum {} + > "$work/files"
    find . -type d -print >> "$work/files"
    sort "$work/files"
)
check_menu() {
    "$checker" "$1" || fail "GRUB rejected the generated menu. Check /etc/default/grub and /etc/grub.d."
    grep -E '^[[:space:]]*(menuentry[[:space:]]|blscfg([[:space:]]|$))' "$1" |
        grep -Evq -- '--class (restart|shutdown) --class tool' ||
        fail "No boot entries found. Check the mounted /boot and GRUB configuration."
    if [ "$action" != uninstall ]; then
        grep -Eq '^[[:space:]]*set theme=.*\/themes/bootloom/theme\.txt' "$1" ||
            fail "The generated menu does not load Bootloom. Check GRUB_THEME and the GRUB scripts."
        for face in main small title; do
            grep -Fq "/themes/bootloom/$face.pf2" "$1" ||
                fail "Missing $face font in the generated menu. Check /etc/grub.d/41_bootloom."
        done
    fi
}
if [ "$action" = install ]; then
    # Copy and verify again in a private directory before privileged extraction.
    [ -f "$package" ] && [ ! -L "$package" ] || fail "Missing package. Download it again."
    cp -- "$package" "$work/package"
    (cd "$work" && printf '%s  package\n' "$checksum" | sha256sum -c - >/dev/null) ||
        fail "Package changed during verification. Retry with a new download."
    mkdir "$work/unpacked"
    (cd "$work/unpacked" && tar -xzf "$work/package" --no-same-owner --no-same-permissions &&
        sha256sum -c FILES.sha256 >/dev/null) || fail "Damaged theme package. Check free space and download it again."
    for f in 41_bootloom theme/theme.txt theme/background.png theme/main.pf2 theme/title.pf2 theme/small.pf2; do
        [ -s "$work/unpacked/$f" ] || fail "The download is incomplete. Missing $f."
    done
fi
if [ "$dry" = no ] && [ "$action" != doctor ]; then
    mkdir -p -- "$control"
    mkdir -- "$pending" || fail "Another installation is in progress. Inspect $pending before retrying."
    locked=yes
fi
if [ -d "$state" ]; then
    [ -r "$state/selection" ] || fail "Cannot read the Bootloom record. Check permissions and backups."
    old=yes
    [ "$(cat "$state/boot")" = "$boot" ] || fail "The active GRUB path changed. Check your /boot mount."
    cmp -s "$defaults" "$state/current" || fail "$defaults was edited. Compare it with $state/current and preserve your changes before continuing."
    cmp -s "$helper" "$state/helper" || fail "The Bootloom GRUB helper changed. Preserve it before continuing."
    inventory "$dest" > "$work/current"
    cmp -s "$work/current" "$state/files" || fail "Installed theme files changed. Preserve local edits before continuing."
    original=$state/original
elif [ "$action" != install ]; then
    fail "No prebuilt Bootloom theme is installed. Check the active /boot and original installer."
else
    [ ! -e "$dest" ] && [ ! -e "$helper" ] && [ ! -e "$state" ] ||
        fail "Untracked Bootloom files already exist. Preserve them or use the original uninstaller."
    if grep -Eq '>>> bootloom|<<< bootloom' "$defaults"; then
        fail "Found earlier Bootloom settings. Use the original installer to remove them."
    fi
    original=$defaults
fi
if [ "$action" = doctor ]; then
    check_menu "$cfg"
    echo "Verified $(cat "$state/selection") in $dest."
    exit 0
fi
echo "Plan: $action at $dest, update $defaults and $helper, validate $cfg."
if [ "$dry" = yes ]; then echo "Dry run complete. No boot files changed."; exit 0; fi

# Keep backups on their original filesystems until the new grub.cfg passes validation.
stage=$(mktemp -d "$boot/.bootloom.XXXXXXXX")
printf '%s\n' "$stage" > "$pending/boot-stage"
cp -p -- "$defaults" "$pending/defaults"
cp -p -- "$cfg" "$stage/grub.cfg.before"
if [ "$old" = yes ]; then cp -p -- "$helper" "$pending/helper"; fi
cp -p -- "$original" "$pending/new-defaults"
if [ "$action" = install ]; then
    if [ ! -d "$boot/themes" ]; then mkdir -m 755 -- "$boot/themes"; fi
    cp -R -- "$work/unpacked/theme" "$stage/new"
    chmod -R u=rwX,go=rX "$stage/new"
    mkdir "$pending/new"
    cp -p -- "$original" "$pending/new/original"
    cp -- "$work/unpacked/41_bootloom" "$pending/new/helper"
    cp -R -- "$work/unpacked/notices" "$pending/new/notices"
    printf '%s %s\n' "$slug" "$mode" > "$pending/new/selection"
    printf '%s\n' "$boot" > "$pending/new/boot"
    inventory "$stage/new" > "$pending/new/files"
    cat >> "$pending/new-defaults" <<SETTINGS

# >>> bootloom >>> (prebuilt GRUB gallery)
unset GRUB_TERMINAL
GRUB_THEME="$boot/themes/bootloom/theme.txt"
GRUB_GFXMODE="$mode,auto"
GRUB_GFXPAYLOAD_LINUX=keep
GRUB_TERMINAL_OUTPUT="gfxterm"
# <<< bootloom <<<
SETTINGS
    cp -p -- "$pending/new-defaults" "$pending/new/current"
    cp -- "$pending/new/helper" "$pending/new-helper"
    chmod 755 "$pending/new-helper"
fi
cmp -s "$defaults" "$pending/defaults" && cmp -s "$cfg" "$stage/grub.cfg.before" ||
    fail "GRUB files changed during preparation. Inspect and retry."
editing=yes
if [ "$old" = yes ]; then mv -T -- "$dest" "$stage/previous"; fi
if [ "$action" = install ]; then
    mv -T -- "$stage/new" "$dest"
    mv -fT -- "$pending/new-helper" "$helper"
else
    rm -f -- "$helper"
fi
mv -fT -- "$pending/new-defaults" "$defaults"
"$generator" -o "$stage/grub.cfg" || fail "GRUB menu generation failed. Check the generator output above."
check_menu "$stage/grub.cfg"
chmod --reference="$cfg" "$stage/grub.cfg"
if [ "$old" = yes ]; then mv -T -- "$state" "$pending/previous"; fi
if [ "$action" = install ]; then mv -T -- "$pending/new" "$state"; fi
mv -fT -- "$stage/grub.cfg" "$cfg"
sync -f "$cfg"
sync -f "$defaults"
committed=yes
echo "Bootloom: $action complete."
