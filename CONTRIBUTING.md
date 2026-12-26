# Contributing to Bootloom

Work on a feature branch. Keep runtime and tests on the Python 3.9+ standard library. Use focused commits and explain the user-visible change, the behavior being protected and any gaps in verification. Read the [bootloader and recovery guide](docs/BOOTLOADERS.md) before changing installation behavior.

Inside a disposable VM with networking disconnected, run `python3 -m unittest discover -s tests -v`, `./bootloom --version` and `sh -n install.sh`. Use temporary fake roots and fixture configurations for installation and Studio tests. Include GET /, GET /api/meta, token-protected POST /api/preview and a rejected request without a token for any Studio change. Record skipped binaries and tests in the pull request.

After changing installer modules, theme settings or bundled assets, run `python3 tools/index_installer.py` and commit the updated checksums under `installer/` with the source changes. The legacy Python installer reads only the runtime list, the selected theme list and its icon list if needed. For the public gallery, follow the [prebuilt GRUB release checks](packaging/README.md#release-checks). Tests check these lists against the source files.

For visual changes, inspect small and large displays, legibility, keyboard focus and real GRUB output where possible. Separate mock-ups from verified VM screenshots. Report issues using synthetic configuration and sanitized output.

Keep private artwork, local configurations and generated archives outside Git. Import themes into a fresh directory under `build/` for inspection. Before committing, review `git status --short` and `git diff --cached` and stage only intended paths. Ignore rules do not protect files already tracked.

Submit design ideas with source, license, author, modifications and permission details. Read the [theme guide](docs/THEME_CREATION_GUIDE.md) and [trademark notes](THIRD_PARTY.md#trademarks-and-redistribution) before proposing a new theme. For a new bundled icon pack, update the [manifest](iconpacks/MANIFEST.tsv), [source inventory](ASSET_SOURCES.tsv), notices and the explicit pack list in [.gitignore](.gitignore). That list keeps locally imported packs out of Git.

Use synthetic entries for screenshots. Keep personal boot menus, gallery images and unreviewed wallpapers out of the source snapshot. Only the approved [wallpaper catalog](artwork/MANIFEST.tsv) and its thumbnails belong in the distribution.
