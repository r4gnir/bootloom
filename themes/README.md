# GRUB theme gallery

Choose a design and copy the command under its preview into a Linux terminal. The [GRUB release](https://github.com/r4gnir/bootloom/releases/tag/grub-v2) installer downloads one verified package with the wallpaper, menu, fonts and icons for your screen. It chooses 720p, 1080p, 1440p or 4K. Append `--resolution 4k` to choose a size yourself.

You need curl, a shell, standard Linux utilities and [GRUB tools](../docs/BOOTLOADERS.md#before-you-install). No Python, Git, GitHub CLI or GitHub login is required. Run as your usual user. The command verifies the installer before it runs. Check the plan carefully when prompted. System changes need sudo. Append `--dry-run` to preview changes. For checks, removal or switching from a previous installer, see the [installation guide](../docs/CLI.md#from-any-directory).

Prepare recovery media first. Run `doctor` before rebooting and `confirm` after a successful boot into your expected OS. Read the [backup and recovery guide](../packaging/README.md#recovery) before making changes.

Each preview shows sample entries at 1280 × 720. Bootloom samples its [3840 × 2160 wallpaper](../artwork/README.md) and adjusts colors and transparency for the menu area. Your entries, resolution and final contrast can differ.

[Aphelion](#aphelion) · [Cherry Static](#cherry-static) · [Departures](#departures) · [Dialtone](#dialtone) · [Familiar](#familiar) · [Faultline](#faultline) · [Glasshouse](#glasshouse) · [Gold Vein](#gold-vein) · [Heartwood](#heartwood) · [Ice Cube](#ice-cube) · [Keystroke](#keystroke) · [Longwave](#longwave) · [Lunar Lounge](#lunar-lounge) · [Midnight Run](#midnight-run) · [Nocturne](#nocturne) · [Orchard Line](#orchard-line) · [Pale Blue](#pale-blue) · [Pelagic](#pelagic) · [Phase Shift](#phase-shift) · [Pocket Pet](#pocket-pet) · [Porcelain](#porcelain) · [Quiet Frequency](#quiet-frequency) · [Redshift](#redshift) · [ROOT](#root) · [Sundial](#sundial) · [Sunferry](#sunferry) · [Tidal Vault](#tidal-vault) · [Undertow](#undertow) · [Whiteout](#whiteout) · [Witchlight](#witchlight)

## Aphelion

[![Aphelion GRUB menu](aphelion/preview.png)](aphelion/preview.png)

Bottom layout · solid panel · slash highlight · [Appearance](aphelion/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom aphelion
```

## Cherry Static

[![Cherry Static GRUB menu](cherry-static/preview.png)](cherry-static/preview.png)

Left layout · solid panel · outline highlight · [Appearance](cherry-static/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom cherry-static
```

## Departures

[![Departures GRUB menu](departures/preview.png)](departures/preview.png)

Left layout · frosted panel · ticket highlight · [Appearance](departures/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom departures
```

## Dialtone

[![Dialtone GRUB menu](dialtone/preview.png)](dialtone/preview.png)

Rail layout · crt panel · cursor highlight · [Appearance](dialtone/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom dialtone
```

## Familiar

[![Familiar GRUB menu](familiar/preview.png)](familiar/preview.png)

Cinematic layout · shadow panel · bracket highlight · [Appearance](familiar/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom familiar
```

## Faultline

[![Faultline GRUB menu](faultline/preview.png)](faultline/preview.png)

Blueprint layout · shadow panel · bracket highlight · [Appearance](faultline/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom faultline
```

## Glasshouse

[![Glasshouse GRUB menu](glasshouse/preview.png)](glasshouse/preview.png)

Left layout · glass panel · gradient highlight · [Appearance](glasshouse/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom glasshouse
```

## Gold Vein

[![Gold Vein GRUB menu](gold-vein/preview.png)](gold-vein/preview.png)

Showcase layout · transparent panel · relic highlight · [Appearance](gold-vein/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom gold-vein
```

## Heartwood

[![Heartwood GRUB menu](heartwood/preview.png)](heartwood/preview.png)

Split layout · frosted panel · outline highlight · [Appearance](heartwood/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom heartwood
```

## Ice Cube

[![Ice Cube GRUB menu](ice-cube/preview.png)](ice-cube/preview.png)

Left layout · glass panel · pill highlight · [Appearance](ice-cube/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom ice-cube
```

## Keystroke

[![Keystroke GRUB menu](keystroke/preview.png)](keystroke/preview.png)

Rail layout · solid panel · keycap highlight · [Appearance](keystroke/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom keystroke
```

## Longwave

[![Longwave GRUB menu](longwave/preview.png)](longwave/preview.png)

Dock layout · frosted panel · gradient highlight · [Appearance](longwave/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom longwave
```

## Lunar Lounge

[![Lunar Lounge GRUB menu](lunar-lounge/preview.png)](lunar-lounge/preview.png)

Dock layout · glass panel · pill highlight · [Appearance](lunar-lounge/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom lunar-lounge
```

## Midnight Run

[![Midnight Run GRUB menu](midnight-run/preview.png)](midnight-run/preview.png)

Right layout · crt panel · phosphor highlight · [Appearance](midnight-run/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom midnight-run
```

## Nocturne

[![Nocturne GRUB menu](nocturne/preview.png)](nocturne/preview.png)

Cinematic layout · frosted panel · relic highlight · [Appearance](nocturne/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom nocturne
```

## Orchard Line

[![Orchard Line GRUB menu](orchard-line/preview.png)](orchard-line/preview.png)

Right layout · solid panel · ticket highlight · [Appearance](orchard-line/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom orchard-line
```

## Pale Blue

[![Pale Blue GRUB menu](pale-blue/preview.png)](pale-blue/preview.png)

Clean minimal layout · transparent panel · reticle highlight · [Appearance](pale-blue/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom pale-blue
```

## Pelagic

[![Pelagic GRUB menu](pelagic/preview.png)](pelagic/preview.png)

Minimal layout · solid panel · underline highlight · [Appearance](pelagic/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom pelagic
```

## Phase Shift

[![Phase Shift GRUB menu](phase-shift/preview.png)](phase-shift/preview.png)

Cards layout · transparent panel · keycap highlight · [Appearance](phase-shift/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom phase-shift
```

## Pocket Pet

[![Pocket Pet GRUB menu](pocket-pet/preview.png)](pocket-pet/preview.png)

Left layout · frosted panel · keycap highlight · [Appearance](pocket-pet/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom pocket-pet
```

## Porcelain

[![Porcelain GRUB menu](porcelain/preview.png)](porcelain/preview.png)

Clean minimal layout · transparent panel · pill highlight · [Appearance](porcelain/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom porcelain
```

## Quiet Frequency

[![Quiet Frequency GRUB menu](quiet-frequency/preview.png)](quiet-frequency/preview.png)

Right layout · frosted panel · stripe highlight · [Appearance](quiet-frequency/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom quiet-frequency
```

## Redshift

[![Redshift GRUB menu](redshift/preview.png)](redshift/preview.png)

Right layout · glass panel · reticle highlight · [Appearance](redshift/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom redshift
```

## ROOT

[![ROOT GRUB menu](root/preview.png)](root/preview.png)

Cinematic layout · solid panel · cursor highlight · [Appearance](root/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom root
```

## Sundial

[![Sundial GRUB menu](sundial/preview.png)](sundial/preview.png)

Left layout · frosted panel · slash highlight · [Appearance](sundial/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom sundial
```

## Sunferry

[![Sunferry GRUB menu](sunferry/preview.png)](sunferry/preview.png)

Bottom layout · glass panel · filled highlight · [Appearance](sunferry/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom sunferry
```

## Tidal Vault

[![Tidal Vault GRUB menu](tidal-vault/preview.png)](tidal-vault/preview.png)

Editorial layout · glass panel · pill highlight · [Appearance](tidal-vault/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom tidal-vault
```

## Undertow

[![Undertow GRUB menu](undertow/preview.png)](undertow/preview.png)

Box layout · frosted panel · glow highlight · [Appearance](undertow/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom undertow
```

## Whiteout

[![Whiteout GRUB menu](whiteout/preview.png)](whiteout/preview.png)

Minimal layout · solid panel · stripe highlight · [Appearance](whiteout/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom whiteout
```

## Witchlight

[![Witchlight GRUB menu](witchlight/preview.png)](witchlight/preview.png)

Clean minimal layout · transparent panel · glow highlight · [Appearance](witchlight/appearance.conf)

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v2/get.sh -o "$f"; echo "84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b  $f" | sha256sum -c -; sh "$f" "$@"' bootloom witchlight
```

## How the collection works

Each folder contains the editable `appearance.conf`, palette and catalog details in `manifest.json`, and a rendered `preview.png`. The wallpaper key points to the shared artwork, so only the chosen image goes into the GRUB build. To share a single design with all its assets, use **Edit for GRUB** and export a `.bootloom` bundle from Studio.

To refresh a cover and its color swatches after editing an appearance, run `python3 tools/render_themes.py sundial` from the project root. Omit the name to rebuild all covers. This uses the GRUB font compiler and leaves boot files alone.
