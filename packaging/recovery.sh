# All snapshot paths are fixed by this installer. Never execute recovery data.
inventory() (
    cd "$1" || exit 1
    find . ! -type d ! -type f -print > "$work/special" || exit 1
    [ ! -s "$work/special" ] || fail "Unexpected links or devices. Preserve the managed files and check ownership."
    find . -type f -exec sha256sum {} + > "$work/files" || exit 1
    find . -printf '%y %m %U %G %p\n' >> "$work/files" || exit 1
    sort "$work/files"
)

verify_snapshot() (
    dir=$1
    [ -d "$dir/data" ] && [ ! -L "$dir/data" ] && [ -f "$dir/inventory" ] && [ ! -L "$dir/inventory" ] ||
        fail "Incomplete recovery snapshot in $dir. Preserve it and use independent recovery media."
    inventory "$dir/data" > "$work/snapshot" || exit 1
    cmp -s "$work/snapshot" "$dir/inventory" ||
        fail "Recovery checksum mismatch in $dir. Do not reboot. Preserve the files for manual recovery."
    [ "$(cat "$dir/data/boot")" = "$boot" ] && [ -s "$dir/data/defaults" ] &&
        [ -s "$dir/data/grub.cfg" ] || fail "Recovery data does not match this boot path. Check /boot."
    menu_signature "$dir/data/grub.cfg" "$work/restore-signature" || exit 1
)

make_snapshot() {
    txn=$(mktemp -d "$control/.saving.XXXXXXXX")
    saved=$txn/data
    mkdir "$saved"
    printf '%s\n' "$boot" > "$saved/boot"
    cp -p -- "$defaults" "$saved/defaults"
    cp -p -- "$cfg" "$saved/grub.cfg"
    if [ "$old" = yes ]; then
        cp -a -- "$helper" "$saved/helper"
        cp -a -- "$dest" "$saved/theme"
        cp -a -- "$state" "$saved/state"
    fi
    if [ -f "$awaiting" ]; then cp -p "$awaiting" "$saved/awaiting"; fi
    inventory "$saved" > "$txn/inventory"
    verify_snapshot "$txn"
    # A crash before this rename cannot leave a partially built journal.
    sync -f "$txn"
    mv -T "$txn" "$pending"
    txn=
    sync -f "$control"
    sync -f "$boot"
}

# Restore from copies. Keep the verified snapshot intact until every rename
# and flush succeeds, including on repeated recovery after a power loss.
restore_snapshot() (
    data=$1/data
    verify_snapshot "$1" || exit 1
    restore_etc=$(mktemp -d "$control/.restoring.XXXXXXXX") || exit 1
    restore_boot=$(mktemp -d "$boot/.restoring.XXXXXXXX") || exit 1
    trap 'rm -rf -- "$restore_etc" "$restore_boot"' EXIT
    cp -p "$data/defaults" "$restore_etc/defaults" || exit 1
    cp -p "$data/grub.cfg" "$restore_boot/grub.cfg" || exit 1
    if [ -d "$data/state" ]; then
        cp -a "$data/state" "$restore_etc/state" || exit 1
        cp -a "$data/helper" "$restore_etc/helper" || exit 1
        cp -a "$data/theme" "$restore_boot/theme" || exit 1
        mkdir -p "$boot/themes" || exit 1
    fi
    sync -f "$restore_boot" && sync -f "$restore_etc" || exit 1
    if [ -e "$dest" ]; then mv -T "$dest" "$restore_boot/old-theme" || exit 1; fi
    if [ -e "$state" ]; then mv -T "$state" "$restore_etc/old-state" || exit 1; fi
    if [ -d "$data/state" ]; then
        mv -T "$restore_boot/theme" "$dest" || exit 1
        mv -T "$restore_etc/state" "$state" || exit 1
        mv -fT "$restore_etc/helper" "$helper" || exit 1
    else
        rm -f -- "$helper" || exit 1
    fi
    mv -fT "$restore_etc/defaults" "$defaults" || exit 1
    mv -fT "$restore_boot/grub.cfg" "$cfg" || exit 1
    if [ -f "$data/awaiting" ]; then
        cp -p "$data/awaiting" "$awaiting" || exit 1
    else
        rm -f -- "$awaiting" || exit 1
    fi
    cmp -s "$data/defaults" "$defaults" && cmp -s "$data/grub.cfg" "$cfg" || exit 1
    sync -f "$cfg" && sync -f "$defaults" && sync -f "$control"
)

retire() {
    # A partially removed directory must never be treated as a valid journal.
    retired=$(mktemp -d "$control/.retired.XXXXXXXX") || return 1
    mv -T "$1" "$retired/snapshot" && sync -f "$control" && rm -rf -- "$retired"
}

cleanup() {
    status=$?
    trap - EXIT HUP INT TERM
    if [ "$editing" = yes ] && [ -d "$pending" ]; then
        echo "Bootloom: reverting the incomplete change." >&2
        if ! restore_snapshot "$pending" || ! retire "$pending"; then
            echo "Bootloom: rollback incomplete. Do not reboot. Preserve $pending and $stage. Review recover --dry-run." >&2
            exit 1
        fi
    fi
    if [ "$status" != 0 ]; then
        echo "Bootloom: stopped. Check the error above, permissions and free space before retrying." >&2
    fi
    rm -rf -- "$work"
    if [ -n "$stage" ]; then rm -rf -- "$stage"; fi
    if [ -n "$txn" ]; then rm -rf -- "$txn"; fi
    exit "$status"
}
