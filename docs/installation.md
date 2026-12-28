# Installation

**This USB transfer procedure has only been tested with simulated devices.** Earlier firmware transfers and wired editing were observed with different host tooling. The current CLI has never been verified on hardware. An interrupted or incompatible update can permanently disable the keypad. Independent recovery is unproven. If you cannot identify the exact hardware or accept the [recovery limits](recovery.md), stop after simulation.

1. Verify [compatibility](compatibility.md), save the current layout and obtain a recovery option for your exact board. Save all four layers, encoder directions and custom assignments privately. Record any settings the export omits. A keymap export cannot restore firmware, pairing data, calibration or manufacturing data. If recovery is uncertain, use simulation only.
2. Follow [building](building.md) and compare both hashes with [validation](validation.md). Select `mod-tap` for dual-role keys or substitute `vial` throughout for the basic image.
3. Simulate a transfer with no device attached. Each journal requires a new path.

```sh
python tools/flash.py mod-tap --journal build/simulation.jsonl
```

The simulation should end with `completion_unconfirmed` after the final data acknowledgement. A different result requires investigation before proceeding.

## Optional live USB operation

Install the Python binding separately with `python -m pip install hidapi==0.15.0`. Close keyboard utilities and browser HID tabs. Use stable power and a direct data cable. Connect exactly one wired EK21 and disconnect any 2.4 GHz dongle. USB inventory uses macOS ioreg or Linux sysfs. Other systems are rejected.

The following command checks descriptors and records the current USB attachment and reference image digest in a new local file. It sends no firmware reports.

```sh
python tools/flash.py mod-tap --mode prepare --plan build/transfer.json
```

Check the printed hash. Leave the keypad connected. The plan expires after ten minutes and is consumed on an attempted live run. The local receipt helps prevent accidental reuse in this checkout. It provides no security against modification of local files.

**Only the next command writes firmware.** It rechecks the attachment before and after opening the OTA interface. Do not suspend the host or disconnect the cable during transfer.

```sh
python tools/flash.py mod-tap --mode live --plan build/transfer.json \
  --journal build/transfer.jsonl --confirm-live-transfer
```

The default timeout is 1,000 ms per read (`--timeout-ms`). Use `--active-bank 0x20000` only to simulate the opposite bank direction. This option cannot select a physical bank. On macOS, `--non-exclusive` requests shared HID access if required. Stop if identification fails. Never retry automatically. Keep journals private.

## Verify the device

A zero exit code indicates an unconfirmed finish. Wait for USB re-enumeration. Reopen Vial and check the four layers, encoder, normal typing and the desired dual-role behavior. Save a reversible mapping, reconnect and confirm persistence. If anything is unexpected, follow [recovery](recovery.md).
