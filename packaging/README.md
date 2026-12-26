# Prebuilt GRUB themes

The gallery installer here uses a POSIX shell and prebuilt archives. Python runs on the **build machine** to render the designs, select automatic colors, compile the PF2 fonts and create icon and panel images. The generated launcher contains the SHA-256 checksum of every package. It fetches exactly one archive for the requested design and display size, verifies it again in a private directory before extraction and checks the individual files.

Use the commands in the [gallery](../themes/README.md) or **Studio → Themes → Built-in → GitHub**. Both point to [grub-v1](https://github.com/r4gnir/bootloom/releases/tag/grub-v1). See the [installation guide](../docs/CLI.md#from-any-directory) for options, checks and removal. The root `get.sh` and `get.py` remain available for people managing older Python installations.

## Try a local dry run

From the project directory after building the packages, use these commands.

```sh
sh build/grub-release/get.sh list
sh build/grub-release/get.sh lunar-lounge --resolution 1080p --dry-run
```

The generated script points at the local build directory. Reassemble it after moving packages. Curl can also read the local script and archive without a server.

```sh
curl -fsSL "file://$PWD/build/grub-release/get.sh" | sh -s -- lunar-lounge --dry-run
```

To evaluate the installer, use a disposable Linux system with GRUB. The target needs curl, a POSIX shell, standard GNU/Linux utilities including tar, gzip and sha256sum, and `grub-mkconfig` and `grub-script-check` or their `grub2-` equivalents. Writing system files and inspecting protected settings require administrator privileges through sudo or an existing root shell. The gallery installer does not require Git, GitHub CLI, Python or grub-mkfont. Custom rendering in Studio still uses Python.

- `--resolution auto` uses the framebuffer or the first connected DRM display. It selects a fitting size from 1280 × 720, 1920 × 1080, 2560 × 1440 and 3840 × 2160. If no size is reported, it uses 1080p. The firmware can support different modes from the desktop. Check the available modes before applying the theme.
- Override automatic sizing with `--resolution 720p`, `1080p`, `1440p` (also `2k`) or `4k`. For exact nonstandard dimensions, render a custom theme in Studio. The prebuilt split layout uses a generic Linux emblem.
- Without `--dry-run`, the installer asks for confirmation on the controlling terminal. `--yes` skips this confirmation. `doctor` verifies a managed installation. `uninstall --dry-run` previews removal. `uninstall` restores the prior defaults and regenerates the menu.
- The installer targets the single GRUB configuration under `/boot/grub` or `/boot/grub2`. Check the active bootloader yourself. It cannot prove the active EFI boot path from every firmware. It refuses mixed ownership with the earlier Bootloom installer. Use the original uninstaller before migrating, and back up settings and custom assets first. The gallery installer does not implement entry renaming, hiding, password management or Python postprocessing hooks.

## Recovery

Read the [boot guide](../docs/BOOTLOADERS.md) and prepare independent recovery media before changing a bootloader. The installer preserves the existing timeout and default entry. It checks the staged menu before replacing `grub.cfg`. Its prior defaults, installed settings, file inventory, helper and attribution notices live in `/etc/bootloom/gallery`. If managed files change, the installer stops. Save the changes and compare them with the stored copies before proceeding.

During a transaction, backups live under `/etc/bootloom/gallery-pending` and the directory recorded in its `boot-stage` file on the boot partition. If a failure or power loss leaves this marker, **do not reboot or install again**. Preserve both directories and the current files. Inspect the prior defaults, helper, theme and `grub.cfg.before` against their current versions with an administrator. Verify the restored configuration with the matching GRUB script checker. A pending directory can also mean that cleanup was interrupted after a successful change.

## Rebuild and verify

Use a Linux build host with Python 3.9+ and the GRUB font compiler. Build from the repository root. Archives stay under the ignored `build/` directory.

```sh
python3 tools/build_grub_release.py --jobs 4
python3 tools/assemble_grub_installer.py
python3 tools/test_prebuilt_grub.py --jobs 2
```

The last command needs working unprivileged user namespaces, bubblewrap, BusyBox with httpd, the util-linux `script` command and a Debian/Ubuntu-style `grub-mkconfig` and GRUB script checker. Each test serves the launcher and packages on its own private loopback network. Python orchestrates from outside. Inside, the test runs the actual curl pipeline and GRUB tools with synthetic devices, mount paths and operating-system entries. It also checks removal, switching, rollback, corrupt downloads, missing commands and the alternate GRUB2 names. Passing these checks does not certify a particular machine’s firmware or disk layout.

## Release checks

For a public build, set the same versioned release URL in `src/bootloom/github.py`, the Studio fallback in `studio.js`, and all gallery examples. Regenerate `installer/runtime.json` with `python3 tools/index_installer.py`. Assemble a separate launcher that points to the release, keeping the local launcher out of the upload.

```sh
mkdir -p build/grub-v1
python3 tools/assemble_grub_installer.py --github --output build/grub-v1/get.sh
sh -n build/grub-v1/get.sh
(cd build/grub-release && sha256sum -c SHA256SUMS)
```

Stage the 120 archives, the release launcher, checksums and [corresponding sources](../THIRD_PARTY.md#gpl-source-access) in a draft. Verify the uploaded digests before publication. Keep the release tag tied to the source used to build it.

After publication, run the public checks on a disposable Linux host with DNS and a CA bundle. This mode shares the network and mounts neither the checkout nor the local archives in the install environment. It uses the gallery commands in disposable terminals, answers the confirmation prompt and runs `doctor` after each install. The default covers every theme at all four resolutions. Use `--sizes 1080p` to test one size.

```sh
python3 tools/test_prebuilt_grub.py --github --jobs 3
```
