"""V0102 image invariants and TC32 call encoding."""

import hashlib
import struct
import zlib

IMAGE_SHA256 = "0e61f38294ace0201d85aea83f6d13eefa4bf8d927c111d9706a2c029a7a5a6e"
IMAGE_LENGTH = 0x1C214
HEADER_LENGTH = 0x18
CONTINUATION_SHA256 = "d297c05eb979c49cbe026b3d6cfb4d47f4450668ee892b3bb29904758f3f476f"
HOOK = 0x1099C
RESUME = 0x109A4
SDK_IMAGE_LIMIT = 0x1F000  # B87 SDK guidance for alternating 128 KiB banks.
PAYLOAD_START = IMAGE_LENGTH - 4


def crc(data):
    return zlib.crc32(data) ^ 0xFFFFFFFF


def validate_stock(stock):
    if len(stock) != IMAGE_LENGTH or hashlib.sha256(stock).hexdigest() != IMAGE_SHA256:
        raise ValueError("stock V0102 image length or SHA-256 mismatch")
    if (stock[8:12] != b"KNLT" or int.from_bytes(stock[0x18:0x1C], "little") != len(stock)
            or int.from_bytes(stock[-4:], "little") != crc(stock[:-4])
            or hashlib.sha256(stock[HOOK:RESUME + 4]).hexdigest() != CONTINUATION_SHA256):
        raise ValueError("unexpected V0102 header, CRC, hook or continuation instructions")


def long_call(source, target):
    delta = target - (source + 4)
    if not -(1 << 22) <= delta < (1 << 22) or delta & 1:
        raise ValueError("TC32 long call target out of range or unaligned")
    first = 0x9000 | ((delta >> 12) & 0x7FF)
    second = 0x9800 | ((delta >> 1) & 0x7FF)
    return struct.pack("<2H", first, second)
