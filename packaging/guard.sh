# Included in apply-grub.sh. Never source system defaults as shell input here.
check_loader() {
    evidence=no
    for info in /sys/firmware/efi/efivars/LoaderInfo-*; do
        [ -r "$info" ] || continue
        tr -d '\000' < "$info" | grep -Eiq 'grub' ||
            fail "A different EFI bootloader is active. Verify the boot target."
        evidence=yes
    done
    for current in /sys/firmware/efi/efivars/BootCurrent-*; do
        [ -r "$current" ] || continue
        number=$(od -An -j4 -N2 -tx1 "$current" | tr -d ' \n' | sed -E 's/(..)(..)/\2\1/' | tr a-f A-F)
        [ "${#number}" = 4 ] || fail "Cannot identify the active EFI entry. Check the firmware boot order."
        for entry in /sys/firmware/efi/efivars/Boot"$number"-*; do
            [ -r "$entry" ] || continue
            tr -d '\000' < "$entry" > "$work/efi"
            if grep -Eiq 'systemd-boot|gummiboot|refind|limine|zfsbootmenu|clover|opencore|bootmgfw\.efi' "$work/efi"; then
                fail "A different EFI bootloader is active. Confirm that the machine boots from GRUB."
            fi
            if grep -Eiq 'grub[^/ ]*\.efi|shim[^/ ]*\.efi' "$work/efi"; then
                evidence=yes
            elif [ "$evidence" != yes ]; then
                fail "Unrecognized active EFI entry. Verify GRUB before making changes."
            fi
        done
    done
    if [ "$evidence" = no ]; then
        for base in /boot /efi /boot/efi; do
            for other in "$base"/limine.conf "$base"/limine/limine.conf "$base"/loader/loader.conf \
                "$base"/EFI/limine/* "$base"/EFI/refind/* "$base"/EFI/systemd/systemd-boot*.efi \
                "$base"/EFI/OC/OpenCore.efi "$base"/EFI/CLOVER/CLOVER*.efi "$base"/limine-bios.sys; do
                if [ -e "$other" ]; then
                    fail "Ambiguous bootloader. Found $other alongside GRUB. Check the active firmware entry."
                fi
            done
        done
    fi
    # A separately configured /boot must actually be mounted.
    if [ -r /etc/fstab ]; then
        for mountpoint in /boot "$boot"; do
            if awk -v p="$mountpoint" '$1 !~ /^#/ && $2==p {found=1} END{exit !found}' /etc/fstab; then
                awk -v p="$mountpoint" '$2==p {found=1} END{exit !found}' /proc/mounts ||
                    fail "Missing mount $mountpoint. Mount the boot filesystem before continuing."
            fi
        done
    fi
}

check_conflicts() {
    legacy=
    for path in /etc/onepiece-grub /usr/local/sbin/onepiece-grub-patch /usr/local/bin/onepiece-grub-patch \
        /etc/kernel/postinst.d/zzz-onepiece-patch /etc/kernel/postrm.d/zzz-onepiece-patch; do
        if [ -e "$path" ] || [ -L "$path" ]; then
            legacy="${legacy:+$legacy, }$path"
        fi
    done
    if [ -d /etc/grub.d ]; then
        for script in /etc/grub.d/*; do
            [ -f "$script" ] && [ -x "$script" ] || continue
            case "$(basename "$script" | tr 'A-Z' 'a-z')" in
                *onepiece*) legacy="${legacy:+$legacy, }$script" ;;
            esac
        done
    fi
    for settings in /etc/default/grub /etc/default/grub.d/*.cfg; do
        [ -f "$settings" ] || continue
        [ -r "$settings" ] || fail "Cannot read $settings. Ask an administrator to inspect the boot settings."
        if grep -Eiq '^[[:space:]]*#[[:space:]]*(>>>|<<<)[[:space:]]*onepiece-grub\b' "$settings"; then
            legacy="${legacy:+$legacy, }$settings"
        fi
        if [ "$settings" != /etc/default/grub ] && grep -Eq '^[[:space:]]*(export[[:space:]]+)?GRUB_THEME[[:space:]]*=' "$settings"; then
            fail "$settings sets GRUB_THEME after /etc/default/grub. Resolve the override before continuing."
        fi
    done
    if [ -n "$legacy" ]; then
        fail "Legacy onepiece-grub integration detected at $legacy. Disable it with its original installer before switching."
    fi
}

check_saved_default() {
    # Match the filesystem containing grub.cfg, not unrelated parent mounts.
    mount=$(awk -v dest="$boot" '
        $2=="/" || $2==dest || index(dest,$2 "/")==1 {
            if (length($2)>=best) {best=length($2); val=$3 ":" $1}
        }
        END {print val}' /proc/mounts)
    case "$mount" in
        btrfs:*|zfs:*|f2fs:*|squashfs:*|overlay:*|*:/dev/mapper/*|*:/dev/dm-*|"")
            for settings in "$1" /etc/default/grub.d/*.cfg; do
                [ -f "$settings" ] || continue
                [ -r "$settings" ] || fail "Cannot read $settings. Ask an administrator to inspect the boot settings."
                if sed 's/#.*//g' "$settings" | tr -d "\042\047" |
                    grep -Eq '(^|[;[:space:]])(GRUB_SAVEDEFAULT=true|GRUB_DEFAULT=saved)([;[:space:]]|$)'; then
                    fail "Unsafe saved GRUB default on $mount. Disable GRUB_SAVEDEFAULT and use a fixed GRUB_DEFAULT."
                fi
            done ;;
    esac
}

