# EK21-Vial

An experimental, source-only patch for the **legacy Telink TC32 EPOMAKER EK21, CS7385-V0102**. Build locally from your own stock firmware and USB layout. The patch adds Vial v6 while keeping the vendor keyboard, key storage, USB, Bluetooth and 2.4 GHz routines. This independent project has no affiliation with EPOMAKER, Telink or Vial.

**Do not use on a QMK EK21, CS8E60-V0100, EK21-X or any unidentified revision.** A failed update can permanently disable the keypad. The current live CLI has only been tested offline. Independent recovery and restoration to stock remain unverified.

## What works

| Feature | Evidence |
| --- | --- |
| Four layers, rotary encoder, custom wireless shortcuts | Earlier wired USB tests with Vial Desktop and [Vial Web](https://vial.rocks/) |
| `vial` | Basic Vial image. Use this if you do not need dual-role keys. |
| `mod-tap` | Adds [Mod-Tap and Layer-Tap](docs/mod-tap.md) with a 165 ms hold threshold. Tap, hold, interruption and layer changes observed on hardware. |
| Bluetooth and 2.4 GHz | Stock routines retained. Vial editing and firmware updates over either link are unverified. |

The [validation record](docs/validation.md) distinguishes prior device observations from byte comparisons for the current images.

## Quick start

1. Confirm [compatibility](docs/compatibility.md), including the board, wired USB `320F:5055`, product and revision `0102`. Other products share this USB ID.
2. For a device-free check, run `python3 -BS tools/run_tests.py` from the repository root with Python 3.13. Expect **10 passes and 8 integration skips**. No updater, HID package or compiler is required.
3. To build, follow [host setup and input verification](docs/building.md). The reference host is macOS arm64 with CPython 3.13.14 and the pinned TC32 tools. Linux x86-64 firmware builds are unverified.

After activating the environment and setting `UPDATER` and `LAYOUT` to the exact local files in the guide, run these commands from the repository root.

```sh
python -m pip install --require-hashes -r tools/requirements.txt
python tools/setup_tc32.py
python tools/extract_firmware.py "$UPDATER"
python tools/build.py vial "$LAYOUT"
python tools/build.py mod-tap "$LAYOUT"
python tools/run_tests.py --require-build
```

Compare both [image hashes](docs/validation.md). Read [recovery limits](docs/recovery.md) before the [installation and simulation guide](docs/installation.md). The commands above never access a keypad.

## Known limitations

The patch reports VIA 9. Clients requiring VIA 11 are incompatible. Full QMK settings are unavailable. Vial reports unlocked without a physical unlock challenge. Use only trusted hosts and sites. A successful transfer simulation cannot establish boot or recovery.

## Technical documentation

- [Hardware, patch design and key storage](docs/architecture.md) · [Memory map](docs/memory-map.md)
- [USB HID, VIA, Vial and update protocols](docs/protocol.md) · [Dual-role keys](docs/mod-tap.md)
- [Project version](VERSION) · [Change log and release policy](CHANGELOG.md)

## Contributing

For issues, include the board revision, stock firmware version, project version, variant, host OS and architecture, Python version, reproduction steps, expected and actual results. Identify simulations and device observations separately. Redact local paths, identifiers and personal mappings. Never attach vendor files, generated definitions, images, dumps, plans or raw logs.

Keep pull requests focused. Explain the source and license of contributed material and any effect on image hashes. Run the [offline tests](docs/validation.md) and report passes, skips and untested paths. No hardware write is required to contribute.

## Third-party rights and license

The [MIT license](LICENSE) applies only to original contributions the contributors have the right to license. See [third-party notices](THIRD_PARTY.md) for sources, dependencies and unresolved rights. Obtain authorized inputs from the vendor. Keep stock assets, generated includes, layouts and combined images private.

## Disclaimer

No warranty or manufacturer support is provided. Verify your rights and hardware before use. If you cannot accept loss of the device or its settings, stop after simulation.
