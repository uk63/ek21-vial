#!/usr/bin/env python3
"""Generate the Vial v6 (unmodified official app) definition JSON, XZ, and C header for EK21 V0102."""

import argparse
import hashlib
import json
import lzma
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VIAL_UID = bytes.fromhex("1e53aa8db2e37429")

SOURCE_SHA256 = "11ed5e4b6aeeca13380b996b1fc02d9428ba619c5d2f4fe1e758fc189a84d74b"
VIAL_V6_VERSION = 6


def definition_v6_json(path: Path) -> bytes:
    source = path.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("V0102 USB definition hash mismatch")
    via = json.loads(source)
    keymap = [list(row) for row in via["layouts"]["keymap"]]

    # Replace VIA's "1,11\n...\n e0" cell with:
    # - a Vial encoder row above row 0 using 9 newlines (kle_serial labels[4] == "e")
    # - the standard push key "1,11" in the top-left footprint
    encoder_meta = dict(keymap[0][0])
    color = encoder_meta.get("c", "#777777")
    enc_row = [
        {"c": color, "w": 1.0, "h": 0.65, "x": 0.1, "y": 0.0},
        "0,0\n\n\n\n\n\n\n\n\ne",
        {"c": color, "w": 1.0, "h": 0.65, "x": 0.1},
        "0,1\n\n\n\n\n\n\n\n\ne",
    ]
    push_meta = {"c": color, "w": 1.0, "h": 1.0, "x": 0.1, "y": -0.2}
    keymap[0][0] = push_meta
    keymap[0][1] = "1,11"
    keymap.insert(0, enc_row)

    custom_keycodes = [dict(c) for c in via["customKeycodes"]]
    for item in custom_keycodes:
        if item.get("shortName") == "2.4G MODE":
            item["shortName"] = "2.4G\nMODE"

    definition = {
        "name": "EPOMAKER EK21 V0102",
        "vendorId": via["vendorId"],
        "productId": via["productId"],
        "lighting": "none",
        "matrix": via["matrix"],
        "customKeycodes": custom_keycodes,
        "layouts": {"keymap": keymap},
    }
    return json.dumps(definition, sort_keys=True, separators=(",", ":")).encode("utf-8")


def write_definition(path: Path, output: Path) -> tuple[bytes, bytes]:
    raw = definition_v6_json(path)
    compressed = lzma.compress(
        raw,
        format=lzma.FORMAT_XZ,
        check=lzma.CHECK_CRC32,
        filters=[{"id": lzma.FILTER_LZMA2, "dict_size": 65536, "preset": 6}],
    )
    output.mkdir(parents=True, exist_ok=True)
    (output / "definition_v6.json").write_bytes(raw)
    (output / "definition_v6.xz").write_bytes(compressed)

    lines = [
        ", ".join(f"0x{b:02x}" for b in compressed[i:i + 12])
        for i in range(0, len(compressed), 12)
    ]
    uid = ", ".join(f"0x{b:02x}" for b in VIAL_UID)
    serial_utf16 = "vial:f64c2b3c".encode("utf-16le")
    serial_desc = bytes([len(serial_utf16) + 2, 0x03]) + serial_utf16
    serial_bytes = ", ".join(f"0x{b:02x}" for b in serial_desc)

    (output / "definition_v6.inc").write_text(
        f"#define VIAL_VERSION {VIAL_V6_VERSION}\n"
        f"static const unsigned char vial_uid[8] = {{{uid}}};\n"
        f"static const unsigned char vial_serial_desc[{len(serial_desc)}] = {{{serial_bytes}}};\n"
        "static const unsigned char vial_definition[] = {\n    "
        + ",\n    ".join(lines)
        + "\n};\n",
        encoding="utf-8",
    )
    return raw, compressed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    raw, compressed = write_definition(args.source, ROOT / "build/definition")
    print(json.dumps({
        "raw_bytes": len(raw),
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "xz_bytes": len(compressed),
        "xz_sha256": hashlib.sha256(compressed).hexdigest(),
    }, indent=2))