# Build a conservative list of entry identities, boot commands, defaults and
# serial terminals. Any change to this list during a theme edit is unsafe.
menu_signature() (
    "$checker" "$1" || fail "GRUB rejected the menu. Check /etc/default/grub and /etc/grub.d."
    awk '
    {
        sub(/^[[:space:]]+/, "")
        if ($0 ~ /^#/ || !$0) next
        if (/^(menuentry|submenu)[[:space:]]/) {
            print "entry", $0
            in_entry=($1=="menuentry")
            tool=(tolower($0) ~ /fwsetup|firmware settings|memtest|memory test|--class tool|--class restart|--class shutdown/)
        }
        if (/^set[[:space:]]+(default|timeout|timeout_style)=/) print "setting", $0
        if (/^terminal_(input|output)[[:space:]]/ && /serial/) {
            for (i=2;i<=NF;i++) if ($i ~ /^serial/) print $1, $i
        }
        if (/^blscfg([[:space:]]|$)/) {print "bls", $0; bls=1}
        if (in_entry && /(^|[;{][[:space:]]*)(linux|linuxefi|linux16|chainloader|multiboot|multiboot2|kfreebsd|xnu_kernel|xnu_kernel64)[[:space:]]+[^;[:space:]]+/) {
            print "target", $0
            if (!tool && tolower($0) !~ /memtest|fwsetup/) os=1
        }
        if (in_entry && /^(initrd|initrd16|initrdefi)[[:space:]]/) print "initrd", $0
        if (/^}/) in_entry=0
    }
    END {if (!os && !bls) exit 1}' "$1" > "$2" ||
        fail "No boot entries found for an operating system. Check the mounted /boot and OS generators."
    if grep -q '^bls ' "$2"; then
        found=no
        for item in /boot/loader/entries/*.conf; do
            [ -s "$item" ] && [ ! -L "$item" ] || continue
            kernel=$(awk '$1=="linux" || $1=="efi" {print $2; exit}' "$item")
            case "$kernel" in ""|*..*|*memtest*) continue ;; esac
            krel="${kernel#/}"
            if [ -s "/boot/$krel" ]; then
                :
            elif [ "${krel#boot/}" != "$krel" ] && [ -s "/$krel" ]; then
                :
            else
                continue
            fi
            sha256sum "$item" >> "$2"
            found=yes
        done
        [ "$found" = yes ] || fail "No usable BLS entries. Verify /boot/loader/entries and the kernel files."
    fi
)

check_theme_menu() {
    last_theme=$(grep -E '^[[:space:]]*set[[:space:]]+theme=' "$1" | tail -n 1 || true)
    printf '%s\n' "$last_theme" | grep -Eq '/themes/bootloom/([^/[:space:]]+/)*theme\.txt' ||
        fail "Menu does not load Bootloom as the final theme. Check GRUB_THEME and /etc/grub.d."
    for act in Restart Shutdown; do
        count=$(grep -Eic "^[[:space:]]*menuentry[[:space:]]+(\"${act}\"|'${act}'|${act})[[:space:]]" "$1" || true)
        [ "$count" -le 1 ] || fail "Multiple $act entries in the generated menu. Check other generators in /etc/grub.d."
    done
    for face in main small title; do
        grep -Fq "/themes/bootloom/$face.pf2" "$1" ||
            fail "Missing $face font in the generated menu. Check /etc/grub.d/41_bootloom."
    done
}
