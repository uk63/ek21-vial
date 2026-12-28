"""Offline verification tests for the Vial v6 firmware build."""

from __future__ import annotations

import hashlib
import json
import lzma
from pathlib import Path
import struct
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]

MANIFEST = ROOT / "build/vial/manifest.json"
IMAGE = ROOT / "build/vial/V0102-vial-v6.bin"
DISASM = ROOT / "build/vial/payload/payload.disasm"
DEF_JSON = ROOT / "build/definition/definition_v6.json"
DEF_XZ = ROOT / "build/definition/definition_v6.xz"


class TestVialV6Build(unittest.TestCase):
    @unittest.skipUnless(MANIFEST.is_file() and IMAGE.is_file(), "build artifacts not present")
    def test_image_manifest_crc_and_patches(self) -> None:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        image = IMAGE.read_bytes()

        self.assertEqual(manifest["target"], "V0102-vial-v6")
        self.assertEqual(len(image), manifest["image_bytes"])
        self.assertEqual(hashlib.sha256(image).hexdigest(), manifest["image_sha256"])

        header_len = struct.unpack_from("<I", image, 0x18)[0]
        self.assertEqual(header_len, len(image))

        stored_crc = struct.unpack_from("<I", image, len(image) - 4)[0]
        calc_crc = zlib.crc32(image[:-4]) ^ 0xFFFFFFFF
        self.assertEqual(stored_crc, calc_crc)
        self.assertEqual(hex(stored_crc), manifest["image_crc32_complement"])

        # iSerialNumber == 3 and VIA protocol version 9 patch
        self.assertEqual(image[0x1C0B0], 3)
        self.assertEqual(image[0x10D2A:0x10D2C].hex(), "09a3")

        # Embedded UTF-16LE "vial:f64c2b3c" string descriptor (28 bytes, type 3)
        needle = bytes([28, 3]) + "vial:f64c2b3c".encode("utf-16le")
        self.assertIn(needle, image[0x1C210:])

    @unittest.skipUnless(DISASM.is_file(), "disassembly not present")
    def test_no_tc32_jump_tables(self) -> None:
        text = DISASM.read_text(encoding="utf-8")
        hits = [line for line in text.splitlines() if "tmov\tpc" in line or "pc, r" in line]
        self.assertEqual(hits, [], f"unexpected jump table instructions: {hits}")

    @unittest.skipUnless(DEF_JSON.is_file() and DEF_XZ.is_file(), "definition files not present")
    def test_v6_definition_roundtrip(self) -> None:
        raw = DEF_JSON.read_bytes()
        xz = DEF_XZ.read_bytes()
        self.assertEqual(lzma.decompress(xz), raw)
        defn = json.loads(raw.decode("utf-8"))
        self.assertEqual(defn["matrix"], {"rows": 4, "cols": 12})
        self.assertEqual(len(defn["customKeycodes"]), 4)
        enc_row = defn["layouts"]["keymap"][0]
        self.assertTrue(any(isinstance(x, str) and x.startswith("0,0") and x.endswith("e") for x in enc_row))
        self.assertTrue(any(isinstance(x, str) and x.startswith("0,1") and x.endswith("e") for x in enc_row))


if __name__ == "__main__":
    unittest.main()
