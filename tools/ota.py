"""Replay EK21 OTA streams against an in-memory receiver."""

import hashlib
from pathlib import Path
import struct
import zlib


ROOT = Path(__file__).resolve().parents[1]
BANK_SIZE = 0x20000
SECTOR_SIZE = 0x1000
BLOCK_SIZE = 16
REPORT_SIZE = 33
COMMAND_OFFSET = 9
MARKER_OFFSET = 8
START = 0xFF01
FINISH = 0xFF02
WRAPPER = bytes.fromhex("05 00 01 00 00 04 52 28 00")


def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


def crc32(data):
    return zlib.crc32(data) ^ 0xFFFFFFFF


def wrap(body):
    header = bytearray(WRAPPER)
    header[1] = len(body) + 9
    header[3] = len(body) + 7
    header[4] = len(body) + 3
    return (bytes(header) + body).ljust(REPORT_SIZE, b"\0")


def ota_bodies(image):
    yield struct.pack("<H", START)
    padded = image.ljust((len(image) + 15) & ~15, b"\xff")
    for index, offset in enumerate(range(0, len(padded), BLOCK_SIZE)):
        body = struct.pack("<H", index) + padded[offset:offset + BLOCK_SIZE]
        yield body + struct.pack("<H", crc16(body))
    yield struct.pack("<3H", FINISH, index, index ^ 0xFFFF)


def reports(image):
    for body in ota_bodies(image):
        yield wrap(body)


def validate_stock(image, expected):
    size = len(image)
    if not 36 <= size <= BANK_SIZE or size % BLOCK_SIZE != 4:
        raise ValueError("invalid stock image length")
    if struct.unpack_from("<I", image, 0x18)[0] != size or image[8:12] != b"KNLT":
        raise ValueError("invalid stock header")
    recorded_crc = struct.unpack_from("<I", image, size - 4)[0]
    if recorded_crc != crc32(image[:-4]) or recorded_crc != int(expected["crc32_complement"], 16):
        raise ValueError("stock CRC32 mismatch")
    if size != expected["image_bytes"] or hashlib.sha256(image).hexdigest() != expected["image_sha256"]:
        raise ValueError("stock SHA-256 or manifest length mismatch")


class OfflineReceiver:
    """Model the stock happy path, with strict host-side transfer validation."""

    def __init__(self, boot_sel):
        self.stage_base = BANK_SIZE if boot_sel == 0 else 0
        self.active_base = BANK_SIZE - self.stage_base
        self.stage = bytearray(b"\xff" * BANK_SIZE)
        self.active_marker = b"KNLT"
        self.state = "idle"
        self.next_index = 0
        self.terminal_index = None
        self.running_crc = 0
        self.max_written = 0

    def abort(self, reason):
        covered = (self.max_written + SECTOR_SIZE - 1) & -SECTOR_SIZE
        self.stage[:covered] = b"\xff" * covered
        self.state = "aborted"
        raise ValueError(reason)

    def receive(self, report):
        if len(report) != REPORT_SIZE:
            raise ValueError("expected 33-byte HID report")
        length = report[4] - 3
        body = report[COMMAND_OFFSET:COMMAND_OFFSET + length]
        if length not in (2, 6, 20) or report != wrap(body):
            raise ValueError("invalid stock report wrapper")
        return self.receive_body(body)

    def receive_body(self, body):
        """Process the legacy OTA value shared by the HID and ATT transports."""
        length = len(body)
        if length < 2:
            raise ValueError("truncated OTA command or block index")
        index = struct.unpack_from("<H", body)[0]
        if self.state == "idle" and index == START and length == 2:
            self.state = "receiving"
            return self.next_index
        if self.state != "receiving":
            raise ValueError("no active transfer")
        if index == FINISH and length == 6:
            last, inverse = struct.unpack_from("<2H", body, 2)
            if last ^ inverse != 0xFFFF or last != self.terminal_index or last != self.next_index - 1:
                self.abort("invalid finish index or missing image CRC")
            self.state = "ready"
            return None
        if length != 20 or index != self.next_index:
            self.abort("unexpected block sequence or length")
        if crc16(body[:18]) != struct.unpack_from("<H", body, 18)[0]:
            self.abort("block CRC16 mismatch")

        data = body[2:18]
        if index == 1:
            size = struct.unpack_from("<I", data, 8)[0]
            if not 36 <= size <= BANK_SIZE or size % BLOCK_SIZE != 4:
                self.abort("image length exceeds the offline bank limit or is malformed")
            self.terminal_index = size // BLOCK_SIZE
        if index == self.terminal_index:
            if (self.running_crc ^ 0xFFFFFFFF) != struct.unpack_from("<I", data)[0]:
                self.abort("image CRC32 mismatch")
        else:
            self.running_crc = zlib.crc32(data, self.running_crc)
        if index == 0:
            data = data[:MARKER_OFFSET] + b"\xff" + data[MARKER_OFFSET + 1:]
        offset = index * BLOCK_SIZE
        end = offset + BLOCK_SIZE
        self.stage[offset:end] = data
        self.max_written = end
        if self.readback(offset) != data:
            self.abort("staging readback mismatch")
        self.next_index += 1
        return self.next_index

    def readback(self, offset):
        return self.stage[offset:offset + BLOCK_SIZE]

    def commit(self):
        if self.state != "ready":
            raise ValueError("image is not ready to commit")
        self.state = "committing"
        self.stage[MARKER_OFFSET] = 0x4B
        yield self.stage_base + MARKER_OFFSET, "4b"
        self.active_marker = bytes(4)
        self.state = "committed"
        yield self.active_base + MARKER_OFFSET, "00000000"


def finalize(receiver, image_size, expected_sha):
    writes = list(receiver.commit())
    staged_sha = hashlib.sha256(receiver.stage[:image_size]).hexdigest()
    if staged_sha != expected_sha:
        raise ValueError("staged stock image mismatch after commit")
    return {
        "image_sha256": staged_sha,
        "terminal_crc_index": receiver.terminal_index,
        "stage_base": hex(receiver.stage_base),
        "stage_bytes": receiver.max_written,
        "commit_writes": [{"address": hex(address), "hex": data} for address, data in writes],
    }


def replay(image, expected, boot_sel):
    validate_stock(image, expected)
    receiver = OfflineReceiver(boot_sel)
    transcript = hashlib.sha256()
    for count, report in enumerate(reports(image), 1):
        transcript.update(report)
        receiver.receive(report)
    return {
        "offline": True,
        "report_stream_sha256": transcript.hexdigest(),
        "report_count": count,
        **finalize(receiver, len(image), expected["image_sha256"]),
    }
