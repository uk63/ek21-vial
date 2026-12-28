import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from unittest.mock import patch

import flash
import transfer as host
import ota
import usb


def make_tiny_stock_image():
    # Minimal valid framing for run_transfer unit tests (header + 2 blocks + CRC32).
    # Note: image length = 36 bytes (36 % 16 == 4).
    body = bytearray(32)
    body[8:12] = b"KNLT"
    body[0x18:0x1C] = (36).to_bytes(4, "little")
    crc = ota.crc32(bytes(body))
    return bytes(body) + crc.to_bytes(4, "little")


class Ek21OtaHostTests(unittest.TestCase):
    def test_dry_run_stock_and_faults(self):
        image = make_tiny_stock_image()
        expected_cases = {
            "none": ("completion_unconfirmed", 5, 0),
            "disconnect": ("disconnected", 3, 0),
            "missing_ack": ("response_unknown", 3, 0),
            "wrong_ack": ("unexpected_index", 3, 0),
            "receiver_abort": ("receiver_aborted", 3, 0),
            "readback": ("receiver_aborted", 3, 0),
            "finish_unknown": ("completion_unconfirmed", 5, 0),
        }
        for fault, (status, attempts, retries) in expected_cases.items():
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as tmp:
                jpath = Path(tmp) / "journal.jsonl"
                transport = host.OfflineModelTransport(active_bank=0, fault=fault, fault_index=1)
                journal = host.DurableJournal(jpath)
                try:
                    res = host.run_transfer(image, transport, journal)
                finally:
                    journal.close()
                    transport.close()
                self.assertEqual((res["status"], res["attempted_reports"], res["retry_count"]),
                                 (status, attempts, retries))
                records = [json.loads(line) for line in jpath.read_text(encoding="utf-8").splitlines()]
                self.assertEqual(records[0]["event"], "session_start")
                self.assertEqual(records[-1]["event"], "session_end")
                self.assertEqual(records[-1]["status"], status)
                seqs = [r["seq"] for r in records]
                self.assertEqual(seqs, list(range(1, len(records) + 1)))

    def test_journal_failure_stops_immediately(self):
        image = make_tiny_stock_image()
        with tempfile.TemporaryDirectory() as tmp:
            jpath = Path(tmp) / "journal.jsonl"
            transport = host.OfflineModelTransport(active_bank=0, fault="none")

            def fail_on_first_intent(record):
                if record["event"] == "intent":
                    raise OSError("disk full")

            journal = host.DurableJournal(jpath, on_write=fail_on_first_intent)
            try:
                res = host.run_transfer(image, transport, journal)
            finally:
                journal.close()
                transport.close()
            self.assertEqual(res["status"], "journal_failed")
            self.assertEqual(res["attempted_reports"], 0)

    def test_live_requires_confirmation_and_fresh_plan(self):
        digest = flash.IMAGES["vial"][1]
        plan = dict(variant="vial", image_sha256=digest, attachment="test", max_attempts=1,
                    expires_at_utc=(datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat())
        flash.check_plan(plan, "vial", digest, True)
        with self.assertRaisesRegex(ValueError, "confirm-live"):
            flash.check_plan(plan, "vial", digest, False)
        for change in (dict(variant="mod-tap"), dict(image_sha256=""), dict(attachment=None),
                       dict(max_attempts=2), dict(expires_at_utc="2000-01-01T00:00:00+00:00")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                flash.check_plan({**plan, **change}, "vial", digest, True)

    def test_connection_recheck(self):
        record = (0x5055, 0x0102, "EPOMAKER EK21", 1)
        token = usb.attachment([record])
        for records in ([], [record, record], [record, (0x5088, None, None, None)],
                        [(*record[:3], None)], [(0x5055, 0x0100, *record[2:])]):
            with self.assertRaises(ValueError):
                usb.attachment(records)
        with patch.object(usb, "usb_inventory", return_value=[(*record[:3], 2)]), \
                patch.object(usb, "HidapiTransport") as device, self.assertRaises(ValueError):
            usb.open_checked(token, False)
        device.assert_not_called()

    def test_live_without_plan_stops_before_hid(self):
        with patch.object(usb, "open_checked") as device, patch("sys.stderr"), \
                self.assertRaises(SystemExit) as error:
            flash.main(["vial", "--mode", "live", "--confirm-live-transfer"])
        self.assertEqual(error.exception.code, 2)
        device.assert_not_called()

    def test_default_is_offline(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(usb, "open_checked") as device, \
                patch.object(usb, "usb_inventory") as inventory, patch("builtins.print"), \
                patch.object(flash, "load_image", return_value=(make_tiny_stock_image(), "")):
            args = ["vial", "--journal", str(Path(tmp) / "log")]
            self.assertEqual(flash.main(args), 0)
            with self.assertRaises(FileExistsError):
                flash.main(args)
        device.assert_not_called()
        inventory.assert_not_called()

    def test_single_use_plan_with_mock_transport(self):
        digest = flash.IMAGES["vial"][1]
        with tempfile.TemporaryDirectory() as tmp, patch.object(ota, "ROOT", Path(tmp)), \
                patch.object(usb, "usb_inventory", return_value=[(0x5055, 0x0102, "EPOMAKER EK21", 1)]), \
                patch.object(usb, "ota_path"), patch("builtins.print"), \
                patch.object(usb, "open_checked", return_value=host.OfflineModelTransport()) as device, \
                patch.object(flash, "load_image", return_value=(make_tiny_stock_image(), digest)):
            (Path(tmp) / "build").mkdir()
            args = ["vial", "--plan", str(Path(tmp) / "plan"), "--mode"]
            self.assertEqual(flash.main(args + ["prepare"]), 0)
            live = args + ["live", "--confirm-live-transfer", "--journal"]
            self.assertEqual(flash.main(live + [str(Path(tmp) / "first")]), 0)
            with self.assertRaises(FileExistsError):
                flash.main(live + [str(Path(tmp) / "second")])
            device.assert_called_once()
