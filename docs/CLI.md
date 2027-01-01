# Command reference

Run `./bootloom --help` or add `--help` to a subcommand for its options. Studio and the CLI both read `theme.conf`. A fresh checkout starts with a solid charcoal fill. Use `wallpaper = builtin:solid` in the theme section to return to it.

## Explore and render

| Command | Purpose |
|---|---|
| `./bootloom detect` | Inspect the active bootloader, firmware, and ESPs (`--json` for structured output) |
| `./bootloom studio` | Open the browser editor on loopback (`--port`, `--no-open`, `--conf`) |
| `./bootloom theme list` | Show the 30 GRUB themes with their install commands (`--github` for standalone) |
| `./bootloom theme install <slug\|url>` | Install a GRUB theme locally or from a Bootloom GitHub folder URL |
| `./bootloom init` | Create `theme.conf` (`--defaults`, `--preset <name>`, `--force`) |
| `./bootloom presets` | List the 14 starter packs |
| `./bootloom preview` | Render `preview.png` (or `--qemu` for a synthetic GRUB2 QEMU capture) |
| `./bootloom build` | Build the theme into `./build/bootloom` without installing |
| `./bootloom install` | Build and install into GRUB2, rEFInd, or Limine (`--dry-run`, `--lock`, `--allow-zero-timeout`) |
| `./bootloom recover` | Restore the GRUB setup saved by the last local install (`--dry-run` first) |
| `./bootloom apply` | Regenerate `grub.cfg` or re-apply an EFI theme |
| `./bootloom icons list\|browse\|get` | List bundled/local icon packs, browse GitHub repos, or download a pack |
| `./bootloom wallpapers list\|browse\|get` | List built-in wallpapers, browse GitHub repos, or download images |
| `./bootloom export [out]` | Package appearance, cover preview, and assets as `.bootloom` or `.zip` |
| `./bootloom import <file>` | Safely validate and extract a `.bootloom` or `.zip` theme (`--dir`, `--save`) |
| `./bootloom password` | Set or remove (`--remove`) a GRUB2 password protecting `e` and `c` |
| `./bootloom uninstall` | Remove everything added by `install` (`--dry-run` first) |
| `./bootloom doctor` | Check conflicts, mounts, fonts, `grub-script-check`, BLS kernels, and recovery state |
| `./bootloom fonts` | List the 18 included font families |

For a preview, choose a loader and a resolution. A preset supplies a starting point. Each `--set` overrides one option for this command.

```sh
./bootloom preview --bootloader grub --preset cut-paper --set resolution=720p --out preview.png
./bootloom build --bootloader grub --preset cut-paper --set resolution=720p --out build/poster
```

Use a fresh output directory. Bootloom checks its build manifest before replacing earlier output. Keep personal files in a different directory. See the [example configuration](../theme.conf.example) for layouts, colors, frames and boot settings. Header titles allow up to 14 characters (`A–Z`, `a–z`, `0–9`, spaces, and `- _ . :`). Set `timeout = keep` and `default_entry = keep` to leave your existing system boot delay and default entry unchanged (numeric `0`..`3600` or entry index/title overrides them).

For a GRUB preview, `--qemu` loads a synthetic GRUB menu. It needs GRUB rescue tools, BIOS modules, xorriso, mtools and QEMU. Run it in a disposable VM for development. This checks menu rendering without booting an installed operating system.

## Install a GRUB theme

