"""Input rejection and exact image regression checks."""

import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build
import definition
import flash
import image
import ota


class InputTests(unittest.TestCase):
    def test_reject_unknown_stock_and_layout(self):
        for data in (b"", bytes(image.IMAGE_LENGTH)):
            with self.assertRaises(ValueError):
                image.validate_stock(data)
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "layout"
            source.write_text("{}")
            with self.assertRaises(ValueError):
                definition.write_definition(source, Path(temp) / "out")
            self.assertFalse((Path(temp) / "out").exists())

    def test_call_range_alignment_and_decode(self):
        for delta in (-4194304, -2, 0, 4194302):
            target = 4 + delta
            self.assertEqual(build.decode_call(0, image.long_call(0, target)), target)
        for delta in (-4194306, 1, 4194304):
            with self.assertRaises(ValueError):
                image.long_call(0, 4 + delta)

    def test_corrupt_header_and_crc(self):
        for offset in (8, 24, 35):
            data = bytearray(36)
            data[8:12] = b"KNLT"
            data[24] = 36
            data[-4:] = image.crc(data[:-4]).to_bytes(4, "little")
            data[offset] ^= 1
            with self.assertRaises(ValueError):
                ota.validate_stock(data, {})

    @unittest.skipUnless((ROOT / "build/stock/V0102.bin").exists(), "requires stock extraction")
    def test_size_limit(self):
        stock = (ROOT / "build/stock/V0102.bin").read_bytes()
        with self.assertRaisesRegex(ValueError, "SDK_IMAGE_LIMIT"):
            build.build_image(stock, bytes(image.SDK_IMAGE_LIMIT), "", False)

    def check_variant(self, variant):
        data, digest = flash.load_image(variant)
        self.assertEqual(digest, flash.IMAGES[variant][1])
        expected = dict(image_sha256=digest, image_bytes=len(data),
                        crc32_complement=hex(image.crc(data[:-4])))
        for active in (0, ota.BANK_SIZE):
            result = ota.replay(data, expected, active)
            self.assertEqual(result["stage_base"], hex(ota.BANK_SIZE - active))
            self.assertEqual(result["image_sha256"], hashlib.sha256(data).hexdigest())

    @unittest.skipUnless((ROOT / "build/vial/manifest.json").exists(), "requires vial build")
    def test_vial_digest_and_banks(self):
        self.check_variant("vial")

    @unittest.skipUnless((ROOT / "build/mod-tap/manifest.json").exists(), "requires mod-tap build")
    def test_mod_tap_digest_and_banks(self):
        self.check_variant("mod-tap")
