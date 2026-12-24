# Bundled fonts

These font files are **third-party works**. Each family is distributed under
its own license (listed below), and none of them are covered by this
repository's code license. The code license of this project applies only to
the project's own source code, not to anything inside `fonts/`.

Each family lives in `fonts/<key>/` and contains:

- `Regular.ttf` / `Bold.ttf` (`.otf` where only static OTF was available;
  Pirata One ships a Regular face only)
- `LICENSE` - the exact upstream license text. It must stay next to the font
  files: the SIL OFL 1.1 and the Ubuntu Font Licence (UFL) 1.0 require the
  license and copyright notice to accompany every redistributed copy.
- `SOURCE.txt` - one line: family, where the files were obtained, license.

`MANIFEST.tsv` lists the fontconfig family name, SPDX license id, SHA-256
checksums and sizes of every file, so the set can be verified.

All faces are static (no variable fonts). If you modify or subset a font,
check its license first: several OFL fonts declare Reserved Font Names
(for example IBM Plex, Source Code Pro, mononoki), and a modified version
must be renamed. The Ubuntu Font Licence has similar rename rules.

| Key | Family (fontconfig) | License | Files |
|---|---|---|---|
| `dejavu-sans` | DejaVu Sans | Bitstream Vera Fonts License (with public-domain DejaVu changes) (`Bitstream-Vera`) | `Regular.ttf`, `Bold.ttf` |
| `dejavu-sans-mono` | DejaVu Sans Mono | Bitstream Vera Fonts License (with public-domain DejaVu changes) (`Bitstream-Vera`) | `Regular.ttf`, `Bold.ttf` |
| `jetbrains-mono` | JetBrains Mono | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf`, `Bold.ttf` |
| `fira-code` | Fira Code | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf`, `Bold.ttf` |
| `hack` | Hack | MIT License + Bitstream Vera Fonts License (`MIT AND Bitstream-Vera`) | `Regular.ttf`, `Bold.ttf` |
| `ibm-plex-mono` | IBM Plex Mono | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf`, `Bold.ttf` |
| `inconsolata` | Inconsolata | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf`, `Bold.ttf` |
| `mononoki` | mononoki | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf`, `Bold.ttf` |
| `ubuntu` | Ubuntu | Ubuntu Font Licence 1.0 (`Ubuntu-font-1.0`) | `Regular.ttf`, `Bold.ttf` |
| `ubuntu-mono` | Ubuntu Mono | Ubuntu Font Licence 1.0 (`Ubuntu-font-1.0`) | `Regular.ttf`, `Bold.ttf` |
| `noto-sans` | Noto Sans | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf`, `Bold.ttf` |
| `inter` | Inter | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.otf`, `Bold.otf` |
| `victor-mono` | Victor Mono | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf`, `Bold.ttf` |
| `source-code-pro` | Source Code Pro | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf`, `Bold.ttf` |
| `roboto-mono` | Roboto Mono | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf`, `Bold.ttf` |
| `pirata-one` | Pirata One | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf` |
| `geist-mono` | Geist Mono | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf`, `Bold.ttf` |
| `space-mono` | Space Mono | SIL Open Font License 1.1 (`OFL-1.1`) | `Regular.ttf`, `Bold.ttf` |

SPDX ids: `OFL-1.1` = SIL Open Font License 1.1, `Ubuntu-font-1.0` = Ubuntu
Font Licence 1.0, `Bitstream-Vera` = Bitstream Vera Fonts License (DejaVu
additions are public domain), `MIT` = MIT License.

Not included: Cascadia Code (no static build was reachable from upstream
sources; the distro package is a variable font) and Iosevka (only published
as large release archives).
