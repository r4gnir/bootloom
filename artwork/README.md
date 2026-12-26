# Bootloom wallpapers

Open **Designer → Wallpaper** in Studio. In the **Bootloom collection**, choose a category to filter the thumbnails and title list. Use the arrows to browse, then select a thumbnail or title. Changing category keeps your current background. Select **Solid charcoal** to remove the picture. To use your own image, drop it at the top or click **Choose image**.

Run `./bootloom wallpapers list` to see the keys. For example, use `wallpaper = builtin:fiber-optic` in the theme section. Each selection uses one image. Only the selected background is rendered into your boot theme.

## 4K collection

| Category | Wallpapers |
|---|---:|
| [ASCII Typography](ascii-typography/) | 15 |
| [Bauhaus Geometry](bauhaus-geometry/) | 2 |
| [Dot Matrix](dot-matrix/) | 4 |
| [Futuristic Engineering](futuristic-engineering/) | 4 |
| [Neo-Futuristic Architecture](neo-futuristic-architecture/) | 14 |
| [Orbital Structures](orbital-structures/) | 2 |
| [Parametricism](parametricism/) | 6 |
| [Retro-futurism](retro-futurism/) | 13 |
| [Solarpunk](solarpunk/) | 4 |
| [Swiss Typography](swiss-typography/) | 3 |
| [Topographic Contours](topographic-contours/) | 8 |
| [Woven Stripes & Waves](woven-stripes-waves/) | 3 |
| [Y2K](y2k/) | 12 |

## Source and sizes

The 117 illustrations were generated with OpenAI ImageGen for Bootloom and selected individually. The [catalog](MANIFEST.tsv) records each key, title, folder, category and SHA-256 digests for the PNG and its decoded 8-bit RGB pixels in row order.

The 90 category files are 3840 × 2160 RGB PNGs upscaled from 1672 × 941 with Lanczos. Only the 4K files ship in these folders. Studio creates 288 × 162 previews on demand and caches them in memory. It uses FFmpeg when available and includes a Python fallback.

The 27 **Bootloom Originals** remain at `<key>.png` in this directory at 1672 × 941. Their packaged previews live at `thumbs/<key>.png` and have a thumbnail digest in the catalog. Bootloom fits the selected wallpaper to your display at build time.

## Sharing

The wallpapers and thumbnails use the [MIT license](LICENSE) to the extent the contributors hold rights in them. Keep this notice with redistributed copies. Bootloom includes the notice in the credits when exporting a theme with a matching original wallpaper. Include it yourself when sharing an edited copy. Custom uploads and third-party downloads retain their own terms.
