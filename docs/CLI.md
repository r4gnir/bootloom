# Command reference

Run `./bootloom --help` or add `--help` to a subcommand for its options. Studio and the CLI both read `theme.conf`. A fresh checkout starts with a solid charcoal fill. Use `wallpaper = builtin:solid` in the theme section to return to it.

## Explore and render

| Command | Purpose |
|---|---|
| `./bootloom studio` | Open the browser editor on loopback |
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

## Choose a wallpaper

The [27 included designs](../artwork/README.md) work offline. Use the same key with `--wallpaper` or in `theme.conf`. The solid fill remains available as `builtin:solid`.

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
