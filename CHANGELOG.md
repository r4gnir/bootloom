# Changelog

## Bootloom v3 (`grub-v3` / `3.0.0`)

- Align application version (`3.0.0`), GitHub release title (**Bootloom v3**), and prebuilt gallery tag (`grub-v3`). **Bootloom v2** (`grub-v2`) and **Bootloom v1** (`grub-v1`) remain immutable and archived.
- Refresh cover previews (`themes/*/preview.png`) for the 6 themes whose titles were shortened to ≤14 characters (`dialtone`, `familiar`, `faultline`, `quiet-frequency`, `redshift`, `root`).
- Ship the `/boot`-prefixed BLS kernel path fix (single-partition Fedora Cloud `btrfs`) and pure-`awk` standalone shell guards (`tail` removed; `basename` checked in `get.sh.in`) in the prebuilt `grub-v3` installer.
- Allow `setup-grub.sh` to atomically upgrade an unmodified verified `grub-v2` `~/.local/bin/bootloom-grub` wrapper while preserving `~/.local/lib/bootloom-grub/grub-v2.sh` for offline v2 recovery.
- Add CI guardrails enforcing version-to-tag alignment, `SYSTEM_TOOLS` parity in `packaging/*.sh`, dynamic `SOURCES.txt` tags in `build_grub_release.py`, and Studio/docs pin consistency.

## Bootloom v2 (`grub-v2`)

- Require a detected GRUB validator, guard default entries during hide operations, stage replacements and track each backend separately. Immediate boot requires an explicit decision.
- Open read-only Review after Save. Show the saved path and separate terminal steps for checking, installing and verifying a design. Keep more recent edits in Studio.
- Mark the rEFInd label color simulation and Limine menu placement simulation as beta. Explain each bootloader’s Secure Boot requirements in Help.
- Block Limine configuration changes when Secure Boot is active or unreadable. Preserve line endings and trailing blank lines when removing a managed theme.
- Handle inaccessible boot directories on older Python versions and wait for a stable, nonblank frame before saving QEMU previews.
- Export portable appearance-only version 3 themes. Keep local boot preferences when importing v2 or v3 and protect existing assets.
- Improve composited contrast, align preview rows and show the selected entry when a short menu scrolls.
- Add Editorial, Rail, Dashboard, Cinematic, Blueprint and Showcase. Add quick OS logo styles and a sample OS picker in Studio.
- Keep all 14 starter packs, 27 icon packs and 18 font families. Add 27 offline wallpapers with thumbnail browsing, optional custom uploads and a neutral default.
- Preserve the current wallpaper by default when choosing a framed preset in Studio.
- Restore the Studio wordmark and raised navigation. Improve keyboard focus, light and dark contrast, and small-screen controls.
- Adjust transparency for GRUB panels, rEFInd tile fills and Limine terminal backgrounds. Show the rendered limit when text readability requires it.
- Warn about long GRUB entry titles in Review and show the exact Limine settings generated from the selected wallpaper.
- Check inherited GRUB saved defaults before installation and regeneration on filesystems with restricted GRUB environment writes.

The immutable `grub-v2` and `grub-v1` tags and download URLs remain unchanged for existing installations.
