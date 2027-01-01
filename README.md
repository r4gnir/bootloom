<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/bootloom-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/brand/bootloom-logo-light.svg">
    <img src="docs/brand/bootloom-logo-light.svg" alt="Bootloom" width="240">
  </picture>
</h1>

<p align="center">
  <strong>Design your Linux boot menu for GRUB 2, rEFInd or Limine.</strong><br>
  Preview, save and share themes in your browser without changing your boot files.
</p>

<p align="center">
  <img alt="Linux" src="https://img.shields.io/badge/Linux-202020?logo=linux&amp;logoColor=FFCE54">
  <img alt="Python 3.9 or newer" src="https://img.shields.io/badge/Python-3.9%2B-C4FF45?labelColor=202020&amp;logo=python&amp;logoColor=75BFFF">
  <img alt="HTML5" src="https://img.shields.io/badge/HTML5-202020?logo=html5&amp;logoColor=FF815B">
  <img alt="CSS" src="https://img.shields.io/badge/CSS-202020?logo=css&amp;logoColor=C9A6FF">
  <img alt="JavaScript" src="https://img.shields.io/badge/JavaScript-202020?logo=javascript&amp;logoColor=F7DF1E">
</p>

<p align="center">
  <a href="themes/README.md">GRUB themes</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#design-options">Designs</a> ·
  <a href="#bootloader-support">Bootloaders</a> ·
  <a href="#install-a-saved-design">Installation</a> ·
  <a href="docs/THEME_CREATION_GUIDE.md">Theme guide</a> ·
  <a href="docs/CLI.md">CLI</a> ·
  <a href="#support">Support</a>
</p>

## Quick start

On Linux you can install a prebuilt GRUB theme directly from GitHub or use Studio to design your own.

### Pick a GRUB theme

<p align="center">
  <a href="themes/sundial/preview.png"><img src="themes/sundial/preview.png" width="32%" alt="Sundial with a print-style sidebar"></a>
  <a href="themes/lunar-lounge/preview.png"><img src="themes/lunar-lounge/preview.png" width="32%" alt="Lunar Lounge with a glass dock"></a>
  <a href="themes/faultline/preview.png"><img src="themes/faultline/preview.png" width="32%" alt="Faultline with a survey grid and brackets"></a>
  <br>
  <sub>Sundial · Lunar Lounge · Faultline</sub>
</p>

[Browse all 30 GRUB themes](themes/README.md) and copy the command under any preview. Each design uses a different 4K wallpaper, automatic colors and a menu styled for the picture. You can also use **Studio → Themes → Built-in → Copy command**.