Choose a design in the [gallery](../themes/README.md) or in **Studio → Themes → Built-in**. Check the [GRUB prerequisites and recovery instructions](BOOTLOADERS.md#before-you-install). Append `--dry-run` to any install command to inspect the plan. A GitHub dry run still downloads the files.

### From any directory

Use the [prebuilt release](https://github.com/r4gnir/bootloom/releases/tag/grub-v3) from a Linux terminal as your usual user. It requires curl, a POSIX shell, standard GNU/Linux tools including tar, gzip, awk, flock and sha256sum, and your distribution’s GRUB tools. You can install without Python, Git, GitHub CLI, `grub-mkfont` or a GitHub account.

[Set up bootloom-grub once](../themes/README.md#one-time-setup) or expand **First time? Set up bootloom-grub** in Studio. Copy the setup command and run it as your usual user. It checks the setup script and the release installer before installing the shortcut. It never asks for sudo or changes your shell configuration.

```sh
bootloom-grub list
bootloom-grub sundial --dry-run
```

If your shell cannot find the shortcut, use `~/.local/bin/bootloom-grub` or run `export PATH="$HOME/.local/bin:$PATH"` in that terminal. After reviewing the plan, install the theme.

```sh
bootloom-grub sundial
```

<details>
<summary>Install directly with curl without setup</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom sundial
```

</details>

Both methods check the SHA-256 digest of the release installer before each run. The shortcut keeps a local copy for offline checks and recovery. It chooses the largest listed resolution that fits the detected display, with a 1080p fallback if detection fails. Append `--resolution 720p`, `--resolution 1080p`, `--resolution 1440p` or `--resolution 4k` to override. Use Studio for custom sizes. Check that the firmware supports the selected mode.

The script fetches one archive from the same release, checks its SHA-256 digest against the value embedded in the launcher and verifies the files before applying them. It requests sudo to run the privileged installation shell, then shows a plan before asking for confirmation. Never grant a passwordless shell for this. A dry run may also need sudo to read protected settings. The gallery keeps your existing timeout and default entry.

Prepare independent backups and recovery media first. Run `bootloom-grub doctor` before rebooting. After a successful reboot into the expected OS, use `confirm` to release the retained snapshot. If you need to undo the change, inspect `recover --dry-run` before using `recover`. See [recovery](../packaging/README.md#recovery).

To switch designs, run the new design’s command. Use `uninstall --dry-run` to preview removal, then `uninstall` to restore the original settings and regenerate the menu.

```sh
bootloom-grub doctor
bootloom-grub uninstall --dry-run
```

<details>
<summary>Check or preview removal directly with curl</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom doctor
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom uninstall --dry-run
```

</details>

**Removing the shortcut** is separate from removing a theme. Keep the launcher through recovery and boot confirmation. To remove the shortcut afterward, remove only `~/.local/bin/bootloom-grub` and `~/.local/lib/bootloom-grub/grub-v3.sh` (plus `grub-v2.sh` if upgrading from v2 and recovery is confirmed) after checking the paths. This leaves boot files and backup data alone.

**Earlier installations** need the installer that owns the current settings. For grub-v1, read the [migration precautions](../packaging/README.md#migration) first. If you used the previous Python-based GitHub command, replace the theme name in that original command with `uninstall --dry-run`, then `uninstall`. For checkout installations use `./bootloom uninstall` from that checkout. Back up any local edits before switching.

### Troubleshooting the download

- Install missing utilities with your distribution’s package manager. The initial command needs `curl` to download the launcher.
- Check the [GRUB requirements](BOOTLOADERS.md#before-you-install). Confirm that you boot with GRUB and have a single active configuration under `/boot/grub` or `/boot/grub2`.
- For a network or checksum error, check access to GitHub release downloads and retry the complete command. Never skip verification.
- If a change was interrupted, read the [gallery recovery instructions](../packaging/README.md#recovery) before rebooting or retrying.

### Reuse the launcher

In a private directory, save a verified copy for offline checks or recovery. Inspect it before running it. Keep this version for the life of the installation.

```sh
curl -qfsSL --proto =https https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o bootloom-grub-v3.sh && echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  bootloom-grub-v3.sh" | sha256sum -c -
```

Continue only if verification reports `OK`. Run each action separately when needed.

```sh
sh bootloom-grub-v3.sh list
sh bootloom-grub-v3.sh sundial --dry-run
sh bootloom-grub-v3.sh doctor
sh bootloom-grub-v3.sh recover --dry-run
```

### From an existing Bootloom checkout

Choose **Local checkout** in Studio to copy the offline command. Run `./bootloom theme list` for offline commands or `./bootloom theme list --github` for standalone GitHub commands.

```sh
./bootloom theme install sundial
```

To download a design using the local installer, give it the official GitHub folder URL. This fetches the manifest, appearance and wallpaper. Bootloom checks the image against the local artwork catalog and uses the installed fonts and icons. Any download or validation error stops installation.

```sh
./bootloom theme install https://github.com/r4gnir/bootloom/tree/main/themes/sundial
```

Both checkout commands read the resolution and boot preferences from `theme.conf` if present. Without a configuration, Bootloom detects the display with a 1080p fallback. Use `--conf PATH` to specify a local configuration or `--resolution 4k` to request 3840 × 2160 on a supported display. Neither option writes the configuration. Run `./bootloom doctor` before rebooting.

For a custom variation, open **Edit for GRUB**, make your changes and follow **Save → Review**. The gallery command always installs the original design. You can also preview the original design at a chosen resolution from the terminal.

```sh
./bootloom preview --bootloader grub --conf themes/sundial/appearance.conf --set resolution=1080p --out preview.png
```

## Choose a wallpaper

The [117 included designs](../artwork/README.md) work offline. Run `./bootloom wallpapers list` to see their keys, titles and categories. Use the same key with `--wallpaper` or in `theme.conf`. The solid fill remains available as `builtin:solid`.

```sh
./bootloom preview --bootloader grub --wallpaper builtin:fiber-optic --set resolution=720p --out preview.png
```

## Use your own artwork

Choose a PNG for palette analysis, resizing and frosted panels. JPEG conversion can use an installed ImageMagick or FFmpeg binary. A wallpaper folder supports rotation. Check the license of every image you share.

```sh
./bootloom preview --bootloader grub --wallpaper path/to/image.png --out preview.png
```

The `browse` and `get` actions of `wallpapers` and `icons` can contact external sources. The [theme guide](THEME_CREATION_GUIDE.md) explains custom icons, theme export and import. A theme’s license covers only the rights its author can grant.

## Review boot changes

`install`, `apply` and `uninstall` accept `--dry-run` to inspect the proposed changes. `doctor` checks the detected setup. The GRUB-specific `password` command manages access to the editor and console. Never include passwords or hashes in reports.

For a completed local GRUB installation, `sudo ./bootloom recover --dry-run` checks the previous menu and theme backup. If the plan matches, `sudo ./bootloom recover` asks for confirmation and restores that setup. A successful restore consumes the backup. Each successful install replaces it. See [switching themes](BOOTLOADERS.md#switching-grub-themes-in-studio) and [recovery limits](BOOTLOADERS.md#undo-a-local-grub-installation).

Read [bootloader compatibility and recovery](BOOTLOADERS.md) before changing a live configuration.
