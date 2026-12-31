# Bootloader compatibility and recovery

A preview can target any supported backend. Installation requires evidence of the active bootloader and an unambiguous configuration on the current computer. An unidentified system can still display a GRUB preview.

## Tested configurations

The following tests cover the full checkout installer. See the [gallery guide](../packaging/README.md) for the separate prebuilt GRUB installer.

The following x86-64 UEFI configurations completed installation, a themed boot, a kernel update, a restart, an injected rollback and a boot after removal in disposable QEMU/KVM guests. These runs used Secure Boot off. They describe the tested combinations, without implying certification by the projects listed.

| System | Bootloader | What the backend changes |
|---|---|---|
| Debian 13 and Ubuntu 24.04 | GRUB 2.12 | Theme, managed settings and regenerated menu |
| Fedora 44 | GRUB 2.12 | GRUB theme with Boot Loader Specification entries |
| Arch Linux | GRUB 2.16 | GRUB theme with a Btrfs root |
| Arch Linux | rEFInd 0.14.2-3 | Banner, OS and tool icons, selection border and labels |
| Arch Linux | Limine 12.12.0-1 | Background, text menu, terminal colors and markers |

Two **preview** features are in beta. rEFInd chooses the label colors at boot. Limine positions its own menu entries. Both can differ from Studio's simulation.

The rEFInd and Limine guests used separate kernel and initramfs copies on the EFI System Partition (ESP). Their maintenance procedure synchronized those copies. Bootloom does not install kernel synchronization hooks. Check how your distribution handles updates before changing its configuration.

In separate two-disk tests, each themed Arch loader started Debian 13 from the second virtual disk. Each also started a minimal Arch recovery target with the normal multi-user target inactive. After removal, the primary system booted with both disks attached. rEFInd remembered the recovery entry, so the tester selected Arch in its restored menu.

These results cover Linux guests. Physical firmware, Windows and BitLocker, distribution rescue media and recovery after power loss need further validation. GRUB paths for SUSE, Void, Gentoo, Alpine and Solus remain unverified. Test in a disposable VM first.

## Before you install

1. Make a backup of your current boot files and prepare recovery media that you know boots. Keep a working fallback entry and a visible timeout.
2. Inspect the installation plan for your design. If you have a checkout, you can also run `./bootloom detect` there.
   - **[GRUB gallery](../themes/README.md)** — Append `--dry-run` to the command you copied. The GitHub installer works from any directory. You can skip saving a draft.
   - **Custom design** — Save the draft in Studio and choose **Review → View terminal steps** for commands specific to your bootloader and configuration file. Resolve any warnings that block those steps. For a standard `theme.conf`, run `./bootloom install --dry-run`.
