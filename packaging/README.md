# Prebuilt GRUB themes

[Choose a theme](../themes/README.md) or open **Studio → Themes → Built-in**. Both paths use the same [grub-v3 installer](https://github.com/r4gnir/bootloom/releases/tag/grub-v3). Trust the source of the command. A checksum cannot protect someone who copies a malicious replacement command.

- **One-time setup** downloads a [commit-pinned setup script](setup-grub.sh) and verifies its SHA-256 digest before execution. The script verifies the release installer, saves it under `~/.local/lib/bootloom-grub/grub-v3.sh` and installs `~/.local/bin/bootloom-grub`. It requires a normal user account, checks for conflicts and never edits your profile. An unmodified verified `grub-v2` wrapper is upgraded atomically while keeping `grub-v2.sh` for offline v2 recovery. On every run the shortcut verifies a private copy of the saved installer before executing it. Keep both files under your control. Someone who can rewrite the shortcut can also replace its digest.
- **Install directly with curl** downloads the installer to a temporary file on each run. The command checks curl's exit status and the digest pinned in the gallery before executing the file. No shortcut is installed.

The launcher downloads one archive, checks its embedded digest, copies it to a private directory, verifies it again and checks the extracted files. Each package contains the rendered design, PF2 font subsets with new family names, a shell helper, and applicable notices. The [release manifest](grub-v3.sha256) records the package hashes. The launcher needs no Python, font compiler, Git, GitHub CLI or login.

## Before changing GRUB

1. Make an independent copy of the boot files. Prepare recovery media and make sure you can boot it. Verify the OS, mounted boot partition, active GRUB configuration, default entry and firmware display modes.
2. Install curl, a POSIX shell, standard GNU/Linux utilities including tar, gzip, sha256sum, awk and flock, plus grub-mkconfig and grub-script-check or their grub2 equivalents. Use the [CLI guide](../docs/CLI.md#reuse-the-launcher) to save a verified launcher for offline recovery.
3. Run the gallery command as your usual user with `--dry-run`. This downloads and verifies the package, checks the current menu and shows the proposed edits, backup paths and generator. The generator runs only during a real change. The installer chooses a fitting 720p, 1080p, 1440p or 4K package from framebuffer or DRM information. If detection fails it assumes 1080p. Use `--resolution 4k` or another listed size to override.
4. Remove `--dry-run` to apply. A non-root user needs sudo for changes, `doctor` and inspection of protected files. The installer invokes `sudo -- /bin/sh -s` after verifying the package. This grants the installer shell full administrative access. Never give it passwordless access. Review the plan before answering the terminal prompt. `--yes` bypasses that prompt only.
5. Run `doctor` and inspect the boot entries before restarting. After booting the expected OS successfully, run `confirm` to retire the retained snapshot. Replace the final theme name in the copied command with the action, or use a verified local launcher.

## What changes

The installer requires one GRUB configuration under `/boot/grub` or `/boot/grub2`. It checks for conflicting loader evidence, unmounted boot paths declared in fstab, symlinks, competing installers and risky saved defaults on the filesystem that holds GRUB. It locks against parallel gallery operations. Firmware and shell configuration can be ambiguous. Verify the active target independently.

It edits `/etc/default/grub`, installs `/etc/grub.d/41_bootloom`, places the theme under `themes/bootloom` in the GRUB directory and stages a new `grub.cfg` on that filesystem. The distribution's GRUB scripts run as root. Bootloom checks syntax, looks for OS boot commands or BLS entries with kernel files, checks theme and font references and compares entries, boot targets, default, timeout and serial terminals with the original. It adds no Restart or Shutdown entries. It refuses unexpected differences, including unrelated pending kernel changes. Resolve those separately first.

Bootloom does not install boot code, change partitions or enroll firmware keys. Static checks cannot prove that a kernel, firmware mode or boot path will work. See the [bootloader guide](../docs/BOOTLOADERS.md).

## Recovery

**If validation, installation or recovery fails, do not reboot until the menu and backups have been checked.** Save the error and preserve the current files and any staging directories. Avoid concurrent package updates. Keep independent backups even after a successful change.

| Location under `/etc/bootloom` | Purpose |
| --- | --- |
| `gallery` | Original defaults, installed settings, helper, selection, file inventory, checksums and notices. Edits to managed files or the original settings stop normal operations. |
| `gallery-pending` | Checksummed snapshot of the immediately preceding menu, defaults, managed theme, helper and state when present. The installer flushes recovery data before changing live files. Handled failures attempt automatic rollback. |
| `gallery-backup` | Snapshot retained after success. Switching again before confirmation preserves the earlier recovery point. |
| `gallery-awaiting` | Linux boot ID from the latest change. Confirmation needs a different boot ID and your acknowledgement. The boot ID alone cannot tell which OS entry was used. |

With the shortcut, inspect `bootloom-grub recover --dry-run` and use `bootloom-grub recover` only after reviewing the proposed restoration. These actions can run offline. For a verified local launcher saved as `bootloom-grub-v3.sh`, inspect the recovery plan first.

```sh
sh bootloom-grub-v3.sh recover --dry-run
```

If the target and files are correct, save any newer edits separately and run `sh bootloom-grub-v3.sh recover`. Recovery verifies the snapshot and restores the saved files directly, including the previous menu. It prioritizes an interrupted transaction over the retained snapshot. It can overwrite intervening changes. Check for later kernel updates and confirm the referenced files are still present. Verify the result with your GRUB script checker and inspect the boot entries. A successful recovery retires the restored snapshot.

If verification fails or the system cannot start, use trusted recovery media and mount the correct root and boot filesystems. Preserve the snapshot and its `inventory` for inspection. Compare the copies in `data/` with independent backups before manual repair. Get help from a distribution administrator if the target or files are unclear. Checksums detect corruption and accidental edits. Someone with root access can replace both the files and checksums.

For normal removal use `uninstall --dry-run`, then `uninstall`. This restores the saved original defaults and regenerates the menu. Review the resulting entries. Confirm the boot after a successful restart, including after removal.

## Migration

Do not mix installers. Use the owning checkout or Python installer for older Python installations. The previous grub-v1 release lacks verified backups and may alter the default menu position. Before removing a v1 theme, save the current files and compare `/etc/bootloom/gallery/original` against an independent copy. Have an administrator check the original uninstaller and generated OS entries, default and timeout before rebooting. V2 refuses to take ownership of unverified v1 data.

## Rebuild and verify

Build with Python 3.9+ and the GRUB font compiler. The isolated tests use bubblewrap with user namespaces, BusyBox httpd, util-linux script and a Debian/Ubuntu-style GRUB generator and checker. The generator sees simulated devices and OS entries. The checkout, real boot files and host credentials stay outside the test filesystem.

```sh
python3 tools/build_grub_release.py --out build/packages-v3 --jobs 4
python3 tools/test_prebuilt_grub.py --dir build/packages-v3 --jobs 3
```

To prepare a new release, choose a fresh version in the release URL, package source notices and documentation. Generate the launcher with `tools/assemble_grub_installer.py --github`, update the release URL, payload name and digest in `packaging/setup-grub.sh`, then commit that script. Set `SETUP_COMMIT` and `SETUP_SHA256` in `src/bootloom/github.py` to the full commit ID and script digest. Retain that commit in the merged history. Refresh the gallery, Studio fallback and checkout manifest before committing the release source.

```sh
python3 tools/update_grub_gallery.py --dir build/packages-v3
python3 tools/index_installer.py
sh -n build/grub-v3/get.sh
python3 -m unittest discover -s tests
```

Stage all 120 packages, the launcher, checksums and [corresponding sources](../THIRD_PARTY.md#gpl-source-access) in an immutable-release-enabled repository. Verify the draft digests and target commit before publishing. Then test every public command in a disposable terminal with automatic sizing and a follow-up health check. The public tests use isolated systems without local packages. The first command sets up a clean home from GitHub once and checks recovery offline. The second downloads the installer again for each action.

```sh
python3 tools/test_prebuilt_grub.py --github --jobs 4
python3 tools/test_prebuilt_grub.py --github --direct --jobs 4
```
