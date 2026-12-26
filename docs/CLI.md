# Command reference

Run `./bootloom --help` or add `--help` to a subcommand for its options. Studio and the CLI both read `theme.conf`. A fresh checkout starts with a solid charcoal fill. Use `wallpaper = builtin:solid` in the theme section to return to it.

## Explore and render

| Command | Purpose |
|---|---|
| `./bootloom studio` | Open the browser editor on loopback |
| `./bootloom theme list` | Show the 30 GRUB themes with their install commands |
| `./bootloom presets` | List the 14 starter packs |
| `./bootloom init --defaults` | Create an initial configuration in a fresh project directory |
| `./bootloom fonts` | List the included font families |
| `./bootloom icons list` | List bundled and local icon packs and optional online sources |
| `./bootloom wallpapers list` | List built-in wallpaper keys and optional online sources |
| `./bootloom detect` | Inspect the active loader and EFI environment |

For a preview, choose a loader and a resolution. A preset supplies a starting point. Each `--set` overrides one option for this command.

```sh
./bootloom preview --bootloader grub --preset cut-paper --set resolution=720p --out preview.png
./bootloom build --bootloader grub --preset cut-paper --set resolution=720p --out build/poster
```

Use a fresh output directory. Bootloom checks its build manifest before replacing earlier output. Keep personal files in a different directory. See the [example configuration](../theme.conf.example) for layouts, colors, frames and boot settings.

For a GRUB preview, `--qemu` loads a synthetic GRUB menu. It needs GRUB rescue tools, BIOS modules, xorriso, mtools and QEMU. Run it in a disposable VM for development. This checks menu rendering without booting an installed operating system.

## Install a GRUB theme

Choose a design in the [gallery](../themes/README.md) or in **Studio → Themes → Built-in**. Check the [GRUB prerequisites and recovery instructions](BOOTLOADERS.md#before-you-install). Append `--dry-run` to any install command to inspect the plan. A GitHub dry run still downloads the files.

### From any directory

You need curl, Python 3.9+ and your distribution’s GRUB tools. You don’t need Git, GitHub CLI or a GitHub account. Run the [launcher](../get.sh) as your usual user in a terminal. It asks for confirmation and uses sudo for privileged operations.

```sh
curl -fsSL https://raw.githubusercontent.com/r4gnir/bootloom/main/get.sh | sh -s -- sundial
```

This runs code from the official Bootloom repository. The [Python installer](../get.py) reads small lists of files and SHA-256 checksums from GitHub. It downloads the installer modules, the chosen appearance, one wallpaper, the required font faces and any menu icons directly over HTTPS. It verifies the files in a temporary directory and removes them when it exits. It never clones a repository or downloads other themes or previews. It ignores unrelated `theme.conf` files in your current directory.

To check the installation before rebooting, replace the theme name with `doctor`. To remove the installed theme and restore the previous configuration, replace it with `uninstall`.

```sh
curl -fsSL https://raw.githubusercontent.com/r4gnir/bootloom/main/get.sh | sh -s -- doctor
```

### Troubleshooting the download

- **Missing curl** — Install `curl` with your package manager first. Without curl your shell cannot download the launcher.
- **Missing or outdated Python** — Check `python3 --version`. The launcher prints installation examples when Python 3.9+ is unavailable.
- **Missing GRUB utilities** — Check the [GRUB requirements](BOOTLOADERS.md#before-you-install) and install your distribution’s tools. Confirm that you actually boot with GRUB.
- **Network or checksum error** — Check access to `raw.githubusercontent.com`. Retry after a few minutes if GitHub is caching files from different updates. Never skip verification.
- **Interrupted system changes** — Read the [recovery steps](BOOTLOADERS.md#interrupted-changes) before rebooting or retrying.

### Reuse the short command

To keep the launcher, save [get.py](../get.py) as `bootloom` in a directory on your PATH and make it executable. Choose an unused filename if you already have a Bootloom installation. This launcher supports the following commands and fetches the files it needs for each run.

```sh
bootloom theme install sundial
bootloom theme install https://github.com/r4gnir/bootloom/tree/main/themes/sundial
bootloom doctor
bootloom uninstall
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

Read [bootloader compatibility and recovery](BOOTLOADERS.md) before changing a live configuration.
