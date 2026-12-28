# Validation

## Reproducible offline results

A clean source export and a fresh Python 3.13.14 environment on macOS arm64 reproduced both reference images using the [pinned inputs](building.md). Toolchain setup used locally cached archives with digest checks. New downloads from every upstream mirror were not tested.

| File | Payload bytes | Image bytes | CRC32 complement |
| --- | ---: | ---: | --- |
| V0102.bin | — | 115,220 | 0x2c784cc8 |
| V0102-vial-v6.bin | 1,740 | 116,964 | 0x03082914 |
| V0102-vial-v6-mt.bin | 2,544 | 117,764 | 0x18850c71 |

Both combined images matched their respective reference builds byte for byte. SHA-256 values are listed below.

```text
bfc9613bbacfaa0197c2bd7f7bbcb81db2b932445c2baf25508ddced32a83805  V0102-vial-v6.bin
6bd3b0b69f9d2ac4b40d517e36763c43e71aab679ab790256e54ae7446f7026a  V0102-vial-v6-mt.bin
ff8f53b10c760359f7bf4b874d52c6e94623d0aa9201463c275c9efe0db240b9  definition_v6.json
ee48d0595e5784f8003762cd6903083c82e4b7688167201cf4db7e982da783a0  definition_v6.xz
```

Run `python tools/run_tests.py --require-build` after both builds. All 18 tests passed. Checks cover input rejection, branch encoding, image size, CRC, hook bytes, descriptors, definition round trip (1,344 bytes to 448 bytes), disassembly, both modeled bank directions, transfer failures and mocked USB safeguards. Without build outputs, 10 tests run and 8 skip. The MT dry run attempted 7,363 reports with zero retries and ended at `completion_unconfirmed`.

## Source tests in GitHub Actions

The [workflow](../.github/workflows/offline.yml) runs `python -BS tools/run_tests.py` on a clean Ubuntu runner using Python 3.13 and the standard library. It checks for **10 passes and 8 skips**. The skipped tests cover the stock size limit, two image and bank checks, two image and manifest checks, two disassembly checks and the definition round trip. Review both counts when modifying the suite.

A green job covers the source tests only. CI does not obtain vendor inputs, build or publish firmware, or access a keypad. Run both builds and the strict command locally for all 18 tests. The shell step was exercised locally. A hosted run and Linux firmware builds are unverified.

## Prior hardware observations

- Wired Vial Desktop and Web recognized the layout, encoder and custom keys. VIA 9 and Vial 6 responded. Buffer reads at offsets 84, 168 and 252 returned valid data across the layer-read sequence. Ordinary and custom key writes round-tripped. A Tab to Escape change persisted across reconnection.
- Encoder 0 on layer 0 read and wrote ordinary keys. MT tap, hold and interruption worked. LT switched to layers 1–3 and returned on release.
- Transfer records for the listed hashes confirmed data through index 7310 (vial) and 7360 (mod-tap), then recorded disconnection. A disconnect alone cannot establish boot. Detailed wired functional observations span builds, including an earlier 116,964-byte vial image with a 444-byte compressed definition.
- Stock USB and awake receiver probes returned VIA 11 and default responses to Vial queries. A receiver probe with the keypad off timed out. The stock BLE service listing exposed device information, battery and a vendor service. No HID service appeared in that host listing.

## Unverified

No hardware was accessed during this comparison. The revised live CLI has only been tested with simulations and mocks. Linux firmware builds, Vial editing over Bluetooth or the 2.4 GHz receiver, media/custom encoder assignments, worst-case stack use, interrupted-update recovery and SWS restoration remain unverified. A byte match establishes firmware identity only.
