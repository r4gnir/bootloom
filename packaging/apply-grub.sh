# This part runs after the package has been downloaded and hashed.
set -eu
umask 077
LC_ALL=C
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL PATH
unset TAR_OPTIONS GZIP
action=$1 dry=$2 slug=$3 mode=$4 package=$5 checksum=$6 yes=$7
fail() { printf 'Bootloom: %s\n' "$*" >&2; exit 1; }
approve() {
    if [ "$dry" = yes ]; then echo "Dry run complete. No boot files changed."; exit 0; fi
    if [ "$yes" = no ]; then
        printf 'Bootloom will %s. Continue? [y/N] ' "$action" >&2
        if ! read -r reply 2>/dev/null </dev/tty; then
            fail "Confirmation needs a terminal. Use --dry-run to inspect changes."
        fi
        case "$reply" in y|Y|yes|YES) ;; *) echo "Cancelled."; exit 1 ;; esac
    fi
}

@GUARD@
@RECOVERY@

defaults=/etc/default/grub
helper=/etc/grub.d/41_bootloom
control=/etc/bootloom
state=$control/gallery
pending=$control/gallery-pending
backup=$control/gallery-backup
awaiting=$control/gallery-awaiting
boot=
for name in grub grub2; do
    [ -f "/boot/$name/grub.cfg" ] || continue
    [ -z "$boot" ] || fail "Found both GRUB configurations. Confirm which one boots before installing."
    boot=/boot/$name
done
if [ "$action" = recover ] && [ -z "$boot" ]; then
    # A missing active file must not prevent restoring a verified copy.
    record=$backup/data/boot
    if [ -e "$pending" ]; then record=$pending/data/boot; fi
    if [ -f "$record" ] && [ ! -L "$record" ]; then
        case "$(cat "$record")" in
            /boot/grub) boot=/boot/grub ;;
            /boot/grub2) boot=/boot/grub2 ;;
        esac
        [ -d "$boot" ] || fail "Missing recovery target. Check the mounted boot filesystem."
    fi
fi
[ -n "$boot" ] || fail "No usable GRUB configuration. Check the active bootloader and mount /boot."
cfg=$boot/grub.cfg
dest=$boot/themes/bootloom
for path in /boot "$boot" "$cfg" "$boot/themes" "$dest" /etc /etc/default "$defaults" \
    /etc/grub.d "$helper" "$control" "$state" "$pending" "$backup" "$awaiting"; do
    [ ! -L "$path" ] || fail "Refusing symbolic link $path. Check the boot paths."
done
[ -d /etc/grub.d ] || fail "Missing /etc/grub.d. Install your distribution's GRUB utilities."
if [ -e "$control" ]; then
    [ -d "$control" ] && [ -x "$control" ] && [ "$(stat -c %u "$control")" = 0 ] &&
        [ -z "$(find "$control" -maxdepth 0 -perm /022 -print)" ] ||
        fail "Check $control ownership. Only root should have write access."
fi
for file in "$cfg" "$defaults" "$helper" "$awaiting"; do
    [ ! -e "$file" ] || [ -f "$file" ] || fail "Expected a regular file at $file. Inspect the system before retrying."
done
[ ! -e "$control/recovery.json" ] || fail "An earlier installer needs recovery. Preserve $control before rebooting."
for path in "$control/install.json" "$control/patch.json" /etc/grub.d/01_bootloom_password; do
    [ ! -e "$path" ] || fail "An existing Bootloom installation owns $path. Use its original installer to remove it first."
done
if [ -e /etc/NIXOS ] || grep -q '^ID=.*nixos' /etc/os-release 2>/dev/null; then
    fail "NixOS manages GRUB declaratively. Configure its theme in configuration.nix."
fi
checker=$(command -v grub-script-check || command -v grub2-script-check) || fail "Install the GRUB script checker."
work=$(mktemp -d /tmp/bootloom-verify.XXXXXXXX) || fail "Check writable space in /tmp."
stage=
txn=
editing=no
old=no
trap cleanup EXIT
trap 'exit 130' INT HUP TERM
check_loader
# Serialize inspection and modification without creating files on dry runs.
exec 9</etc/grub.d
flock -n 9 || fail "Another Bootloom operation is active. Wait for it to finish."
if [ -e "$pending" ] && [ "$action" != recover ]; then
    fail "An interrupted change needs attention. Do not reboot. Preserve $pending and review recover --dry-run."
