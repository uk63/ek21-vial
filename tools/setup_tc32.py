#!/usr/bin/env python3
"""Install the pinned Telink TC32 toolchain into build/toolchain without system changes."""

import hashlib
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess

from build_tc32 import TOOL_ROOT, TOOLS


def verified_file(name, url, expected):
    path = TOOL_ROOT / name
    if not path.is_file():
        temporary = path.with_suffix(path.suffix + ".download")
        subprocess.run(["curl", "-fLsS", "--retry", "2", "--max-time", "300", "-C", "-",
                        "-o", temporary, url], check=True)
        if hashlib.sha256(temporary.read_bytes()).hexdigest() != expected:
            raise ValueError(f"download hash mismatch: {name}")
        temporary.replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"archive hash mismatch: {path}")
    return path


def extract_tar(archive, folder, strip=False):
    folder.mkdir(parents=True, exist_ok=True)
    command = ["tar", "-xf", archive, "-C", folder]
    if strip:
        command += ["--strip-components=1"]
    subprocess.run(command, check=True)


def extract_deb(archive, folder):
    folder.mkdir(parents=True, exist_ok=True)
    contents = subprocess.check_output(["ar", "-p", archive, "data.tar.xz"])
    subprocess.run(["tar", "-xJf", "-", "-C", folder], input=contents, check=True)


def prepare_blink_libz(libz, output):
    # Blink's fast mapping uses 16 KiB pages on macOS arm64. Adjust only a private
    # copy of this exact Debian library so its LOADs can share host pages.
    raw = bytearray(libz.read_bytes())
    if hashlib.sha256(raw).hexdigest() != "7e2a72b4c4b38c61e6962de6e3f4a5e9ae692e732c68deead10a7ce2135a7f68":
        raise ValueError("unexpected Debian libz ELF")
    header = struct.unpack_from("<16sHHIQQQIHHHHHH", raw)
    phoff, shoff = header[5:7]
    phsize, phnum, shsize, shnum = header[9:13]
    cut, padding = 0x1CC70, 0x1000
    for index in range(phnum):
        entry = phoff + index * phsize
        kind, flags, offset = struct.unpack_from("<IIQ", raw, entry)
        if offset >= cut:
            struct.pack_into("<Q", raw, entry + 8, offset + padding)
        if kind == 1 and flags == 4:
            struct.pack_into("<I", raw, entry + 4, 5)
    for index in range(shnum):
        offset_field = shoff + index * shsize + 24
        offset, = struct.unpack_from("<Q", raw, offset_field)
        if offset >= cut:
            struct.pack_into("<Q", raw, offset_field, offset + padding)
    struct.pack_into("<Q", raw, 40, shoff + padding)
    raw[cut:cut] = bytes(padding)
    if hashlib.sha256(raw).hexdigest() != "145a54d92865cf7dcfca18e8ff06e8b6524f7bf2d511bab9a031950dc5ad3133":
        raise ValueError("Blink-private libz does not match the verified layout")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(raw)


def prepare_macos():
    blink = TOOL_ROOT / "blink-src"
    if not (blink / "o/blink/blink").is_file():
        gmake = shutil.which("gmake") or TOOL_ROOT / "make-src/make"
        if not Path(gmake).is_file():
            makefile = verified_file("make.tar.gz", "https://mirrors.kernel.org/gnu/make/make-4.4.1.tar.gz",
                                     "dd16fb1d67bfab79a72f5e8390735c49e3e8e70b4945a15ab1f81ddb78658fb3")
            extract_tar(makefile, gmake.parent, strip=True)
            subprocess.run(["./configure", "--without-guile", "--disable-nls"], cwd=gmake.parent, check=True)
            subprocess.run(["make", "-j", "6"], cwd=gmake.parent, check=True)
        blink_source = verified_file(
            "blink.tar.gz", "https://codeload.github.com/jart/blink/tar.gz/f006a4fc6f9b8de9272504fdff0dbbe5ce5dc580",
            "e0bad68ba2927a1ca1d53537afee1644e11a1e683d26676a36e5b9b17a63d6af")
        extract_tar(blink_source, blink, strip=True)
        subprocess.run(["./configure", "--disable-jit"], cwd=blink, check=True)
        subprocess.run([gmake, "-j", "6", "o//blink/blink"], cwd=blink, check=True)

    base = "https://deb.debian.org/debian/pool/main/"
    sysroot = TOOL_ROOT / "linux-amd64"
    libc = verified_file("libc6_amd64.deb", base + "g/glibc/libc6_2.36-9%2Bdeb12u14_amd64.deb",
                         "ba4f88f73dbc3ae9055f3c20f4523bfdbaf1ad13ff95e258924f77d20b4fbedf")
    zlib = verified_file("zlib_amd64.deb", base + "z/zlib/zlib1g_1.2.13.dfsg-1_amd64.deb",
                        "d7dd1d1411fedf27f5e27650a6eff20ef294077b568f4c8c5e51466dc7c08ce4")
    extract_deb(libc, sysroot)
    extract_deb(zlib, sysroot)
    prepare_blink_libz(sysroot / "lib/x86_64-linux-gnu/libz.so.1.2.13", TOOL_ROOT / "blink-libs/libz.so.1")


def main():
    host = (platform.system(), platform.machine())
    if host not in (("Linux", "x86_64"), ("Darwin", "arm64")):
        raise SystemExit(f"unsupported TC32 build host: {host}")
    TOOL_ROOT.mkdir(parents=True, exist_ok=True)
    archive = verified_file("tc32_130_Linux.tar.xz", "https://doc.telink-semi.cn/tools/vsc/linux/toolchains/tc32_130_Linux.tar.xz",
                            "2e0b68634c6eca40f660b934665506f6295b03a8fc3c0019aaca19e620de0b59")
    extract_tar(archive, TOOL_ROOT)
    for filename, digest in TOOLS.items():
        path = TOOL_ROOT / "tc32" / filename
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest or not os.access(path, os.X_OK):
            raise ValueError(f"unexpected extracted TC32 tool: {path}")
    if host == ("Darwin", "arm64"):
        prepare_macos()


if __name__ == "__main__":
    main()
