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

You need Python 3.9+, Git with sparse checkout support, your distribution’s GRUB tools, and [GitHub CLI](https://cli.github.com/) signed in with read access to this repository. If needed, run `gh auth login` once. Run the [installer](../get.py) as your usual user in a terminal. It asks for confirmation and uses sudo for privileged operations.

```sh
gh api repos/r4gnir/bootloom/contents/get.py -H Accept:application/vnd.github.raw+json | python3 -I - sundial
```

This runs code from the official Bootloom repository. Git fetches the latest `main` tree in a temporary directory, then downloads the installer, the chosen appearance, one wallpaper, the required fonts and any menu icons. Other themes and previews stay on GitHub. The installer checks the wallpaper against its catalog checksum, targets only GRUB and removes the temporary checkout on exit. It ignores any unrelated `theme.conf` in your current directory.

If the repository is public, you can also download the installer with curl.

```sh
curl -fsSL https://raw.githubusercontent.com/r4gnir/bootloom/main/get.py | python3 -I - sundial
```

To check the installation before rebooting, replace the theme name with `doctor`. To remove the installed theme and restore the previous configuration, replace it with `uninstall`.

```sh
gh api repos/r4gnir/bootloom/contents/get.py -H Accept:application/vnd.github.raw+json | python3 -I - doctor
```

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

To download a design using the local installer, give it the official GitHub folder URL. This fetches the manifest, appearance and wallpaper. Bootloom checks the image against the local artwork catalog and uses the installed fonts and icons. Private downloads require a signed-in GitHub CLI. Any download or validation error stops installation.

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