[Set up bootloom-grub once](themes/README.md#one-time-setup) as your usual user. Then install Lunar Lounge from any directory. You need curl, a shell, standard Linux utilities, [GRUB tools](docs/BOOTLOADERS.md#before-you-install) and administrator access. The gallery works without Python, Git, GitHub CLI or a GitHub account.

```sh
bootloom-grub lunar-lounge
```

<details>
<summary>Install directly with curl without setup</summary>

```sh
sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v "$t" >/dev/null || { echo "Install $t and retry" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap "rm -f $f" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o "$f"; echo "bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f" | sha256sum -c -; sh "$f" "$@"' bootloom lunar-lounge
```

</details>

The command verifies the [release installer](packaging/README.md) before running it. It downloads one verified package for your screen, displays the plan and asks for confirmation. Keep recovery media handy. Bootloom retains a backup until you confirm a successful reboot. Append `--dry-run` to inspect the plan or `--resolution 4k` to choose a size. Use this same installer for [checks and removal](docs/CLI.md#from-any-directory).

Already have a checkout? Use `./bootloom theme install lunar-lounge` offline or [download the theme by URL](docs/CLI.md#install-a-grub-theme). The [CLI guide](docs/CLI.md#install-a-grub-theme) also covers the reusable `bootloom` command, post-install checks and removal.

### Design your own

Studio and the local CLI require Python 3.9+ and use the standard library. GRUB previews need `grub-mkfont` or `grub2-mkfont`. Start Studio as your usual user from a writable checkout.

```sh
./bootloom studio --port 8080 --no-open
```

Open **[127.0.0.1:8080](http://127.0.0.1:8080/)**. Studio listens only on this computer. Press <kbd>Ctrl</kbd> + <kbd>C</kbd> in the terminal to stop it.

1. **Pick a background.** In **Studio → Wallpaper**, drop in a PNG, JPEG or WebP image, choose a built-in wallpaper or keep the charcoal background.
2. **Style the menu.** Open **Look** to adjust colors and transparency. For a GRUB departure board, try **Starter packs → Framed → Last Express**.
3. **Save and review.** Studio writes `theme.conf` and opens **Review**. Keep editing, [export the theme](#share-a-theme) or [install the saved design](#install-a-saved-design).

> [!NOTE]
> **Save to Themes** keeps a copy in your library. **Apply theme** loads its appearance into Studio and keeps your boot preferences. Choose **Save** to update your local configuration. Installing a theme requires a separate terminal command.

<details>
<summary><strong>Prefer the terminal?</strong> Render a preview from a preset</summary>

```sh
./bootloom preview --bootloader grub --preset last-express --set icon_style=none --set resolution=720p --out preview.png
```

</details>

## Design options

<p align="center">
  <a href="artwork/after-hours.png"><img src="artwork/thumbs/after-hours.png" width="32%" alt="After Hours — a neon laundromat on a rainy street"></a>
  <a href="artwork/solar-loom.png"><img src="artwork/thumbs/solar-loom.png" width="32%" alt="Solar Loom — a striped amber sunset"></a>
  <a href="artwork/fiber-optic.png"><img src="artwork/thumbs/fiber-optic.png" width="32%" alt="Fiber Optic — a black cat chasing a spark on a rooftop"></a>
  <br>
  <sub>After Hours · Solar Loom · Fiber Optic &nbsp; / &nbsp; <a href="artwork/README.md">Explore the wallpaper collection</a></sub>
</p>

All **117 wallpapers** work offline. In **Studio → Wallpaper**, filter by category to explore 90 new 4K backgrounds or choose **Bootloom Originals** for the first 27 designs. The optional wallpaper and icon browsers contact external repositories when you use them.

- Choose from [14 starter packs](docs/THEME_CREATION_GUIDE.md#starter-packs) and 16 layouts for GRUB.
- Combine [18 font families](fonts/README.md) with [27 OS icon packs](iconpacks/README.md). GRUB also offers **Icons → Text only**. rEFInd always displays icons.
- Use **Look** to adjust the transparency of the GRUB panel, rEFInd selection tile or Limine terminal. The preview shows when text contrast limits the effect.
- Header titles accept up to 14 safe characters (`A–Z`, `a–z`, `0–9`, spaces, and `- _ . :`). Use `timeout = keep` and `default_entry = keep` (the Studio **Keep current** defaults) to leave your system boot delay and default entry unchanged.
- Open **Studio → Help** for step-by-step apply guides, a searchable command reference, and live read-only diagnostics.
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

> [!IMPORTANT]
> Back up your boot files and prepare working recovery media first. The `install.sh` script installs a theme on your bootloader. You can use Studio without running it.

In **Review → View terminal steps**, check the detected loader and configuration. Open a second terminal in the project directory. For the default `theme.conf`, start with these checks.

```sh
./bootloom detect
./bootloom install --dry-run
```

Stop if the loader, partition or target paths are unclear. If the plan matches your system, run the installation command shown in **Review**, then `./bootloom doctor`. Resolve any failures **before rebooting**.

For GRUB, Review flags conflicting theme installers and settings. Saving still works when installation is blocked. A successful local installation keeps **one recovery point** for the previous menu, settings and Bootloom theme. To [undo that installation](docs/BOOTLOADERS.md#undo-a-local-grub-installation), start with `sudo ./bootloom recover --dry-run`. If the verified plan matches the setup you want, run `sudo ./bootloom recover` and confirm.

[Installation requirements](docs/BOOTLOADERS.md#before-you-install) · [Updates and removal](docs/BOOTLOADERS.md#boot-settings) · [Recovery after an interruption](docs/BOOTLOADERS.md#interrupted-changes)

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

<p align="center">
  If you enjoy using Bootloom, you can support its development.
</p>

<p align="center">
  <a href="https://ko-fi.com/V7P52AGEOO"><img src="https://ko-fi.com/img/githubbutton_sm.svg" height="34" alt="Support Bootloom on Ko-fi"></a>
  &nbsp;
  <a href="https://github.com/sponsors/r4gnir"><img src="https://img.shields.io/badge/Sponsor_on_GitHub-24292F?style=for-the-badge&amp;logo=githubsponsors&amp;logoColor=FF80B5" height="34" alt="Sponsor r4gnir on GitHub"></a>
</p>
