# Creating and sharing Bootloom themes

## Edit locally

Open Studio with `./bootloom studio --port 8080 --no-open`. **Themes** lets you inspect a downloaded theme, save it to your local library and apply its appearance to the current draft. If the download is a collection ZIP, extract the outer file and choose one `.bootloom` at a time. Existing library names are protected. Choose a unique display name when saving a variation.

Use **Designer** to select wallpaper, menu, type, colors and icons. Prefer a PNG with enough detail for your largest display. Direct JPEG inputs have limited palette analysis and frosted effects. **Save** writes your local configuration and opens **Review**. If you edit during the save, stay in Designer and save the newer changes when ready. To install, follow [the terminal steps](BOOTLOADERS.md#before-you-install). **Save to Themes** keeps a separate library copy. Export a design from the Themes page or from the command line.

For GRUB, **Review** checks the first title likely to be cut off using the selected font and target resolution. It can check only the entries Studio can read. If a title is too wide, try a wider layout or a smaller font before renaming it. New kernel entries may have longer titles.

```sh
./bootloom export build/my-design.bootloom --name "My Design" --author "Creator"
./bootloom import build/my-design.bootloom --dir build/inspected-design
```

Use an unused directory. Add `--save` to import a second copy into your local library with its original notices. Choose a portable palette before exporting. A reference to a personal Pywal or Matugen file cannot travel with a theme.

## Show more of the wallpaper

In **Designer → Look**, move the transparency slider to the right. For GRUB2 this adjusts the menu panel. Glass and Frosted keep the wallpaper blurred, so choose Solid for a clear view through the tint. Limine adjusts the terminal background. Both use `min_opacity` in the theme file. For example, 30% transparency sets `min_opacity = 70`. Bootloom limits transparency when needed for readability. Check the preview at the target size to see the result.

rEFInd places icons directly over the wallpaper. **Tile fill transparency** adjusts the selection behind the highlighted icon. At 100% the highlight edge remains visible. **Use highlight default** restores the style’s original fill. A custom value is saved as `refind_tile_transparency` (0–100) independently of `min_opacity`.

## Starter packs

Open **Designer → Look → Starter packs** with GRUB selected. The seven **Framed** packs combine a menu frame, a highlight, type and a palette. Their small previews show the menu on a plain background. **Keep wallpaper** starts checked in Studio. Clear it to return to a solid fill when applying a framed pack. The seven **Classic** packs always keep the current wallpaper. **Keep colors** preserves your palette.

| Preset | Layout | Frame | Selected entry | Palette |
|---|---|---|---|---|
| `neon-arcade` | cards | cabinet | keycap | arcade-dark |
| `cut-paper` | editorial | poster | slash | print-light |
| `orbital-dawn` | clean-minimal | scope | reticle | orbit-dark |
| `echo-station` | box | receiver | phosphor | phosphor-dark |
| `last-express` | right | station | ticket | linen-light |
| `moonlit-vault` | box | filigree | relic | vesper-dark |
| `blue-setup` | box | bios | cursor | firmware-dark |

Use **Selected entry** to compare all 15 highlights. Change the surround in **Surface & Shape → Menu frame**. A preset affects appearance only. This example pairs a departure board with a targeting reticle.

```ini
[theme]
preset = last-express
selection = reticle
wallpaper = builtin:solid
```

Explicit fields override the pack. Under **Designer → Wallpaper**, select a thumbnail or a title from the [Bootloom collection](../artwork/README.md). In configuration, replace `builtin:solid` with a key like `builtin:monsoon-relay`, a local image path or a folder. Older drafts referring to retired built-in pictures use the neutral fill.

To use your own PNG, JPEG or WebP, drop it above the collection or click **Choose image**. The browser converts JPEG and WebP uploads to PNG. For online wallpapers, use **Browse curated 4K repos** below the collection. Export includes the selected wallpaper or a plain PNG, plus the artwork notice for an included design.

GRUB supplies the live scrolling menu, entry names and timeout. rEFInd adapts the highlight to an icon tile. Limine keeps its text menu. Studio simulates these menus. Check the real bootloader in a disposable VM before sharing a theme. Review [trademarks and redistribution](../THIRD_PARTY.md#trademarks-and-redistribution) before sharing artwork.

## Portable file format

A single `.bootloom` is a ZIP archive. Version 3 places `format_version` in `manifest.json` as the integer 3. Include a descriptive name, slug, author, version, license identifier and credits. `Unspecified` is a placeholder for personal work. Obtain and record permission before distribution.

| File | Contents |
|---|---|
| `appearance.conf` | Visual fields in `[theme]` and class-specific overrides in `[icons]` |
| `manifest.json` | Version, metadata, layout, colors, swatches and cover availability |
| `LICENSE.txt`, `CREDITS.txt` | Nonempty UTF-8 notices for the artwork and other assets |
| `preview.png` | Optional simulated cover. Include it in release archives |
| `assets/` | Wallpaper PNG or JPEG, rotation folder, custom icon PNGs and portable font files |

The loader retains the current machine’s resolution, bootloader, timeout, default, recovery policy, entry names, visibility rules, OS probing, security and Limine marker settings when applying a design. Version 2 imports read `theme.conf` and discard boot preferences. Importing a legacy file never authorizes overwriting your active configuration.

Archives are limited to 128,000,000 bytes on disk and uncompressed, with up to 4,096 members. Each wallpaper is limited to 40,000,000 bytes. Unsafe paths, symlinks, duplicate archive names, unsupported extensions, encrypted entries and missing references fail validation. Bootloom checks files in a temporary directory before publishing a successful import. Keep the original license text when adapting a design. The generic export form cannot infer your redistribution rights or supply upstream notices.

## OS artwork

In **Designer → Icons**, try an OS in the first sample entry without changing local boot policy. Each style card previews the same six entries. Choose **Text only** to hide icons. Downloaded and project-local packs appear in the same list.

These cards use the built-in styles.

| Studio | Configuration with `icon_pack = builtin` | Primary pack |
|---|---|---|
| Tela Color | brand | tela-color |
| Midnight | neon | cyberpunk |
| Pastel | candy | catppuccin-pastel |
| WhiteSur | glass | whitesur |
| Minimal | outline | minimal-white |
| Polar Night | tinted | refind-nord |
| Medallion | mono-badge | argon-mono |

**Cyan** and **Pixel** use the named packs `cybergrub` and `minegrub` respectively. The picker shows one example of each look. Existing themes keep their saved settings, including Breeze (`icon_style = filled` with `icon_pack = builtin`) and other named packs, until you choose a different style.

The lookup table includes 145 OS and distribution keys plus aliases. Missing logos can come from other bundled packs, so a particular style may have gaps. Check [pack attributions](../iconpacks/README.md). Unknown or generic GRUB classes can still use a generic mark. GRUB chooses icons by entry class. If a distro gives a submenu the same class as its parent, both may display the same icon on hardware. The simulated menu uses a dedicated submenu class. Bootloom does not rewrite distro scripts to change these classes.

For a custom mark, use an 8–512 px PNG under 1 MB in `[icons]`, for example `ubuntu = my-icons/ubuntu.png`. Match the actual class name. rEFInd uses its native horizontal icon strip. Limine uses text and marker glyphs.

## Release a theme

Use custom OS icons beside the entries they identify. When sharing or selling a theme pack, review the [trademark notice](../THIRD_PARTY.md#trademarks-and-redistribution) and check the cover image as well as the icons. Bootloom references built-in packs by key, but the exported theme can include custom PNGs, a custom pack and a rendered preview. Include a way for recipients to contact you about your own artwork. For bundled Bootloom artwork, see [correction and removal requests](../THIRD_PARTY.md#report-a-trademark-concern).

1. Inspect the appearance and notices from a fresh import. Confirm that familiar filenames cannot replace prior artwork.
2. Record the source, creator, checksum, edits, license and permission for each image. Include the required notices with the design.
3. Inspect 1280×720, 1920×1080, 2560×1440, 3840×2160 and 1920×1200 in disposable VMs. Try long titles, a recovery entry, scrolling and keyboard navigation. Check a real GRUB render for each design before publishing.
4. Check the exported archive for private files and personal paths before sharing it.