3. Match the loader, configuration path and EFI partition to the system you actually booted. A protected ESP can make detection incomplete for an ordinary user. Stop if the target is missing, ambiguous or unexpected. Manual selection and an old installation record do not override conflicting evidence.
4. Check the proposed backup, changes and regeneration commands. If the plan matches your system, run the gallery or **Review** command without `--dry-run` in a terminal with the required system permissions. Keep Studio unprivileged.
5. Before rebooting, check the result with the [standalone doctor command](CLI.md#from-any-directory) or `./bootloom doctor` in a checkout. If validation or restoration fails, follow [Interrupted changes](#interrupted-changes).
6. The prebuilt installer retains the previous menu and matching files. After a successful reboot into the intended OS, replace the theme name with `confirm` to release that snapshot. See [gallery recovery](../packaging/README.md#recovery).

For rEFInd or Limine, `--esp` narrows the search to a detected, mounted ESP. For GRUB, Bootloom needs one matching configuration under `/boot/grub` or `/boot/grub2`, the configuration generator and `grub-script-check` or `grub2-script-check`.

## Secure Boot

Bootloom does not enroll keys, sign executables or change firmware policy. Keep your distribution's trusted boot path and recovery media available. An installed theme cannot make an unsigned loader or kernel trusted.

- **GRUB** can restrict external modules under lockdown. Use a signed shim, GRUB and kernel supported by your distribution. A custom font alone is no reason to enroll a key.
- **rEFInd** needs a trusted EFI executable, any EFI filesystem drivers it uses and a trusted next loader or kernel. Changing the banner and selection images does not sign those components.
- **Limine** can bind the exact bytes of `limine.conf` to the EFI executable. A managed header can invalidate that checksum. Bootloom cannot renew it. Installation, reapplication and removal are blocked when Secure Boot is active or its state cannot be read. Preview, export and local Save remain available. If your own process pins the configuration, keep using that process for deployment.

### What worked in virtual firmware

The following runs used UEFI Secure Boot in user mode. The Arch tests enrolled the exact guest EFI images in a private OVMF trust store. They do not establish that stock firmware trusts those files.

| Boot path | Result |
|---|---|
| Debian, Ubuntu and Fedora with distribution-signed shim, GRUB and kernel | Installed and booted the theme, removed it and booted again. |
| Arch GRUB loaded directly, without shim | GRUB refused to initialize its shim verifier before the menu appeared. The untouched system failed at the same point. This boot path is unsupported. |
| Arch rEFInd and EFI stub kernel | Installation, themed boot, removal and restored boot passed. The kernel reported lockdown off. |
| Arch Limine | Booted with firmware trust alone and separately with a configuration checksum enrolled by the lab. Bootloom refused all three operations, including dry runs, in both cases. |

With Limine's configuration verification active, the kernel and initramfs also need valid file hashes. Limine can skip a wallpaper or font if its hash is missing. The enrolled test used an independently hashed wallpaper, kernel and initramfs. This is a separate deployment procedure outside Bootloom.

See [Ubuntu's signed boot chain](https://documentation.ubuntu.com/security/security-features/platform-protections/secure-boot/), [GRUB security](https://www.gnu.org/software/grub/manual/grub/grub.pdf#page=123), [rEFInd on Arch Linux](https://wiki.archlinux.org/title/REFInd) and [Limine Secure Boot](https://github.com/Limine-Bootloader/Limine/blob/v12.x/USAGE.md#secure-boot).

## Boot settings

- Bootloom normally preserves your existing timeout and default entry. To request the stock values explicitly, use `--set timeout=10` or `--set default_entry=0` on installation. Immediate boot requires separate acknowledgement.
- Leave `remember_last` disabled on Btrfs, ZFS, F2FS and LVM. Bootloom also checks for inherited saved defaults in `/etc/default/grub` before installation and regeneration. If blocked, choose a fixed entry in **Boot settings**. For the first entry, use `--set default_entry=0` explicitly on both the dry run and installation. A fixed selection disables automatic saving inside Bootloom’s managed block. Removing the theme restores the distribution settings.
- Before renaming a default entry, choose its stable ID or numeric path. For hide and rename rules, disable `remember_last` and choose an explicit default. Always confirm a working boot entry remains.
- To change a GRUB design, review `./bootloom install --dry-run` and install the saved theme again. GRUB’s `apply` regenerates the menu using the installed settings. For rEFInd and Limine, use `./bootloom apply --dry-run` to review a saved change.
- For removal, review `./bootloom uninstall --dry-run` and confirm the backend matches the recorded installation. The corresponding command without `--dry-run` changes boot files. Retain independent backups until the restored system boots successfully.
- If an older installation predates the `.bootloom-output.json` file, Bootloom cannot verify ownership of the theme directory. Back up the installation and review removal with the original version before upgrading. Never fabricate the missing file.

## Switching GRUB themes in Studio

Studio saves the design even if a conflict blocks installation. **Review** identifies the files involved and hides the installation commands. The local installer repeats the checks before it writes to GRUB.

- An ordinary `GRUB_THEME` setting in `/etc/default/grub` can stay. Bootloom appends its managed settings and leaves the previous theme directory alone. Keep that directory so the previous menu can load it again.
- An earlier theme installer may also add menu entries or run after kernel updates. For example, `41_onepiece_actions` can add a second Restart and Shutdown even after the wallpaper changes. Back up that installation and use its own removal instructions to disable its generators, managed settings and kernel hooks. Preserve the old artwork. Avoid deleting scripts that belong to another package.
- If a file under `/etc/default/grub.d/` sets `GRUB_THEME`, resolve the override with the tool or administrator that manages it. For an existing prebuilt gallery installation, follow the [gallery instructions](../packaging/README.md#recovery).

Reopen **Review** and repeat the dry run. If you disabled a previous installer, the recovery point will reflect the state **after** that change. Keep the independent backup of the original installation.

### Why a legacy theme can look gone while still blocking installs

If Bootloom's `# >>> bootloom >>>` block was added *below* an older `# >>> onepiece-grub >>>` block (from an earlier Bootloom version), GRUB uses the later `GRUB_THEME=` line so the old wallpaper disappears visually and `41_onepiece` exits early. However, `/etc/grub.d/41_onepiece_actions` has no `GRUB_THEME` check and still appends duplicate `Restart`/`Shutdown` entries, and `/etc/kernel/post{inst,rm}.d/zzz-onepiece-patch` still runs on kernel updates.

Safe one-time cleanup procedure before retrying `install`:
1. Make a root-only backup of `/etc/default/grub`, `/etc/grub.d`, `/etc/onepiece-grub`, `/etc/bootloom`, `/usr/local/sbin/onepiece-grub-patch`, `/etc/kernel/post{inst,rm}.d/zzz-onepiece-patch`, and `/boot/grub/grub.cfg` (keep `/boot/grub/themes/onepiece` intact).
2. Confirm with `dpkg -S` (or your package manager) that none of the legacy files belong to an OS package.
3. Quarantine or disable the legacy files with its original uninstaller, remove the `# >>> onepiece-grub >>>` … `# <<< onepiece-grub <<<` block from `/etc/default/grub` (leaving `# >>> bootloom >>>` and distribution lines intact), and comment out any bare `GRUB_THEME="/boot/grub/themes/onepiece/..."` line outside markers.
4. Run `sudo ./bootloom install --bootloader grub --dry-run`, confirm the plan, install (which creates Bootloom's verified recovery point in `/etc/bootloom/grub-previous.zip`), then run `sudo ./bootloom doctor --bootloader grub` **before rebooting**.

During a normal install Bootloom checks the regenerated menu for syntax errors, a conflicting final theme, duplicate Restart or Shutdown entries, and missing OS boot commands. It also checks the installed theme and fonts. If the operation fails and Bootloom reports a successful rollback, it has already undone that attempt. Check the reported problem before retrying. Running `recover` at that point could undo an earlier successful install.

## Undo a local GRUB installation

Use this for a completed installation from a checkout, including Studio's terminal steps. Keep the checkout available. **Health check** shows the preview command when the backup is present. Run it in the project directory.

```sh
sudo ./bootloom recover --dry-run
```

Check the target, the list of files and the verification result. To restore them, run the following command and confirm the prompt.

```sh
sudo ./bootloom recover
```

Recovery restores the saved `grub.cfg` directly, without regenerating it, and checks its syntax. Verify your expected boot entries before rebooting. If you restored an earlier Bootloom design, run `./bootloom doctor --bootloader grub`. Your saved Studio design in `theme.conf` stays available.

Bootloom keeps one root-only recovery point in `/etc/bootloom/grub-previous.zip` and `/etc/bootloom/grub-previous.json`. It includes the previous generated menu, `/etc/default/grub`, managed scripts, password settings, hooks, install records and any previous Bootloom theme. Keep these files private. External theme assets stay at their original paths. You still need independent backups of boot files, kernels and firmware settings.

The next successful installation replaces this point. Restoring or uninstalling consumes it. Recovery refuses a damaged backup, an uncertain target or changes to the installed files, including a menu regenerated by a kernel update. Preserve newer files and review them before proceeding. For an older checkout installation without a recovery point, `/etc/default/grub.bak-bootloom` may contain the original defaults. Preview removal with `./bootloom uninstall --bootloader grub --dry-run`. Removal regenerates the menu and cannot reproduce an earlier custom design.

For a pending transaction, follow [Interrupted changes](#interrupted-changes). For a prebuilt gallery installation, use [gallery recovery](../packaging/README.md#recovery).

## Interrupted changes

If you installed a prebuilt theme from a GitHub release, use the [gallery recovery instructions](../packaging/README.md#recovery). The steps below apply to the Python installer.

A power loss or failed rollback can leave a pending recovery record. **Stop before rebooting or attempting another installation.** Preserve the error, the current files and all backup copies.

1. Run `./bootloom doctor`. If the record is protected, have an administrator inspect `/etc/bootloom/recovery.json`. When using recovery media, verify the mounted system, boot partition and ESP first.
2. For an **active** transaction, compare the recorded paths, original hashes, ownership and permissions with the backups in reverse order. A missing backup can mean no change was made or a restore already succeeded. Keep newer edits. A `.bak-bootloom` copy can predate the latest upgrade.
3. For a **committed** transaction, verify the intended changes finished before cleanup. Partial restoration could mix two configurations.
4. Have an administrator reconcile the full record using verified backups. Check any restored GRUB configuration with the matching script validator. Preserve the record and backups until the system and recovery paths have been checked. Seek help privately if the recorded state is unclear.

See [security reporting](../SECURITY.md) for sharing a sanitized reproduction.
