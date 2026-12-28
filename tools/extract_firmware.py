#!/usr/bin/env python3
"""Verify stock EK21 updaters and extract their keyboard firmware without executing them."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib

import pefile


ROOT = Path(__file__).resolve().parents[1]
BASELINES = {
    "V0102": (
        "EPOMAKER-EK21-CS7385-V0102-20240822.exe",
        "35f5ba4d03ec2716ec3616badde1ef45de8ce8526f82b6fdc06b6666f03cd99d",
        "6112acd0dbf000bda8e83f07cc4ccd4b97c23833ee35e3233580bc2173d43d74",
        "0e61f38294ace0201d85aea83f6d13eefa4bf8d927c111d9706a2c029a7a5a6e",
        0x1C214,
        0x2C784CC8,
    ),
}


def verify_hash(data, expected, label):
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"{label}: unexpected SHA-256 {actual}")
    return actual


def extract_resource(exe):
    with pefile.PE(data=exe, fast_load=True) as pe:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        entries = [
            lang.data.struct
            for kind in pe.DIRECTORY_ENTRY_RESOURCE.entries if str(kind.name) == "BIN"
            for name in kind.directory.entries if name.id == 136
            for lang in name.directory.entries if lang.id == 2052
        ]
        if len(entries) != 1:
            raise ValueError(f"expected one BIN/136/2052 resource, found {len(entries)}")
        entry = entries[0]
        offset = pe.get_offset_from_rva(entry.OffsetToData)
        resource = pe.get_data(entry.OffsetToData, entry.Size)
        return resource, offset, entry.OffsetToData


def verify_image(resource, expected_length, expected_crc):
    if len(resource) != 0x20000 or resource[8:12] != b"KNLT":
        raise ValueError("expected a 128 KiB BIN/136 resource with a KNLT header")
    length, = struct.unpack_from("<I", resource, 0x18)
    if length != expected_length or not 0x20 <= length <= len(resource):
        raise ValueError(f"unexpected KNLT image length {length:#x}")
    image = resource[:length]
    crc, = struct.unpack_from("<I", image, length - 4)
    if crc != expected_crc or crc != (~zlib.crc32(image[:-4]) & 0xFFFFFFFF):
        raise ValueError(f"invalid image CRC {crc:#010x}")
    if any(value != 0xFF for value in resource[length:]):
        raise ValueError("unexpected data past the KNLT image")
    return image, crc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build" / "stock")
    parser.add_argument("updater", type=Path)
    args = parser.parse_args()

    report = {}
    images = {}
    for version, (name, exe_hash, resource_hash, image_hash, length, expected_crc) in BASELINES.items():
        exe = args.updater.read_bytes()
        verify_hash(exe, exe_hash, version + " EXE")
        resource, offset, rva = extract_resource(exe)
        verify_hash(resource, resource_hash, version + " resource")
        image, crc = verify_image(resource, length, expected_crc)
        verify_hash(image, image_hash, version + " image")
        images[version] = (image, resource)
        report[version] = {
            "source": name,
            "exe_sha256": exe_hash,
            "pe_resource": "BIN/136/2052",
            "pe_resource_rva": f"{rva:#x}",
            "pe_resource_offset": f"{offset:#x}",
            "resource_sha256": resource_hash,
            "resource_bytes": len(resource),
            "image_sha256": image_hash,
            "image_bytes": len(image),
            "crc32_complement": f"{crc:#010x}",
            "trailing_ff_bytes": len(resource) - len(image),
        }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for version, (image, resource) in images.items():
        for file_name, data in ((f"{version}.bin", image), (f"{version}.resource.bin", resource)):
            path = args.output_dir / file_name
            try:
                with path.open("xb") as output:
                    output.write(data)
            except FileExistsError:
                if path.read_bytes() != data:
                    raise ValueError(f"output already exists with different bytes: {path}") from None
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
