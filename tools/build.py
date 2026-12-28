"""Build one Vial v6 variant offline from user-supplied V0102 inputs."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

from definition import write_definition
from image import PAYLOAD_START, HEADER_LENGTH, SDK_IMAGE_LIMIT, crc, long_call, validate_stock
from build_tc32 import CC1, ROOT, elf_entry_and_size, tool_command


HOOKS = {
    0x1092A: ("0da93f18e55b241c69d39f669f39840e93c7530984c82a39b7a122809cd41fcc", "ek21_vial_entry"),
    0x10948: ("f7ac6b577b44a02695b078b53825e5ab0c391f48245392b81bff314ca9cb2dac", "ek21_usb_direct"),
    0x10994: ("382d65ad377e35bd09d3fe0f1f254d3854d1ce19c2d505dbc0a0fa086fcfb57d", "ek21_dispatch"),
    0x13516: ("a2c9a8b4e041402f923a2a2b45bd30da25420410b54da619cf239992b21a4e4c", "ek21_usb_alt_entry"),
    0x13606: ("1800f0769d4d0442de273bbb8832fcf1d12c5acf4a252aea703b7817dc37b5b9", "ek21_usb_alt_count"),
    0x13660: ("96864c4b037391cc656c318208694747b29cacec106c080405d344a3f56ec65b", "ek21_usb_alt_exit"),
}

SERIAL_HOOK_SITE = 0x131F4
SERIAL_SHA256 = "b7290016b7eb769b73b32dc8f7ff63cb28f78118c63bc06bc8ac990b1d8b5c40"
VIA_VER_SITE = 0x10D2A
VIA_SHA256 = "ca596cbe0f2dd5bcfa7e582659d2caf8dccc86ebe53e53e4d1cc08f42f73ef0f"
VIA_VER_PATCH = "09a3"  # tmovs r3, #9 (returns 0x09 for official Vial GUI / Web)
ISERIAL_BYTE_OFFSET = 0x1C0B0
TC32_NOP = struct.pack("<H", 0x06C0)


def decode_call(site, call):
    first, second = struct.unpack("<HH", call)
    if first >> 11 != 0x12 or second >> 11 != 0x13:
        raise ValueError("not a TC32 long call")
    delta = ((first & 0x7FF) << 12) | ((second & 0x7FF) << 1)
    if delta & 0x400000:
        delta -= 0x800000
    return site + 4 + delta


MT_HOOKS = {
    0x00F96E: ("2b42b6d441e289472495b92a5162fac5877439bfdb99020d1f10964f64625503", "ek21_mt_hook"),
    0x00FA7E: ("2b42b6d441e289472495b92a5162fac5877439bfdb99020d1f10964f64625503", "ek21_mt_hook"),
    0x00FEB6: ("9c4ff62c5d99f0d21dbffe51a0773d790367147cd00613a15a9921512a8ff3d9", "ek21_mt_scan_tick"),
}



def build_payload(output, definitions, stock, mod_tap):
    output.mkdir(parents=True, exist_ok=True)
    firmware = ROOT / "firmware"
    # Only position-independent instruction pairs can be restored verbatim.
    for site in (0x10948, 0x13606, 0x13660, 0xf96e):
        operands = ", ".join(hex(b) for b in stock[site:site + 4])
        (output / f"restore_{site:x}.inc").write_text(f".byte {operands}\n")

    def run(tool, *args, stdout=None):
        subprocess.run(tool_command(tool, *args), check=True, cwd=output, stdout=stdout)

    modules = ["vial_v6", "hid_rx"]
    flags = []
    symbols = ["--defsym", f"EK21_LOAD={PAYLOAD_START:#x}", "--defsym", "ek21_stock_flash_read=0xd388"]
    if mod_tap:
        modules.append("mod_tap")
        flags = ["--defsym", "MOD_TAP=1"]
        symbols.extend(["--defsym", "ek21_stock_send_key=0xead8", "--defsym", "ek21_stock_poll=0xf680"])
    for name in modules:
        run(CC1, "-quiet", "-std=c99", "-Os", "-fno-jump-tables", "-ffreestanding",
            "-fno-builtin", "-Wall", "-Wextra", "-Werror", "-I", definitions,
            "-o", name + ".s", firmware / (name + ".c"))
        run("bin/tc32-elf-as", "-o", name + ".o", name + ".s")
    run("bin/tc32-elf-as", *flags, "-o", "entry.o", firmware / "entry.S")
    run("bin/tc32-elf-ld", *symbols, "-T", firmware / "vial.ld", "-Map", "payload.map",
        "-o", "payload.elf", "entry.o", *(name + ".o" for name in modules))
    run("bin/tc32-elf-objcopy", "-O", "binary", "-j", ".vial", "payload.elf", "payload.bin")
    size = elf_entry_and_size(output / "payload.elf", PAYLOAD_START)
    payload = (output / "payload.bin").read_bytes()
    if len(payload) != size or not payload:
        raise ValueError("invalid TC32 payload size")
    listing = output / "payload.disasm"
    with listing.open("w") as stream:
        run("bin/tc32-elf-objdump", "-d", "payload.elf", stdout=stream)
    return payload, listing.read_text()


def build_image(stock: bytes, payload: bytes, disasm: str, mod_tap: bool):
    address = PAYLOAD_START
    validate_stock(stock)
    if not payload:
        raise ValueError("empty TC32 payload")
    symbols = {name: int(addr, 16) for addr, name in
               re.findall(r"(?m)^([0-9a-f]+) <([a-z0-9_]+)>:$", disasm)}

    end = (address + len(payload) + 15) & ~15
    if end + 4 > SDK_IMAGE_LIMIT:
        raise ValueError(f"Vial image end {end + 4:#x} exceeds SDK_IMAGE_LIMIT {SDK_IMAGE_LIMIT:#x}")

    image = bytearray(stock[:-4])
    image.extend(b"\xff" * (address - len(image)))
    image.extend(payload)
    image.extend(b"\xff" * (end - len(image)))

    hook_info = []
    for site, (original, symbol) in (HOOKS | (MT_HOOKS if mod_tap else {})).items():
        if hashlib.sha256(stock[site:site + 4]).hexdigest() != original:
            raise ValueError(f"unexpected stock bytes at {site:#x}")
        target = symbols[symbol]
        if not address <= target < address + len(payload):
            raise ValueError(f"hook outside payload: {symbol}")
        call = long_call(site, target)
        if decode_call(site, call) != target:
            raise ValueError(f"branch decode mismatch for {symbol}")
        image[site:site + 4] = call
        hook_info.append({
            "site": hex(site),
            "original_sha256": original,
            "patched": call.hex(),
            "symbol": symbol,
            "target": hex(target),
        })

    if hashlib.sha256(stock[SERIAL_HOOK_SITE:SERIAL_HOOK_SITE + 12]).hexdigest() != SERIAL_SHA256:
        raise ValueError(f"unexpected stock bytes at {SERIAL_HOOK_SITE:#x}")
    ser_target = symbols["ek21_usb_serial_desc"]
    if not address <= ser_target < address + len(payload):
        raise ValueError("descriptor hook outside payload")
    ser_call = long_call(SERIAL_HOOK_SITE, ser_target)
    if decode_call(SERIAL_HOOK_SITE, ser_call) != ser_target:
        raise ValueError("branch decode mismatch for ek21_usb_serial_desc")
    ser_patch = ser_call + TC32_NOP * 4
    image[SERIAL_HOOK_SITE:SERIAL_HOOK_SITE + 12] = ser_patch
    hook_info.append({
        "site": hex(SERIAL_HOOK_SITE),
        "original_sha256": SERIAL_SHA256,
        "patched": ser_patch.hex(),
        "symbol": "ek21_usb_serial_desc",
        "target": hex(ser_target),
    })

    if stock[ISERIAL_BYTE_OFFSET] != 0:
        raise ValueError(f"unexpected iSerialNumber byte: {stock[ISERIAL_BYTE_OFFSET]}")
    image[ISERIAL_BYTE_OFFSET] = 3

    if hashlib.sha256(stock[VIA_VER_SITE:VIA_VER_SITE + 2]).hexdigest() != VIA_SHA256:
        raise ValueError(f"unexpected stock bytes at {VIA_VER_SITE:#x}")
    image[VIA_VER_SITE:VIA_VER_SITE + 2] = bytes.fromhex(VIA_VER_PATCH)
    hook_info.append({
        "site": hex(VIA_VER_SITE),
        "original_sha256": VIA_SHA256,
        "patched": VIA_VER_PATCH,
        "symbol": "via_protocol_9",
        "target": "0x09",
    })

    struct.pack_into("<I", image, HEADER_LENGTH, end + 4)
    term_crc = crc(image)
    image.extend(struct.pack("<I", term_crc))
    if len(image) != end + 4:
        raise ValueError("image length mismatch")
    return bytes(image), hook_info, term_crc



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=("vial", "mod-tap"))
    parser.add_argument("definition", type=Path, help="original V0102 USB JSON")
    parser.add_argument("--stock", type=Path, default=ROOT / "build/stock/V0102.bin")
    args = parser.parse_args()
    mod_tap = args.variant == "mod-tap"
    target = "V0102-vial-v6" + ("-mt" if mod_tap else "")
    out = ROOT / "build" / args.variant
    definitions = ROOT / "build/definition"
    stock = args.stock.read_bytes()
    validate_stock(stock)
    write_definition(args.definition, definitions)
    payload, disasm = build_payload(out / "payload", definitions, stock, mod_tap)
    image, hooks, term_crc = build_image(stock, payload, disasm, mod_tap)
    img_path = out / (target + ".bin")
    img_path.write_bytes(image)
    manifest = {
        "schema_version": 2,
        "project_version": (ROOT / "VERSION").read_text().strip(),
        "target": target,
        "stock_sha256": hashlib.sha256(stock).hexdigest(),
        "payload_start": hex(PAYLOAD_START),
        "payload_bytes": len(payload),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "image_path": img_path.name,
        "image_bytes": len(image),
        "image_length_hex": hex(len(image)),
        "image_crc32_complement": hex(term_crc),
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "iserial_offset": hex(ISERIAL_BYTE_OFFSET),
        "iserial_value": 3,
        "hooks": hooks,
    }
    if mod_tap:
        manifest.update(mt_state_ram="0x00847988", tapping_term_ms=165, tap_release_ms=10)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"payload: {len(payload)} bytes (end {PAYLOAD_START + len(payload):#x})")
    print(f"image:   {len(image)} bytes ({len(image):#x}), CRC {term_crc:#010x}")
    print(f"sha256:  {manifest['image_sha256']}")


if __name__ == "__main__":
    main()