fi
if [ "$action" = recover ]; then
    source=$backup
    if [ -e "$pending" ]; then source=$pending; fi
    [ -d "$source" ] || fail "No recovery snapshot. Check /boot and the mounted system root."
    verify_snapshot "$source"
    echo "Restore $defaults, $helper, $dest, $state and $cfg from $source."
    echo "This replaces changes since the snapshot. Save local edits first. No menu regeneration."
    approve
    restore_snapshot "$source" || fail "Recovery incomplete. Do not reboot. Preserve $source and retry after checking storage."
    retire "$source"
    echo "Bootloom: recovery complete. Inspect your boot entries before rebooting."
    exit 0
fi
[ -s "$defaults" ] || fail "Missing or empty $defaults. Check your GRUB installation."
if [ -e "$backup" ]; then verify_snapshot "$backup"; fi
if [ -e "$awaiting" ] && [ ! -d "$backup" ]; then fail "Recovery snapshot missing. Restore the backup before making changes."; fi
if [ -d "$state" ]; then
    old=yes
    [ -f "$state/verified" ] && [ ! -L "$state/verified" ] || fail "Missing v2 checksums. For v1, back up your settings and follow the migration guide."
    for record in original current helper files selection boot; do
        [ -f "$state/$record" ] && [ -s "$state/$record" ] && [ ! -L "$state/$record" ] ||
            fail "Missing or invalid $record in $state. Inspect recovery backups."
    done
    (cd "$state" && sha256sum original current helper files selection boot) > "$work/records"
    cmp -s "$work/records" "$state/verified" || fail "Saved settings or backup changed. Preserve $state and review recover --dry-run."
    [ "$(cat "$state/boot")" = "$boot" ] || fail "The active GRUB path changed. Check your /boot mount."
    cmp -s "$defaults" "$state/current" || fail "$defaults was edited. Compare it with $state/current and preserve your changes before continuing."
    cmp -s "$helper" "$state/helper" && [ -x "$helper" ] || fail "The Bootloom GRUB helper changed. Preserve it before continuing."
    inventory "$dest" > "$work/current"
    cmp -s "$work/current" "$state/files" || fail "Installed theme files changed. Preserve local edits before continuing."
    original=$state/original
else
    [ ! -e "$dest" ] && [ ! -e "$helper" ] && [ ! -e "$state" ] ||
        fail "Untracked Bootloom files already exist. Preserve them or use the original uninstaller."
    if grep -Eq '>>> bootloom|<<< bootloom' "$defaults"; then
        fail "Found earlier Bootloom settings. Use the original installer to remove them."
    fi
    [ "$action" = install ] || [ "$action" = confirm ] ||
        fail "No prebuilt Bootloom theme is installed. Check the active /boot and original installer."
    original=$defaults
fi
check_conflicts
check_saved_default "$original"
menu_signature "$cfg" "$work/before"
if [ "$old" = yes ]; then check_theme_menu "$cfg"; fi
if [ "$action" = doctor ]; then
    [ -s "$dest/theme.txt" ] || fail "Missing or empty $dest/theme.txt."
    last_widget=$(grep -E '^\+[[:space:]]+[A-Za-z0-9_]+' "$dest/theme.txt" | tail -n 1 | awk '{print $2}' || true)
    [ "$last_widget" = "image" ] || fail "panel.png is not listed last in $dest/theme.txt."
    for face in main small title; do
        [ -s "$dest/$face.pf2" ] || fail "Missing or empty font $dest/$face.pf2."
    done
    grep -Fq "GRUB_THEME=\"$dest/theme.txt\"" "$defaults" ||
        fail "$defaults does not contain GRUB_THEME=\"$dest/theme.txt\"."
    echo "Verified $(cat "$state/selection") in $dest."
    if [ -d "$backup" ]; then echo "Recovery snapshot retained. Run confirm only after successfully rebooting."; fi
    exit 0
fi
boot_id=$(cat /proc/sys/kernel/random/boot_id) || fail "Cannot read the Linux boot ID. Mount /proc."
[ -n "$boot_id" ] || fail "No boot ID. Check /proc."
if [ "$action" = confirm ]; then
    [ -d "$backup" ] && [ -f "$awaiting" ] || fail "No unconfirmed installation. Check the active /boot."
    [ "$boot_id" != "$(cat "$awaiting")" ] || fail "Confirm only after a successful reboot into the expected OS."
    echo "Confirm you booted the expected OS with this menu. This removes the recovery snapshot at $backup."
    approve
    rm -f -- "$awaiting"
    retire "$backup"
    echo "Bootloom: boot confirmed."
    exit 0
