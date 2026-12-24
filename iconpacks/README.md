# Bundled Icon Packs

Bootloom bundles 2,033 icons in 27 packs for offline use. It adapts filenames automatically across GRUB2 (`<distro>.png`) and rEFInd (`os_<distro>.png`, `func_<tool>.png`, `tool_<tool>.png`). The table lists the terms recorded in the manifest. See [third-party notices](../THIRD_PARTY.md) before redistributing any artwork.

Bootloom's own source code (`./bootloom`, `src/`, `helpers/`, `tools/`, `tests/`, `install.sh`) is licensed under the MIT License (see `../LICENSE`). Each third-party icon pack in `iconpacks/<pack>/` keeps its own upstream license in `iconpacks/<pack>/LICENSE` and attribution in `iconpacks/<pack>/SOURCE.txt`.

The [editable sources](sources/README.md) include all six GPL sets and the eight new Bootloom styles. Existing configuration keys remain valid. Papirus Select combines Papirus vectors with additional Bootloom and Font Logos symbols. The other eight new styles use MIT-licensed Bootloom artwork and Font Logos under the Unlicense.

OS names and symbols identify boot targets. Trademarks belong to their respective owners. No endorsement is implied. The license column describes copyright terms. See the [trademark notice](../THIRD_PARTY.md#trademarks-and-redistribution) or [request a correction or removal](../THIRD_PARTY.md#report-a-trademark-concern).

## Packs

| Key | Name | Category | Icons | License | Upstream Repository |
|---|---|---|---:|---|---|
| `tela-color` | Tela Color | Color | 76 | `GPL-3.0` | `vinceliuice/grub2-themes` |
| `whitesur` | WhiteSur | Color | 76 | `GPL-3.0` | `vinceliuice/grub2-themes` |
| `papirus` | Papirus Select | Color | 124 | `GPL-3.0` | `PapirusDevelopmentTeam/papirus-icon-theme` + Bootloom |
| `refind2k` | Signal | Color | 130 | `MIT AND Unlicense` | `Lukas-W/font-logos` + Bootloom |
| `breeze` | KDE Breeze | Minimal | 84 | `CC-BY-SA-3.0` | `gustawho/grub2-theme-breeze` |
| `argon-mono` | Argon Medallions | Minimal | 84 | `GPL-3.0` | `stuarthayhurst/argon-grub-theme` |
| `elegant-light` | Elegant Light | Minimal | 78 | `GPL-3.0` | `vinceliuice/Elegant-grub2-themes` |
| `elegant-dark` | Elegant Dark | Minimal | 78 | `GPL-3.0` | `vinceliuice/Elegant-grub2-themes` |
| `minimal-white` | Minimal White | Minimal | 87 | `MIT` | `ChrisTitusTech/bootloader-themes` (`bsol`) |
| `liquid-glass` | Prism | Minimal | 111 | `MIT AND Unlicense` | `Lukas-W/font-logos` + Bootloom |
| `poly-neutral` | Poly Neutral | Minimal | 26 | `MIT` | `shvchk/poly-dark` |
| `steam-deck` | Steam Minimal | Minimal | 15 | `MIT` | `LegendaryBibo/Steam-Big-Picture-Grub-Theme` |
| `refind-minimal` | Graphite | Minimal | 93 | `MIT AND Unlicense` | `Lukas-W/font-logos` + Bootloom |
| `catppuccin-pastel` | Catppuccin Pastel | Palette | 39 | `MIT` | `catppuccin/refind` (`mocha`) |
| `catppuccin-frappe` | Catppuccin Frappe | Palette | 39 | `MIT` | `catppuccin/refind` (`frappe`) |
| `catppuccin-mocha` | Catppuccin Lavender | Palette | 73 | `MIT` | `catppuccin/grub` |
| `catppuccin-latte` | Catppuccin Latte | Palette | 73 | `MIT` | `catppuccin/grub` |
| `refind-nord` | Polar Night | Palette | 114 | `MIT AND Unlicense` | `Lukas-W/font-logos` + Bootloom |
| `refind-dracula` | Afterglow | Palette | 114 | `MIT AND Unlicense` | `Lukas-W/font-logos` + Bootloom |
| `refind-gruvbox` | Ochre | Palette | 80 | `MIT AND Unlicense` | `Lukas-W/font-logos` + Bootloom |
| `rose-pine-dawn` | Rosé Pine Dawn | Palette | 26 | `MIT` | `FieryMewtwo/rp-alt-grub` (`dawn`) |
| `cyberpunk` | Cyberpunk Dark | Sci-Fi / Retro | 91 | `MIT` | `ChrisTitusTech/bootloader-themes` |
| `cybergrub` | CyberGRUB 2077 | Sci-Fi / Retro | 78 | `Unlicense` | `adnksharp/CyberGRUB-2077` |
| `matrix` | Matrix | Sci-Fi / Retro | 23 | `MIT` | `Yannis4444/Matrix-rEFInd` |
| `fallout` | Fallout Terminal | Sci-Fi / Retro | 25 | `MIT` | `shvchk/fallout-grub-theme` |
| `minegrub` | Bitshift | Sci-Fi / Retro | 95 | `MIT AND Unlicense` | `Lukas-W/font-logos` + Bootloom |
| `marathon-bold` | Vector Rush | Sci-Fi / Retro | 101 | `MIT AND Unlicense` | `Lukas-W/font-logos` + Bootloom |

See `MANIFEST.tsv` for exact asset counts, native dimensions, byte totals, and per-pack `tree_sha256` integrity digests (verified offline in `tests/test_all.py`).

## Downloading More Packs Online

Additional community icon packs and variant flavors (such as HyperFluent, Darkmatter, Distro-GRUB, Catppuccin Macchiato, Vimix, Dedsec, and rEFInd Regular) can be browsed and downloaded into Bootloom on demand via:

- `./bootloom icons browse`
- `./bootloom icons get <repo_key>`
- Or inside **Bootloom Studio → Icons → Download more icon packs**.
