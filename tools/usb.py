"""Platform-specific USB inventory and HID transport for explicit live transfers."""

import hashlib
import json
from pathlib import Path
import plistlib
import subprocess
import sys

import ota
from transfer import TransportError

MAX_REPORT_READ = 64


def usb_inventory():
    """One record per physical USB device. Never export other devices or their IDs."""
    records = []
    if sys.platform == "darwin":
        raw = subprocess.check_output(["/usr/sbin/ioreg", "-a", "-l", "-p", "IOUSB", "-w", "0"],
                                      timeout=20, stderr=subprocess.DEVNULL)
        tree = plistlib.loads(raw)
        nodes = [tree] if isinstance(tree, dict) and "IORegistryEntryChildren" in tree else tree
        if not isinstance(nodes, list) or not nodes:
            raise ValueError("empty IOUSB registry")
        while nodes:
            node = nodes.pop()
            nodes.extend(node.get("IORegistryEntryChildren", ()))
            if node.get("idVendor") == 0x320F and node.get("idProduct") in (0x5055, 0x5088):
                records.append((node["idProduct"], node.get("bcdDevice"), node.get("USB Product Name"),
                                node.get("IORegistryEntryID")))
    elif sys.platform.startswith("linux"):
        for dev in Path("/sys/bus/usb/devices").iterdir():
            if not (dev / "idVendor").is_file():
                continue
            vendor = int((dev / "idVendor").read_text(), 16)
            pid = int((dev / "idProduct").read_text(), 16)
            if vendor == 0x320F and pid in (0x5055, 0x5088):
                product = dev / "product"
                attachment = (dev.name, (dev / "devnum").read_text().strip())
                records.append((pid, int((dev / "bcdDevice").read_text(), 16),
                                product.read_text().strip() if product.exists() else None, attachment))
    else:
        raise ValueError("physical inventory supported on macOS and Linux")
    return records



def attachment(records):
    if len(records) != 1 or records[0][:3] != (0x5055, 0x0102, "EPOMAKER EK21"):
        raise ValueError("require one wired EK21 V0102 and no dongle")
    token = records[0][3]
    if not token:
        raise ValueError("missing USB attachment identity")
    return hashlib.sha256(json.dumps(token).encode()).hexdigest()


def ota_path():
    import hid

    matches = [d for d in hid.enumerate(0x320F, 0x5055)
               if (d["usage_page"], d["usage"]) == (0xFF1C, 0x92)]
    if len(matches) != 1 or matches[0].get("release_number") != 0x0102 or (
            matches[0].get("product_string") != "EPOMAKER EK21"):
        raise ValueError("OTA interface identity is ambiguous or incorrect")
    return matches[0]["path"]


def open_checked(expected, non_exclusive):
    if attachment(usb_inventory()) != expected:
        raise ValueError("USB attachment changed")
    device = HidapiTransport(ota_path(), non_exclusive)
    try:
        if attachment(usb_inventory()) != expected:
            raise ValueError("USB attachment changed during open")
        return device
    except BaseException:
        device.close()
        raise


class HidapiTransport:
    """Thin live hidapi wrapper. Imported lazily so offline tests need no hidapi."""

    def __init__(self, device_path: bytes | str, non_exclusive: bool = False) -> None:
        import ctypes
        import hid  # type: ignore[import-not-found]

        self._hid = hid
        self.non_exclusive = non_exclusive
        if non_exclusive and sys.platform == "darwin":
            lib = ctypes.CDLL(hid.__file__)
            lib.hid_darwin_set_open_exclusive.argtypes = [ctypes.c_int]
            lib.hid_darwin_set_open_exclusive(0)
        self._dev = hid.device()
        path_bytes = device_path.encode() if isinstance(device_path, str) else device_path
        self._dev.open_path(path_bytes)
        self._dev.set_nonblocking(0)

    def write_report(self, report: bytes) -> None:
        if len(report) != ota.REPORT_SIZE:
            raise ValueError(f"expected {ota.REPORT_SIZE}-byte report, got {len(report)}")
        try:
            written = self._dev.write(report)
        except OSError as exc:
            raise TransportError(f"hid write failed: {exc}") from exc
        if written != len(report):
            raise TransportError(f"short hid write: {written}/{len(report)}")

    def read_report(self, timeout_ms: int) -> bytes | None:
        try:
            data = self._dev.read(MAX_REPORT_READ, timeout_ms)
        except OSError as exc:
            raise TransportError(f"hid read failed: {exc}") from exc
        if not data:
            return None
        return bytes(data)

    def close(self) -> None:
        try:
            self._dev.close()
        except OSError:
            pass
