"""Simulate OTA by default. Live USB transfers require a fresh local plan."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path

from image import IMAGE_SHA256, SDK_IMAGE_LIMIT
import ota
import transfer
import usb

IMAGES = {
    "vial": ("V0102-vial-v6", "bfc9613bbacfaa0197c2bd7f7bbcb81db2b932445c2baf25508ddced32a83805"),
    "mod-tap": ("V0102-vial-v6-mt", "6bd3b0b69f9d2ac4b40d517e36763c43e71aab679ab790256e54ae7446f7026a"),
}


def load_image(variant):
    target, _ = IMAGES[variant]
    folder = ota.ROOT / "build" / variant
    manifest = json.loads((folder / "manifest.json").read_text())
    image = (folder / (target + ".bin")).read_bytes()
    if (manifest["target"] != target or manifest["stock_sha256"] != IMAGE_SHA256
            or len(image) > SDK_IMAGE_LIMIT):
        raise ValueError("unexpected image target, stock input or size")
    ota.validate_stock(image, {**manifest, "crc32_complement": manifest["image_crc32_complement"]})
    return image, manifest["image_sha256"]


def check_plan(plan, variant, digest, confirmed):
    if not confirmed:
        raise ValueError("missing --confirm-live-transfer")
    if (plan.get("variant") != variant or plan.get("image_sha256") != digest
            or digest != IMAGES[variant][1] or not plan.get("attachment")
            or type(plan.get("max_attempts")) is not int or plan["max_attempts"] != 1):
        raise ValueError("transfer plan or image mismatch")
    expiry = datetime.fromisoformat(plan["expires_at_utc"])
    if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
        raise ValueError("expired or invalid transfer plan")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=IMAGES)
    parser.add_argument("--mode", choices=("dry-run", "prepare", "live"), default="dry-run")
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--confirm-live-transfer", action="store_true")
    parser.add_argument("--non-exclusive", action="store_true", help="macOS HID open mode")
    parser.add_argument("--active-bank", type=lambda v: int(v, 0), choices=(0, ota.BANK_SIZE), default=0)
    parser.add_argument("--timeout-ms", type=int, default=transfer.DEFAULT_TIMEOUT_MS)
    args = parser.parse_args(argv)
    if args.timeout_ms <= 0:
        parser.error("timeout must be positive")
    if args.mode == "live" and not args.confirm_live_transfer:
        parser.error("missing --confirm-live-transfer")
    if args.mode != "dry-run" and not args.plan:
        parser.error("a local --plan path is required")
    if args.mode != "prepare" and not args.journal:
        parser.error("a new --journal path is required")

    image, digest = load_image(args.variant)
    if args.mode == "prepare":
        if digest != IMAGES[args.variant][1]:
            raise ValueError("live transfer requires a reference image")
        plan = dict(variant=args.variant, image_sha256=digest, max_attempts=1,
                    attachment=usb.attachment(usb.usb_inventory()),
                    expires_at_utc=(datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat())
        usb.ota_path()
        with args.plan.open("x") as stream:
            json.dump(plan, stream, indent=2)
        print(f"Prepared {args.variant} {digest}. No reports sent.")
        return 0

    if args.mode == "live":
        raw = args.plan.read_bytes()
        plan = json.loads(raw)
        check_plan(plan, args.variant, digest, args.confirm_live_transfer)
        # Exclusive creation consumes the plan before any HID writes.
        identity = json.dumps(plan, sort_keys=True).encode()
        receipt = ota.ROOT / "build" / ("used-" + hashlib.sha256(identity).hexdigest())
        receipt.touch(exist_ok=False)
    journal = transfer.DurableJournal(args.journal)
    try:
        if args.mode == "live":
            transport = usb.open_checked(plan["attachment"], args.non_exclusive)
        else:
            transport = transfer.OfflineModelTransport(active_bank=args.active_bank)
        try:
            result = transfer.run_transfer(image, transport, journal, args.timeout_ms,
                                           {"mode": args.mode, "variant": args.variant})
        finally:
            transport.close()
    finally:
        journal.close()
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "completion_unconfirmed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
