#!/usr/bin/env python3
"""Pinned Telink TC32 toolchain helpers shared by V0102 image builders."""

import hashlib
from pathlib import Path
import os
import platform
import struct


ROOT = Path(__file__).resolve().parent.parent
TOOL_ROOT = Path(os.environ.get("TC32_ROOT", ROOT / "build/toolchain")).expanduser().resolve()
CC1 = "lib/gcc/tc32-elf/4.5.1.tc32-elf-1.5/cc1"
TOOLS = {
    "bin/tc32-elf-as": "4787d1e6ee1284439a470ca9bb9802dd892f2d86a575bc38ce6ffd5cc52ce4e1",
    "bin/tc32-elf-ld": "6a5105f48b9823a1447459dcb6dcb74b393c5bc4884657ee16210409243598b3",
    "bin/tc32-elf-objcopy": "c5af19533455fba5f23b1bdece73af461213a90ac92d6db1250173d574283a9b",
    "bin/tc32-elf-objdump": "8f5c7879a32b82475714d9cef8fbf7bf94d8a685b377ca3c07dc9f6193713f8f",
    CC1: "488c3b2e3d53c96cd5767d814448f80d234d24d2765bc86bac1895c8355e1e0d",
}


def tool_command(tool, *args):
    binary = TOOL_ROOT / "tc32" / tool
    if not binary.is_file() or hashlib.sha256(binary.read_bytes()).hexdigest() != TOOLS[tool]:
        raise ValueError(f"missing or unexpected Telink tool: {binary}")
    host = platform.system(), platform.machine()
    if host == ("Darwin", "arm64"):
        blink = TOOL_ROOT / "blink-src/o/blink/blink"
        lib = TOOL_ROOT / "linux-amd64/lib/x86_64-linux-gnu"
        return [blink, "-L", TOOL_ROOT / "blink-runtime.log", lib / "ld-linux-x86-64.so.2",
                "--library-path", f"{TOOL_ROOT / 'blink-libs'}:{lib}", binary, *args]
    if host != ("Linux", "x86_64"):
        raise ValueError(f"unsupported TC32 build host: {host}")
    return [binary, *args]


def elf_entry_and_size(path, address):
    data = path.read_bytes()
    if data[:7] != b"\x7fELF\x01\x01\x01" or len(data) < 52:
        raise ValueError("expected a little-endian ELF32 TC32 payload")
    kind, machine, _, entry, _, sections, _, _, _, _, section_size, count, _ = struct.unpack_from(
        "<HHIIIIIHHHHHH", data, 16)
    if kind != 2 or machine != 0x8800 or (entry & ~1) != address or section_size != 40:
        raise ValueError(f"unexpected TC32 ELF executable header (machine {machine:#x})")
    allocated = []
    for index in range(count):
        _, section_type, flags, vma, _, size = struct.unpack_from("<6I", data, sections + 40 * index)
        if section_type in (4, 9) and size:
            raise ValueError("linked TC32 payload has unresolved relocations")
        if flags & 2 and size:
            allocated.append((section_type, flags, vma, size))
    if len(allocated) != 1:
        raise ValueError("expected one allocated payload section")
    section_type, flags, vma, size = allocated[0]
    if section_type != 1 or flags != 6 or vma != address:
        raise ValueError("payload must be read-only executable bytes at the link address")
    return size
