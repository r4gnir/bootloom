# GRUB theme gallery

Pick a preview and copy its short command. Bootloom downloads one verified package for your screen in 720p, 1080p, 1440p or 4K. Add `--dry-run` to review the plan or `--resolution 4k` to choose a size.

## One-time setup

<details>
<summary><strong>Set up bootloom-grub</strong> · Run once as your normal user</summary>

Copy this command into a Linux terminal. It checks the setup script and [Bootloom v3 installer](https://github.com/r4gnir/bootloom/releases/tag/grub-v3) before saving the launcher in `~/.local/bin`. Setup needs no sudo and leaves boot files and shell profiles alone.

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://raw.githubusercontent.com/r4gnir/bootloom/01b8a5cc42f01b3ae3a479dac04828380dcf708b/packaging/setup-grub.sh -o "$f"; echo "16e2c20620f1d63df1de814707257f1c53cd206560b9e82c700cce25ce8ee5c9  $f" | sha256sum -c -; sh "$f" "$@"' bootloom-setup
```

Run `bootloom-grub list` to check setup. If your shell cannot find it, use `~/.local/bin/bootloom-grub` or run `export PATH="$HOME/.local/bin:$PATH"` in that terminal.

</details>

Prefer a single install? Expand **Install directly with curl** under any preview. Both methods use the same verified installer, automatic backups and rollback. You need curl, a shell, standard Linux utilities and [GRUB tools](../docs/BOOTLOADERS.md#before-you-install). No Python, Git, GitHub CLI or login is required.

Prepare recovery media and check the plan before approving changes with sudo. Use `bootloom-grub doctor` before rebooting and `bootloom-grub confirm` after booting the intended OS. [Installation options](../docs/CLI.md#from-any-directory) · [Backups and recovery](../packaging/README.md#recovery)

## Themes

Each preview shows sample entries at 1280 × 720. Bootloom samples its [3840 × 2160 wallpaper](../artwork/README.md) and adjusts colors and transparency for the menu area. Your entries, resolution and final contrast can differ.

[Aphelion](#aphelion) · [Cherry Static](#cherry-static) · [Departures](#departures) · [Dialtone](#dialtone) · [Familiar](#familiar) · [Faultline](#faultline) · [Glasshouse](#glasshouse) · [Gold Vein](#gold-vein) · [Heartwood](#heartwood) · [Ice Cube](#ice-cube) · [Keystroke](#keystroke) · [Longwave](#longwave) · [Lunar Lounge](#lunar-lounge) · [Midnight Run](#midnight-run) · [Nocturne](#nocturne) · [Orchard Line](#orchard-line) · [Pale Blue](#pale-blue) · [Pelagic](#pelagic) · [Phase Shift](#phase-shift) · [Pocket Pet](#pocket-pet) · [Porcelain](#porcelain) · [Quiet Frequency](#quiet-frequency) · [Redshift](#redshift) · [ROOT](#root) · [Sundial](#sundial) · [Sunferry](#sunferry) · [Tidal Vault](#tidal-vault) · [Undertow](#undertow) · [Whiteout](#whiteout) · [Witchlight](#witchlight)

## Aphelion

[![Aphelion GRUB menu](aphelion/preview.png)](aphelion/preview.png)

Bottom layout · solid panel · slash highlight · [Appearance](aphelion/appearance.conf)

```sh
bootloom-grub aphelion
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom aphelion
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Cherry Static

[![Cherry Static GRUB menu](cherry-static/preview.png)](cherry-static/preview.png)

Left layout · solid panel · outline highlight · [Appearance](cherry-static/appearance.conf)

```sh
bootloom-grub cherry-static
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom cherry-static
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Departures

[![Departures GRUB menu](departures/preview.png)](departures/preview.png)

Left layout · frosted panel · ticket highlight · [Appearance](departures/appearance.conf)

```sh
bootloom-grub departures
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom departures
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Dialtone

[![Dialtone GRUB menu](dialtone/preview.png)](dialtone/preview.png)

Rail layout · crt panel · cursor highlight · [Appearance](dialtone/appearance.conf)

```sh
bootloom-grub dialtone
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom dialtone
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Familiar

[![Familiar GRUB menu](familiar/preview.png)](familiar/preview.png)

Cinematic layout · shadow panel · bracket highlight · [Appearance](familiar/appearance.conf)

```sh
bootloom-grub familiar
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom familiar
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Faultline

[![Faultline GRUB menu](faultline/preview.png)](faultline/preview.png)

Blueprint layout · shadow panel · bracket highlight · [Appearance](faultline/appearance.conf)

```sh
bootloom-grub faultline
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom faultline
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Glasshouse

[![Glasshouse GRUB menu](glasshouse/preview.png)](glasshouse/preview.png)

Left layout · glass panel · gradient highlight · [Appearance](glasshouse/appearance.conf)

```sh
bootloom-grub glasshouse
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom glasshouse
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Gold Vein

[![Gold Vein GRUB menu](gold-vein/preview.png)](gold-vein/preview.png)

Showcase layout · transparent panel · relic highlight · [Appearance](gold-vein/appearance.conf)

```sh
bootloom-grub gold-vein
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom gold-vein
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Heartwood

[![Heartwood GRUB menu](heartwood/preview.png)](heartwood/preview.png)

Split layout · frosted panel · outline highlight · [Appearance](heartwood/appearance.conf)

```sh
bootloom-grub heartwood
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom heartwood
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Ice Cube

[![Ice Cube GRUB menu](ice-cube/preview.png)](ice-cube/preview.png)

Left layout · glass panel · pill highlight · [Appearance](ice-cube/appearance.conf)

```sh
bootloom-grub ice-cube
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom ice-cube
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Keystroke

[![Keystroke GRUB menu](keystroke/preview.png)](keystroke/preview.png)

Rail layout · solid panel · keycap highlight · [Appearance](keystroke/appearance.conf)

```sh
bootloom-grub keystroke
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom keystroke
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Longwave

[![Longwave GRUB menu](longwave/preview.png)](longwave/preview.png)

Dock layout · frosted panel · gradient highlight · [Appearance](longwave/appearance.conf)

```sh
bootloom-grub longwave
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom longwave
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Lunar Lounge

[![Lunar Lounge GRUB menu](lunar-lounge/preview.png)](lunar-lounge/preview.png)

Dock layout · glass panel · pill highlight · [Appearance](lunar-lounge/appearance.conf)

```sh
bootloom-grub lunar-lounge
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom lunar-lounge
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Midnight Run

[![Midnight Run GRUB menu](midnight-run/preview.png)](midnight-run/preview.png)

Right layout · crt panel · phosphor highlight · [Appearance](midnight-run/appearance.conf)

```sh
bootloom-grub midnight-run
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom midnight-run
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Nocturne

[![Nocturne GRUB menu](nocturne/preview.png)](nocturne/preview.png)

Cinematic layout · frosted panel · relic highlight · [Appearance](nocturne/appearance.conf)

```sh
bootloom-grub nocturne
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom nocturne
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Orchard Line

[![Orchard Line GRUB menu](orchard-line/preview.png)](orchard-line/preview.png)

Right layout · solid panel · ticket highlight · [Appearance](orchard-line/appearance.conf)

```sh
bootloom-grub orchard-line
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom orchard-line
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Pale Blue

[![Pale Blue GRUB menu](pale-blue/preview.png)](pale-blue/preview.png)

Clean minimal layout · transparent panel · reticle highlight · [Appearance](pale-blue/appearance.conf)

```sh
bootloom-grub pale-blue
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom pale-blue
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Pelagic

[![Pelagic GRUB menu](pelagic/preview.png)](pelagic/preview.png)

Minimal layout · solid panel · underline highlight · [Appearance](pelagic/appearance.conf)

```sh
bootloom-grub pelagic
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom pelagic
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Phase Shift

[![Phase Shift GRUB menu](phase-shift/preview.png)](phase-shift/preview.png)

Cards layout · transparent panel · keycap highlight · [Appearance](phase-shift/appearance.conf)

```sh
bootloom-grub phase-shift
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom phase-shift
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Pocket Pet

[![Pocket Pet GRUB menu](pocket-pet/preview.png)](pocket-pet/preview.png)

Left layout · frosted panel · keycap highlight · [Appearance](pocket-pet/appearance.conf)

```sh
bootloom-grub pocket-pet
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom pocket-pet
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Porcelain

[![Porcelain GRUB menu](porcelain/preview.png)](porcelain/preview.png)

Clean minimal layout · transparent panel · pill highlight · [Appearance](porcelain/appearance.conf)

```sh
bootloom-grub porcelain
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom porcelain
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Quiet Frequency

[![Quiet Frequency GRUB menu](quiet-frequency/preview.png)](quiet-frequency/preview.png)

Right layout · frosted panel · stripe highlight · [Appearance](quiet-frequency/appearance.conf)

```sh
bootloom-grub quiet-frequency
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom quiet-frequency
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Redshift

[![Redshift GRUB menu](redshift/preview.png)](redshift/preview.png)

Right layout · glass panel · reticle highlight · [Appearance](redshift/appearance.conf)

```sh
bootloom-grub redshift
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom redshift
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## ROOT

[![ROOT GRUB menu](root/preview.png)](root/preview.png)

Cinematic layout · solid panel · cursor highlight · [Appearance](root/appearance.conf)

```sh
bootloom-grub root
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom root
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Sundial

[![Sundial GRUB menu](sundial/preview.png)](sundial/preview.png)

Left layout · frosted panel · slash highlight · [Appearance](sundial/appearance.conf)

```sh
bootloom-grub sundial
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom sundial
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Sunferry

[![Sunferry GRUB menu](sunferry/preview.png)](sunferry/preview.png)

Bottom layout · glass panel · filled highlight · [Appearance](sunferry/appearance.conf)

```sh
bootloom-grub sunferry
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom sunferry
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Tidal Vault

[![Tidal Vault GRUB menu](tidal-vault/preview.png)](tidal-vault/preview.png)

Editorial layout · glass panel · pill highlight · [Appearance](tidal-vault/appearance.conf)

```sh
bootloom-grub tidal-vault
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom tidal-vault
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Undertow

[![Undertow GRUB menu](undertow/preview.png)](undertow/preview.png)

Box layout · frosted panel · glow highlight · [Appearance](undertow/appearance.conf)

```sh
bootloom-grub undertow
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom undertow
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Whiteout

[![Whiteout GRUB menu](whiteout/preview.png)](whiteout/preview.png)

Minimal layout · solid panel · stripe highlight · [Appearance](whiteout/appearance.conf)

```sh
bootloom-grub whiteout
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom whiteout
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## Witchlight

[![Witchlight GRUB menu](witchlight/preview.png)](witchlight/preview.png)

Clean minimal layout · transparent panel · glow highlight · [Appearance](witchlight/appearance.conf)

```sh
bootloom-grub witchlight
```

<details>
<summary>Install directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom witchlight
```

</details>

[First time? Set up bootloom-grub](#one-time-setup)

## How the collection works

Each folder contains the editable `appearance.conf`, palette and catalog details in `manifest.json`, and a rendered `preview.png`. The wallpaper key points to the shared artwork, so only the chosen image goes into the GRUB build. To share a single design with all its assets, use **Edit for GRUB** and export a `.bootloom` bundle from Studio.

To refresh a cover and its color swatches after editing an appearance, run `python3 tools/render_themes.py sundial` from the project root. Omit the name to rebuild all covers. This uses the GRUB font compiler and leaves boot files alone.
