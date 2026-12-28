#!/usr/bin/env python3
"""Check two local full Flash dumps and report hashes and known image headers."""

import argparse
import hashlib
import json
from pathlib import Path
import zlib

from image import IMAGE_SHA256, SDK_IMAGE_LIMIT
from ota import BANK_SIZE

OTA_BANKS = (0, BANK_SIZE)


def inspect_dumps(first, second, capacity, known):
    if capacity < 0x40000 or capacity & (capacity - 1) or len(first) != capacity or len(second) != capacity:
        raise ValueError("dump sizes must equal the measured, power-of-two Flash capacity covering both banks")
    if first != second:
        raise ValueError("independent reads differ")
    if first == b"\xff" * capacity or first == bytes(capacity):
        raise ValueError("uniform dump cannot establish a recoverable backup")
    banks = []
    for base in OTA_BANKS:
        marker = first[base + 8:base + 12]
        length = int.from_bytes(first[base + 0x18:base + 0x1C], "little")
        record = {"base": hex(base), "knlt": marker == b"KNLT", "header_length": hex(length)}
        if 0x20 <= length <= SDK_IMAGE_LIMIT and length % 16 == 4:
            image = first[base:base + length]
            restored = image
            if marker in (b"\x00" * 4, b"\xffNLT"):
                restored = image[:8] + b"KNLT" + image[12:]
            digest = hashlib.sha256(restored).hexdigest()
            record["crc_matches_as_read"] = (
                int.from_bytes(image[-4:], "little") == (zlib.crc32(image[:-4]) ^ 0xFFFFFFFF))
            record["known_stock_if_marker_valid"] = next(
                (version for version, info in known.items() if info["image_sha256"] == digest), None)
        banks.append(record)
    return {"schema_version": 1, "capacity_bytes": capacity, "matching_reads": True,
            "sha256": hashlib.sha256(first).hexdigest(), "banks": banks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capacity", type=lambda value: int(value, 0), required=True)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    known = {"V0102": {"image_sha256": IMAGE_SHA256}}
    try:
        if args.first.samefile(args.second):
            raise ValueError("provide two separate reads")
        report = inspect_dumps(args.first.read_bytes(), args.second.read_bytes(), args.capacity, known)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
