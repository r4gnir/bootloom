# Licenses, credits and trademarks

The [MIT license](LICENSE) covers Bootloom's original code and documentation. Retain the copyright and permission notice when distributing copies or substantial portions.

| Material | What to keep when redistributing |
|---|---|
| [117 generated wallpapers and their thumbnails](artwork/README.md) | The [artwork MIT notice](artwork/LICENSE), to the extent contributors hold rights in these images |
| [18 font families](fonts/README.md) | The applicable `fonts/<family>/LICENSE`, `SOURCE.txt` and embedded notices |
| [27 icon packs](iconpacks/README.md) | Each pack's `LICENSE`, `SOURCE.txt`, attribution and any required [editable sources](#gpl-source-access) |
| Imported themes, custom files and online downloads | The original creators' terms and credits. Check permission before including them in an export. |

The [notice inventory](ASSET_SOURCES.tsv) identifies the reviewed notices for the bundled fonts and icon packs. The manifests record content digests so you can identify the distributed versions. Review [trademark restrictions](#trademarks-and-redistribution) separately.

## Fonts

The [source inventory](ASSET_SOURCES.tsv) links each notice to a specific revision and identifies the upstream files. The last column records the distribution package for faces built by Ubuntu. All 35 font files match the referenced artifacts byte for byte. For Victor Mono, use the regular and bold TTF members of the upstream ZIP. The original font files and their embedded notices remain intact.

Ubuntu and Ubuntu Mono embed “Copyright 2011 Canonical Ltd. Licensed under the Ubuntu Font Licence 1.0”. Keep those notices and the supplied license with the fonts.

The [font manifest](fonts/MANIFEST.tsv) lists 35 faces in 18 families. Thirteen families use [SIL OFL 1.1](https://openfontlicense.org/open-font-license-official-text/). Ubuntu and Ubuntu Mono use the [Ubuntu Font Licence](https://ubuntu.com/legal/font-licence). Both DejaVu families carry Bitstream Vera notices. Hack includes both MIT and Bitstream Vera terms. See the [font notes](fonts/README.md) and individual notices before modifying, renaming or distributing converted fonts.

## Icons

The [catalog](iconpacks/README.md) lists 2,033 PNGs in 27 packs. The [manifest](iconpacks/MANIFEST.tsv) records dimensions, counts, terms and content digests. Bootloom keeps the configuration keys of the nine rebuilt packs so saved designs continue to work.

- Eight Bootloom styles combine [MIT artwork](iconpacks/sources/bootloom/LICENSE) with [Font Logos](https://github.com/Lukas-W/font-logos) under the [Unlicense](iconpacks/sources/font-logos/LICENSE). Each pack includes both notices. In the [notice inventory](ASSET_SOURCES.tsv), the hash covers the combined local file and the upstream link identifies the Font Logos portion.
- Papirus Select uses original [Papirus](https://github.com/PapirusDevelopmentTeam/papirus-icon-theme) vectors and complementary Bootloom and Font Logos symbols. It is distributed with the [GPLv3 license](iconpacks/papirus/LICENSE). The [rendering code](iconpacks/sources/bootloom/rebuild.py) records the mapping for each filename.
- The other 18 packs contain 987 unchanged upstream PNGs and 84 [Breeze icons by gustawho](iconpacks/breeze/SOURCE.txt) scaled from 256×256 to 128×128 under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). Keep the attribution, license link and modification notice with the Breeze artwork. Share adaptations under the applicable ShareAlike terms.

## GPL source access

Both release archives include the [editable sources and build instructions](iconpacks/sources/README.md) for Tela Color, WhiteSur, Elegant Light, Elegant Dark, Argon Medallions and Papirus Select. The [file inventory](iconpacks/sources/FILES.tsv) identifies the upstream revisions, paths and local changes. Keep the complete icon source directory, notices, renderer and its PNG helper with the packs.

If you redistribute a rendered theme separately, include the applicable notices and provide the corresponding source for GPL artwork under [GPLv3 sections 1 and 6](https://gcc.gnu.org/onlinedocs/libstdc%2B%2B/manual/appendix_gpl.html). Bootloom's standard theme export references bundled packs by key. Review custom files and any manually assembled boot directory separately.

## Trademarks and redistribution

All trademarks, product names and logos belong to their respective owners. Bootloom uses OS names and icons solely to identify the corresponding operating systems in boot menus, previews and the icon picker. This includes custom icons supplied with a theme. Their presence does not imply affiliation, approval, sponsorship or endorsement by any rights holder.

Linux® is the registered trademark of Linus Torvalds in the U.S. and other countries. See the [Linux Foundation guidance](https://www.linuxfoundation.org/legal/the-linux-mark).

**Bootloom grants no trademark rights.** A copyright license on an icon pack does not establish permission to redistribute a logo. Check each owner's policy for your intended use, including free and paid themes, custom icons, cover images and screenshots. A pack can contain recolored variants, and a missing icon can come from another pack or a fallback drawing. Use OS marks for identification only. Keep them out of Bootloom branding.

[Report a trademark concern or request removal](#report-a-trademark-concern).

| Marks | What to check |
|---|---|
| Windows and Microsoft | [Microsoft's guidelines](https://www.microsoft.com/en-us/legal/intellectualproperty/trademarks) distinguish factual references from licensed logos, product icons and designs. Review the window symbols and variants before distributing them. |
| Apple and macOS | [Apple's guidelines](https://www.apple.com/legal/intellectual-property/guidelinesfor3rdparties.html) restrict the Apple logo and graphic symbols. A reference to compatibility does not authorize a logo. Check silhouettes and derivative designs as well. |
| Ubuntu and its variants | [Canonical's policy](https://canonical.com/legal/intellectual-property-policy) addresses references to Ubuntu, permission and modifications to logos. Check both the symbol and any recoloring. |
| Arch Linux and Debian | [Arch's policy](https://terms.archlinux.org/docs/trademark-policy/) addresses mark integrity and the trademark indicator. [Debian](https://www.debian.org/logos/) distinguishes open and restricted artwork. Check the [Debian trademark policy](https://www.debian.org/trademark) as well. |
| Red Hat | [Red Hat's guidelines](https://www.redhat.com/en/about/trademark-guidelines-and-policies) call for a separate express agreement for logos and place limits on recoloring and alteration. Review `rhel` and `redhat` variants. |
| Other distributions and products | Check each owner's policy, including [Fedora's](https://docs.fedoraproject.org/en-US/legal/trademarks/), for the intended use. The upstream [Papirus](https://github.com/PapirusDevelopmentTeam/papirus-icon-theme#license) and [Font Logos](https://github.com/Lukas-W/font-logos) projects also flag trademark rights. |

## Report a trademark concern

If you own a mark, represent its owner or have spotted a problem, open **Issues → New issue → Trademark concern or removal request** in the Bootloom repository. If the form is unavailable, use a regular issue titled **[Trademark]** followed by the name of the mark.

Include the mark, its owner, your relationship to the owner, where the image appears and what you would like changed. A version, pack key, filename, theme name or public policy link helps us locate the exact use. You can request a correction, replacement or removal.

Treat issues as public. Leave out personal contact information, private documents, machine details and boot configurations. If verification requires confidential information, request a private channel in the form before sharing it. If issues are disabled or you received the theme separately, contact the publisher through the original distribution channel. For vulnerabilities or boot-safety concerns, follow the [private reporting instructions](SECURITY.md).

### How we handle requests

1. A maintainer acknowledges the report, locates the artwork and checks its source, use and any relevant guidelines. We may ask for clarification or verify authority privately.
2. For a substantiated concern, we correct, replace or remove the affected use. We check aliases, source vectors, generated variants, fallback drawings and previews so a rebuild does not restore a removed mark.
3. We update affected files, notices and release archives under our control, verify the change and record the outcome in the issue. If the artwork comes from another publisher, we identify the source so the reporter can follow up. We cannot change copies already downloaded by others.

## Local designs

Inspect the bundle's `manifest.json`, `LICENSE.txt`, `CREDITS.txt`, cover and `assets/` before sharing. A custom font, wallpaper or icon can be included as a file. The cover can also show marks from a pack referenced by key. Obtain permission where needed and include the required notices and sources before distributing the theme. The license you select for a design covers only rights you can grant.
