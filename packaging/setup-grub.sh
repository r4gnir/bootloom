#!/bin/sh
# Invoked by the gallery after verifying this file against a separate SHA-256 pin.
set -eu
umask 077
fail() { printf 'Bootloom: %s\n' "$*" >&2; exit 1; }

for tool in id stat mkdir mktemp curl sha256sum chmod ln mv cmp cp cat rm; do
    command -v "$tool" >/dev/null || fail "Missing $tool. Install it with your distribution's package manager."
done
uid=$(id -u)
[ "$uid" != 0 ] || fail "Run setup as your normal user without sudo."
case ${HOME:-} in /*) ;; *) fail "Set HOME to your absolute home directory." ;; esac

digest=bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a
url=https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh
bin=$HOME/.local/bin
lib=$HOME/.local/lib/bootloom-grub
command_path=$bin/bootloom-grub
payload=$lib/grub-v3.sh
existing=$(command -v bootloom-grub || :)
[ -z "$existing" ] || [ "$existing" = "$command_path" ] ||
    fail "Another bootloom-grub is on PATH at $existing. Resolve the conflict before setup."

# Refuse untrusted ancestors and links. No profile edits, sudo or system writes.
private=no
for dir in "$HOME" "$HOME/.local" "$bin" "$HOME/.local/lib" "$lib"; do
    [ ! -L "$dir" ] || fail "Refusing symbolic link $dir. Use the direct install option instead."
    if [ ! -e "$dir" ] && [ "$dir" != "$HOME" ]; then
        mkdir -- "$dir" || fail "Cannot create $dir. Check your permissions and free space."
    fi
    [ -d "$dir" ] && [ "$(stat -c %u -- "$dir")" = "$uid" ] ||
        fail "Expected a directory you own at $dir. Check HOME and permissions."
    mode=$(stat -c %a -- "$dir")
    if [ "$private" = no ]; then
        [ "$((0$mode & 022))" -eq 0 ] ||
            fail "Shared write access to $dir. Review permissions or use direct installation."
        # A private home or .local also protects directories below it.
        if [ "$dir" = "$HOME" ] || [ "$dir" = "$HOME/.local" ]; then
            if [ "$((0$mode & 011))" -eq 0 ]; then private=yes; fi
        fi
    fi
done

# Hard links publish complete files without replacing existing names, even in a race.
stage=$(mktemp -d "$bin/.bootloom.XXXXXXXX")
download=
trap 'rm -rf -- "$stage"; if [ -n "$download" ]; then rm -rf -- "$download"; fi' EXIT
trap 'exit 130' INT HUP TERM
download=$(mktemp -d "$lib/.bootloom.XXXXXXXX")
{
    printf '%s\n' '#!/bin/sh' 'set -eu' "digest=$digest"
    cat <<'LAUNCHER'
umask 077
fail() { printf 'Bootloom: %s\n' "$*" >&2; exit 1; }
for tool in mktemp sha256sum cp rm; do
    command -v "$tool" >/dev/null || fail "Missing $tool. Install it and retry."
done
case ${HOME:-} in /*) ;; *) fail "Set HOME to your absolute home directory." ;; esac
src=$HOME/.local/lib/bootloom-grub/grub-v3.sh
[ -f "$src" ] && [ ! -L "$src" ] || fail "Missing or unsafe $src. Inspect it and run setup again."
tmp=$(mktemp -d /tmp/bootloom-grub.XXXXXXXX) || fail "Check permissions and free space in /tmp."
trap 'rm -rf -- "$tmp"' EXIT
trap 'exit 130' INT HUP TERM
cp -- "$src" "$tmp/get.sh" || fail "Cannot read $src. Check permissions and disk space."
printf '%s  %s\n' "$digest" "$tmp/get.sh" | sha256sum -c - >/dev/null ||
    fail "Installer checksum mismatch. Preserve the suspect file, move it aside and repeat trusted setup."
/bin/sh "$tmp/get.sh" "$@"
LAUNCHER
} > "$stage/bootloom-grub"
chmod 700 "$stage/bootloom-grub"

check_existing() {
    [ ! -L "$1" ] && [ -f "$1" ] && [ "$(stat -c %u -- "$1")" = "$uid" ] &&
        [ "$(stat -c %a -- "$1")" = "$2" ] ||
        fail "Refusing to overwrite $1. Inspect it and move it aside before retrying."
}
v2_wrapper_digest=5bf52ac52e0cf06079b4aa69e545d5d3f36330574e92fd0106202b39fc2e0268
upgrade_v2=no
if [ -e "$command_path" ] || [ -L "$command_path" ]; then
    check_existing "$command_path" 700
    if cmp -s "$stage/bootloom-grub" "$command_path"; then
        :
    elif printf '%s  %s\n' "$v2_wrapper_digest" "$command_path" | sha256sum -c - >/dev/null 2>&1; then
        upgrade_v2=yes
    else
        fail "Existing $command_path differs. Inspect it and move it aside before retrying."
    fi
fi
if [ -e "$payload" ] || [ -L "$payload" ]; then
    check_existing "$payload" 600
    cp -- "$payload" "$download/get.sh"
else
    curl -qfsSL --proto =https --retry 2 --max-time 90 --max-filesize 1048576 "$url" -o "$download/get.sh" ||
        fail "Cannot download grub-v3. Check GitHub access and free space, then retry."
fi
(cd "$download" && printf '%s  get.sh\n' "$digest" | sha256sum -c - >/dev/null) ||
    fail "Installer checksum mismatch. Inspect $payload if present and repeat setup from the official gallery."
if [ ! -e "$payload" ]; then
    ln -T -- "$download/get.sh" "$payload" || fail "Cannot safely install $payload. Inspect it before retrying."
fi
if [ "$upgrade_v2" = yes ]; then
    mv -f -- "$stage/bootloom-grub" "$command_path" || fail "Cannot safely upgrade $command_path. Inspect it before retrying."
    echo "Upgraded bootloom-grub from grub-v2 to grub-v3 (kept grub-v2.sh for offline recovery)."
elif [ ! -e "$command_path" ]; then
    ln -T -- "$stage/bootloom-grub" "$command_path" || fail "Cannot safely install $command_path. Inspect it before retrying."
fi
echo "Bootloom GRUB is ready. No boot files changed."
if [ "$(command -v bootloom-grub || :)" = "$command_path" ]; then
    echo "Run bootloom-grub list to browse the themes."
else
    echo 'Use ~/.local/bin/bootloom-grub list or add ~/.local/bin to your PATH.'
    echo 'For this shell, run: export PATH="$HOME/.local/bin:$PATH"'
fi