fi
generator=$(command -v grub-mkconfig || command -v grub2-mkconfig) || fail "Install the GRUB configuration generator."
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
echo "Plan: $action at $dest. Update $defaults and $helper. Preserve the existing boot entries, default and serial terminals."
echo "Journal: $pending. Retain pre-change defaults, helper, theme and complete menu at $backup until confirm."
echo "Generate: $generator -o $boot/.bootloom.XXXXXXXX/grub.cfg"
echo "Check: $checker on the staged menu. Compare boot targets before replacing $cfg."
echo "Keep independent recovery media. Use recover --dry-run to inspect a saved snapshot."
approve
mkdir -p "$control"
stage=$(mktemp -d "$boot/.bootloom.XXXXXXXX")
make_snapshot
saved=$pending/data
cp -p -- "$original" "$pending/new-defaults"
if [ "$action" = install ]; then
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
GRUB_THEME="$boot/themes/bootloom/theme.txt"
GRUB_GFXMODE="$mode,auto"
SETTINGS
    cat >> "$pending/new-defaults" <<'TERMINALS'
if [ -n "${GRUB_TERMINAL:-}" ]; then
    GRUB_TERMINAL_INPUT="$GRUB_TERMINAL"
    GRUB_TERMINAL_OUTPUT="$GRUB_TERMINAL"
    unset GRUB_TERMINAL
fi
case " ${GRUB_TERMINAL_OUTPUT:-} " in
    *" serial "*) GRUB_TERMINAL_OUTPUT="serial gfxterm" ;;
    *) GRUB_TERMINAL_OUTPUT="gfxterm" ;;
esac
# <<< bootloom <<<
TERMINALS
    cp -p -- "$pending/new-defaults" "$pending/new/current"
    (cd "$pending/new" && sha256sum original current helper files selection boot > verified)
    cp -- "$pending/new/helper" "$pending/new-helper"
    chmod 755 "$pending/new-helper"
fi
cmp -s "$defaults" "$saved/defaults" && cmp -s "$cfg" "$saved/grub.cfg" ||
    fail "GRUB files changed during preparation. Inspect and retry."
editing=yes
if [ "$old" = yes ]; then mv -T -- "$dest" "$stage/previous"; fi
if [ "$action" = install ]; then
    if [ ! -d "$boot/themes" ]; then mkdir -m 755 -- "$boot/themes"; fi
    mv -T -- "$stage/new" "$dest"
    mv -fT -- "$pending/new-helper" "$helper"
else
    rm -f -- "$helper"
fi
mv -fT -- "$pending/new-defaults" "$defaults"
"$generator" -o "$stage/grub.cfg" || fail "GRUB menu generation failed. Check the generator output above."
menu_signature "$stage/grub.cfg" "$work/after"
if ! cmp -s "$work/before" "$work/after"; then
    if command -v diff >/dev/null 2>&1; then
        diff -u "$work/before" "$work/after" >&2 || true
    fi
    fail "Boot entries, default or serial terminals changed. Check your GRUB generators before retrying."
fi
if [ "$action" = install ]; then check_theme_menu "$stage/grub.cfg"; fi
chmod --reference="$cfg" "$stage/grub.cfg"
cmp -s "$cfg" "$saved/grub.cfg" || fail "The active menu changed during generation. Check for a concurrent update."
if [ "$old" = yes ]; then mv -T -- "$state" "$pending/previous"; fi
if [ "$action" = install ]; then mv -T -- "$pending/new" "$state"; fi
printf '%s\n' "$boot_id" > "$pending/boot-id"
mv -fT "$pending/boot-id" "$awaiting"
mv -fT -- "$stage/grub.cfg" "$cfg"
sync -f "$cfg"
sync -f "$defaults"
sync -f "$control"
if [ -d "$backup" ]; then
    retire "$pending"
else
    mv -T "$pending" "$backup"
    sync -f "$control"
fi
editing=no
echo "Bootloom: $action complete."
echo "Inspect the boot menu and run doctor before rebooting. After a successful boot run confirm. To undo, review recover --dry-run."
