"""Offline verification tests for the Vial v6 Mod-Tap / Layer-Tap build."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "build/mod-tap/manifest.json"
IMAGE = ROOT / "build/mod-tap/V0102-vial-v6-mt.bin"
DISASM = ROOT / "build/mod-tap/payload/payload.disasm"


class TestVialV6MtBuild(unittest.TestCase):
    @unittest.skipUnless(MANIFEST.is_file() and IMAGE.is_file(), "build artifacts not present")
    def test_image_manifest_crc_and_hooks(self) -> None:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        image = IMAGE.read_bytes()

        self.assertEqual(manifest["target"], "V0102-vial-v6-mt")
        self.assertEqual(len(image), manifest["image_bytes"])
        self.assertEqual(manifest["mt_state_ram"], "0x00847988")
        self.assertEqual(manifest["tapping_term_ms"], 165)
        self.assertEqual(manifest["tap_release_ms"], 10)
        self.assertLessEqual(len(image), 0x1F000)
        self.assertEqual(hashlib.sha256(image).hexdigest(), manifest["image_sha256"])

        header_len = struct.unpack_from("<I", image, 0x18)[0]
        self.assertEqual(header_len, len(image))

        stored_crc = struct.unpack_from("<I", image, len(image) - 4)[0]
        calc_crc = zlib.crc32(image[:-4]) ^ 0xFFFFFFFF
        self.assertEqual(stored_crc, calc_crc)
        self.assertEqual(hex(stored_crc), manifest["image_crc32_complement"])

        # Preserve Vial v6 patches
        self.assertEqual(image[0x1C0B0], 3)
        self.assertEqual(image[0x10D2A:0x10D2C].hex(), "09a3")

        # Verify MT/LT hooks are present in manifest and image
        hook_map = {h["symbol"]: h for h in manifest["hooks"]}
        self.assertIn("ek21_mt_hook", hook_map)
        self.assertIn("ek21_mt_scan_tick", hook_map)
        self.assertEqual(hook_map["ek21_mt_scan_tick"]["site"], "0xfeb6")
        for h in manifest["hooks"]:
            site = int(h["site"], 16)
            patched = bytes.fromhex(h["patched"])
            self.assertEqual(image[site:site + len(patched)], patched)

    @unittest.skipUnless(DISASM.is_file(), "disassembly not present")
    def test_no_jump_tables_or_udivsi3_and_expected_regs(self) -> None:
        text = DISASM.read_text(encoding="utf-8")
        jt_hits = [line for line in text.splitlines() if "tmov\tpc" in line or "pc, r" in line]
        self.assertEqual(jt_hits, [], f"unexpected jump table instructions: {jt_hits}")
        self.assertNotIn("udivsi3", text)
        # RAM state right after .bss end (0x00847985), plus both layer registers
        self.assertIn("00847988", text)
        self.assertIn("00847308", text)
        self.assertIn("00846eea", text)


if __name__ == "__main__":
    unittest.main()
