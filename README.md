# Bootloom

Design a **GRUB 2**, **rEFInd** or **Limine** boot menu on Linux. Try a wallpaper, adjust the type and see how the menu looks at your display resolution. Studio runs locally in your browser. You can preview, save and share a design without changing your boot files.

[Quick start](#quick-start) · [Bootloader support](#bootloader-support) · [Installation](#install-a-saved-design) · [Theme guide](docs/THEME_CREATION_GUIDE.md) · [CLI](docs/CLI.md) · [Support](#support)

## Quick start

You’ll need Linux, Python 3.9 or newer and a writable copy of this project. GRUB rendering also needs `grub-mkfont` or `grub2-mkfont` from your distribution’s GRUB tools. Bootloom uses only the Python standard library.

From the project directory, start Studio as your normal user. Leave `install.sh` for later. It runs the command that installs a theme on your bootloader.

```sh
./bootloom studio --port 8080 --no-open
```

Open **[127.0.0.1:8080](http://127.0.0.1:8080/)**. Studio listens only on this computer. Press Ctrl+C in the terminal to stop it.

1. In **Designer → Wallpaper**, drop in your own PNG, JPEG or WebP image, choose a built-in design or keep the charcoal background.
2. Open **Look** to adjust colors and transparency. On GRUB, try **Starter packs → Framed → Last Express** and choose **Icons → Text only** for a menu without OS logos. rEFInd always displays icons.
3. Choose **Save**. Studio writes `theme.conf` and opens **Review**. You can keep editing, [export the theme](#share-a-theme) or [install the saved design](#install-a-saved-design).

**Save to Themes** keeps a copy in your local library. **Apply theme** loads that appearance into Designer and keeps your boot preferences. Choose **Save** to make it your current configuration. Only a separate terminal command changes the boot menu.

Prefer the terminal? Render a preview directly from a preset.

```sh
./bootloom preview --bootloader grub --preset last-express --set icon_style=none --set resolution=720p --out preview.png
```

## Design options

The [27 built-in wallpapers](artwork/README.md) work offline. Bootloom scales the 1672 × 941 originals to your display, including 4K output. The optional wallpaper and icon browsers contact external repositories when you use them.

- Choose from [14 starter packs](docs/THEME_CREATION_GUIDE.md#starter-packs) and 16 layouts for GRUB.
- Combine [18 font families](fonts/README.md) with [27 OS icon packs](iconpacks/README.md).
- Use **Look** to adjust the transparency of the GRUB panel, rEFInd selection tile or Limine terminal. The preview shows when text contrast limits the effect.
- Adjust the frame, selection and countdown independently. The live entries come from your bootloader.

## Bootloader support

| Target | What you can style | Preview limits |
|---|---|---|
| GRUB 2 | Layouts, panels, type, highlights, icons and countdowns | Long titles can clip |
| rEFInd | Banner, icon strip, labels and selection border | Label color simulation is in beta |
| Limine | Background, terminal colors and text markers | Menu placement simulation is in beta |

The [tested configurations](docs/BOOTLOADERS.md#tested-configurations) cover six x86-64 UEFI virtual machines running Debian, Ubuntu, Fedora and Arch Linux. Physical firmware and Windows dual boot remain unverified.

Check the [Secure Boot guide](docs/BOOTLOADERS.md#secure-boot) before installation. Bootloom leaves firmware trust settings alone. It blocks Limine installation, updates and removal when Secure Boot is active or its state is unknown.

## Install a saved design

**Back up your boot files and prepare working recovery media first.** In **Review → View terminal steps**, check the detected loader and configuration. Open a second terminal in the project directory. For the default `theme.conf`, start with these checks.

```sh
./bootloom detect
./bootloom install --dry-run
```

Stop if the loader, partition or target paths are unclear. If the plan matches your system, run the installation command shown in **Review**, then `./bootloom doctor`. Resolve any failures **before rebooting**. See [installation requirements](docs/BOOTLOADERS.md#before-you-install), [updates and removal](docs/BOOTLOADERS.md#boot-settings) and [recovery after an interruption](docs/BOOTLOADERS.md#interrupted-changes).

## Share a theme

Export a `.bootloom` file to share the appearance while keeping machine-specific boot preferences local. You can inspect an import in a fresh folder before applying it.

```sh
./bootloom export build/my-design.bootloom --name "My Design" --author "Creator"
./bootloom import build/my-design.bootloom --dir build/inspected-design
```

Review the cover image, credits, licenses and included files before sharing. A bundle can contain your wallpaper, custom fonts and icons. The [theme guide](docs/THEME_CREATION_GUIDE.md) explains the archive format.

## Project

[Example configuration](theme.conf.example) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## License and trademarks

Bootloom’s original code and documentation use the [MIT license](LICENSE). The [wallpapers and thumbnails](artwork/LICENSE) use MIT terms to the extent the contributors hold rights in them. Fonts and icons retain [their own licenses and source notices](THIRD_PARTY.md).

Linux® is the registered trademark of Linus Torvalds in the U.S. and other countries. Other marks belong to their respective owners. OS names and icons identify boot entries. Their use does not imply affiliation or endorsement. Bootloom grants no trademark rights. [Report a trademark concern or request removal](THIRD_PARTY.md#report-a-trademark-concern).

## Support

If Bootloom helped you make a boot menu you enjoy, you can support development on Ko-fi.

[Support Bootloom on Ko-fi](https://ko-fi.com/V7P52AGEOO)
