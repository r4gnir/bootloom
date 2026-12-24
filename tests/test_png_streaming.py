"""Offline image pipeline regressions shared by the three bootloaders."""
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from test_all import build, colors, fonts, patch, pngio, setUpModule


def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))


def image(w, h, raw, depth=8, kind=6, palette=b""):
    header = struct.pack(">IIBBBBB", w, h, depth, kind, 0, 0, 0)
    data = zlib.compress(raw)
    return (pngio.PNG_SIG + chunk(b"IHDR", header) + palette
            + b"".join(chunk(b"IDAT", bytes([b])) for b in data) + chunk(b"IEND", b""))


class StreamingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "wall.png"

    def test_fragmented_filter_history_is_private(self):
        self.path.write_bytes(image(1, 2, b"\0\x01\x02\x03\xff\x02\x01\x02\x03\0"))
        _, _, rows = pngio.iter_png_rows(self.path)
        first = next(rows)
        first[0] = 100
        self.assertEqual(list(rows), [b"\x02\x04\x06\xff"])

    def test_packed_palette_with_padding_and_transparency(self):
        table = chunk(b"PLTE", b"\0\0\0\xff\0\0") + chunk(b"tRNS", b"\0")
        self.path.write_bytes(image(3, 1, b"\0\xa0", 1, 3, table))
        red = b"\xff\0\0\xff"
        self.assertEqual(pngio.read_png(self.path)[2], [red + bytes(4) + red])

    def test_rejects_oversized_and_incomplete_decodes(self):
        for blob in (image(1, 1, bytes(100000)), image(1, 2, bytes(5)),
                     image(1, 1, bytes(5))[:-12], image(pngio.MAX_PIXELS + 1, 1, b"")):
            self.path.write_bytes(blob)
            with self.assertRaises(pngio.PngError):
                pngio.read_png(self.path)

    def test_writer_handles_multiple_chunks_and_preserves_previous_file(self):
        row = bytes(range(256)) * 256
        pngio.write_png(self.path, 16384, 3, (row for _ in range(3)), compress_level=0)
        original = self.path.read_bytes()
        self.assertGreater(original.count(b"IDAT"), 1)
        self.assertEqual(pngio.read_png(self.path)[2], [row] * 3)
        for bad in ([], [row, row], [b"x"]):
            with self.assertRaises(pngio.PngError):
                pngio.write_png(self.path, 16384, 1, bad)
            self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_opaque_background_encoding_preserves_pixels_and_rejects_alpha(self):
        row = b"".join(bytes((x, 255-x, x//2, 255)) for x in range(256))
        rows = [row, row[256:] + row[:256]]
        pngio.write_png(self.path, 256, 2, rows, opaque=True)
        self.assertEqual(pngio.parse_header(self.path.read_bytes()[:33]), (256, 2, 8, 2))
        self.assertEqual(pngio.read_png(self.path)[2], rows)
        with self.assertRaises(pngio.PngError):
            pngio.write_png(self.path, 1, 1, [bytes(4)], opaque=True)
        self.assertEqual(pngio.read_png(self.path)[2], rows)

    def test_center_crop_blends_one_pass_source_and_checks_tail(self):
        rows = [bytes([v, 40, 60, 255]) * 2 for v in (10, 20, 40, 80)]
        output = pngio.iter_resize_cover(2, 4, iter(rows), 1, 1)
        self.assertEqual(list(output), [bytes([30, 40, 60, 255])])
        self.path.write_bytes(image(2, 4, bytes(36))[:-12])
        with self.assertRaises(pngio.PngError):
            pngio.resize_cover(*pngio.iter_png_rows(self.path), 1, 1)

    def test_enlargement_preserves_constant_pixels_and_interpolates_an_edge(self):
        pixel = bytes((253, 91, 9, 255))
        self.assertEqual(pngio.resize_cover(1, 1, [pixel], 6, 4), [pixel * 6] * 4)
        stripe = bytes((0, 80, 40, 255, 255, 80, 40, 255))
        rows = pngio.resize_cover(2, 1, [stripe], 8, 4)
        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertEqual(row[1::4], bytes([80]) * 8)
            self.assertEqual(row[3::4], bytes([255]) * 8)
            self.assertEqual((row[0], row[-4]), (0, 255))
            self.assertLess(0, row[12])
            self.assertLess(row[12], row[16])
            self.assertLess(row[16], 255)
        with self.assertRaises(pngio.PngError):
            pngio.resize_cover(2, 2, [stripe], 8, 8)

    def test_enlargement_extends_edge_pixels_without_extrapolation(self):
        # Midtones reveal ringing that would be hidden by clipping to 0 or 255.
        def pixel(n):
            return bytes((n, 160 - n, 40, 255))

        rows = [pixel(128) + pixel(16), pixel(48) + pixel(112)]
        enlarged = list(pngio.iter_resize_cover(2, 2, rows, 12, 8, stretch=True))
        for y, source in ((0, rows[0]), (1, rows[0]), (-2, rows[1]), (-1, rows[1])):
            self.assertEqual(enlarged[y][:12], source[:4] * 3)
            self.assertEqual(enlarged[y][-12:], source[-4:] * 3)
        self.assertTrue(16 < enlarged[0][24] < 128)
        self.assertTrue(48 < enlarged[4][0] < 128)

    def test_odd_zone_matches_native_contrast_without_retaining_pixels(self):
        rows = [bytes([v, 30, 90, 255]) * 3 for v in (0, 255, 0, 255)]
        pngio.write_png(self.path, 3, 4, rows)
        zone = (0, 1, 3, 4)
        _, stats, kept, _ = build.prepare_wallpaper(
            self.path, 3, 4, self.path.parent, zone, print, sample_from_zone=True)
        self.assertIsNone(kept)
        self.assertEqual(stats.extremes(), colors.region_extremes(rows, 3, 4, zone))

    def test_font_cache_reuses_bytes_and_invalidates_edits(self):
        cache = {}
        out = self.path.with_suffix(".pf2")
        self.path.write_bytes(b"source")

        def compile_font(src, size, dst, bold=False):
            dst.write_bytes(src.read_bytes())
            return "Test"

        with patch.object(fonts, "make_pf2", side_effect=compile_font) as compiler:
            for _ in range(2):
                fonts.cached_pf2(self.path, 12, out, cache)
            self.assertEqual(compiler.call_count, 1)
            self.path.write_bytes(b"updated")
            fonts.cached_pf2(self.path, 12, out, cache)
            self.assertEqual(out.read_bytes(), b"updated")
            for size in range(13, 30):
                fonts.cached_pf2(self.path, size, out, cache)
            self.assertLessEqual(len(cache), 12)
