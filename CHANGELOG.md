# Changelog

## Unreleased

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

The application now reports 2.0.0 to align with the **Bootloom v2** GitHub release (the immutable `grub-v2` tag and download URLs are unchanged). This branch has no new release tag yet.
