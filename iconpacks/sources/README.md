# Editable icon sources

Keep this directory with the PNGs, the per-pack LICENSE and SOURCE.txt files, and Bootloom's src/bootloom/pngio.py in both release archives. [FILES.tsv](FILES.tsv) records the repository, revision, original path, upstream Git blob ID and packaged Git blob ID for each upstream input. The first column is relative to this directory. Aliases use regular files containing the resolved artwork. In Font Logos, alpine and devuan have a final newline added and the two Ubuntu files have empty script elements removed. These are the only differences from the pinned input blobs.

## GPL sources

| Packs | Editable artwork and rendering instructions | Terms |
|---|---|---|
| Tela Color and WhiteSur | `tela/assets/logos-color.svg`, `logos-whitesur.svg` and `logos.txt` | [GPLv3](../tela-color/LICENSE) |
| Elegant Light and Dark | `elegant/assets/icons-light.svg`, `icons-dark.svg` and `icons.txt` | [GPLv3](../elegant-light/LICENSE) |
| Argon Medallions | `argon/assets/svg/icons-colourless/`, `argon/Makefile.txt` and `argon/icon_builder.py.txt` | [GPLv3](../argon-mono/LICENSE) |
| Papirus Select | `papirus/distributor-logo-*.svg` and the Bootloom renderer below | [GPLv3](../papirus/LICENSE) |

The first five packs use upstream PNGs unchanged. Both Tela and Elegant include upstream render-all.sh and render-assets.sh beside the SVG sheets. Upstream scripts and makefiles are stored as non-executable text with an extra `.txt` suffix. Use the original paths in FILES.tsv to identify them. They document the upstream build process and are never run by Bootloom. The original archives are linked from each pack's SOURCE.txt.

## Bootloom styles and Papirus Select

[Bootloom's renderer](bootloom/rebuild.py), [drawings](bootloom/glyphs.txt) and [filename lists](bootloom/slots.tsv) are [MIT licensed](bootloom/LICENSE). Selected [Font Logos vectors](font-logos/) use the [Unlicense](font-logos/LICENSE). The renderer maps names to artwork, applies the style and emits PNGs for Polar Night, Afterglow, Graphite, Signal, Ochre, Vector Rush, Bitshift and Prism. For Papirus Select it uses the original Papirus SVG where available, then draws complementary icons from the same Bootloom and Font Logos inputs.

Only maintainers regenerating those nine packs need `rsvg-convert` (Debian package `librsvg2-bin`). Bootloom uses the included PNGs at runtime. In a prepared disposable VM, disconnect networking and run the following from the project root with a fresh output directory.

```sh
python3 -B iconpacks/sources/bootloom/rebuild.py build/redrawn
```

Compare the new manifest and PNGs with the catalog. Inspect `build/menu.png` at 64, 36 and 24 pixels and `build/catalog.png` for coverage. Rendering can vary across librsvg versions. The bundled PNGs were generated with Debian's librsvg2-bin 2.60.0+dfsg-1+deb13u1.
