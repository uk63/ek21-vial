# Building from source

## Obtain the inputs

Request the legacy CS7385-V0102 updater and matching USB VIA definition from [EPOMAKER support](https://epomaker.com/blogs/via-json/epomaker-ek21-json). The vendor directs buyers before July 4, 2025 to support for the earlier JSON. For a purchase on the boundary date or an uncertain board revision, ask support. Availability of the exact legacy updater and JSON is unconfirmed. A current download may be incompatible. Use the file digests below as the deciding check. Extract archives outside the checkout. Do not run the updater or reformat the JSON.

| Input | SHA-256 |
| --- | --- |
| `EPOMAKER-EK21-CS7385-V0102-20240822.exe` | `35f5ba4d03ec2716ec3616badde1ef45de8ce8526f82b6fdc06b6666f03cd99d` |
| `EPOMAKER-EK21-USB.JSON` | `11ed5e4b6aeeca13380b996b1fc02d9428ba619c5d2f4fe1e758fc189a84d74b` |
| Extracted `V0102.bin` | `0e61f38294ace0201d85aea83f6d13eefa4bf8d927c111d9706a2c029a7a5a6e` |

## Prepare the host

Use CPython 3.13.14 with pip, venv, lzma and zlib for the reference build. The scripts use Python 3.10+ syntax. Other Python versions are unverified. Setup uses curl, tar with XZ support and the tool versions in [third-party notices](../THIRD_PARTY.md).

| Host | Tool execution | Evidence |
| --- | --- | --- |
| macOS arm64 | Blink without JIT, Debian x86-64 loader and private libz adjusted for 16 KiB pages | Rebuilt with cached, verified archives. Requires command line developer tools including ar, make and a C compiler. |
| Linux x86-64 | Native Linux executables, requires compatible glibc and libz | Implemented, unverified |
| Other hosts | Rejected by setup and tool runner | No verified build path |

From the repository root, substitute your paths and choose any virtual environment location. No activation path is built into the tools.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r tools/requirements.txt
UPDATER='/path/to/EPOMAKER-EK21-CS7385-V0102-20240822.exe'
LAYOUT='/path/to/EPOMAKER-EK21-USB.JSON'
python tools/run_tests.py
python tools/setup_tc32.py
```

Setup downloads missing archives into `build/toolchain`, checks SHA-256 before extraction and verifies the five TC32 executables. Set `TC32_ROOT` before setup and build to use a dedicated trusted directory containing `tc32/` and, on macOS, the runtime. For offline setup, prefill it with the archives named in [setup_tc32.py](../tools/setup_tc32.py). If a URL disappears, obtain the exact archive from its publisher. Stop on a mismatch. A system `gmake` takes precedence over the fallback GNU Make build.

## Verify, generate and build

```sh
python tools/extract_firmware.py "$UPDATER"
python tools/definition.py "$LAYOUT"
python tools/build.py vial "$LAYOUT"
python tools/build.py mod-tap "$LAYOUT"
python tools/run_tests.py --require-build
```

Extraction uses pefile to verify a unique BIN/136/2052 resource, its hash, 128 KiB size, KNLT header, length, CRC, erased tail and final digest. It refuses conflicting existing output. If you already have the exact verified image, both builders accept `--stock PATH`. The full test suite expects the default extracted file.

The standalone definition command checks the source and writes JSON, XZ and a C include to `build/definition/`. Each build regenerates them. Run the two builds sequentially. The target directories are `build/vial/` and `build/mod-tap/`. Each contains the image named in [validation](validation.md), a manifest and `payload/` with the ELF, map, local includes and disassembly.

Tests without artifacts skip integration cases. The strict command fails on any skip. Compare the final digests before use. After a failed build, treat any existing outputs as stale. Keep the entire build directory private. No command on this page opens HID or initiates a device transfer.

## Reproduction checklist

- Start in a fresh source tree. The [pinned pefile requirement](../tools/requirements.txt) is needed for EXE extraction. The host tests alone use the standard library. Only physical USB operations require the separate hidapi binding.
- The default extraction directory is `build/stock/`. It contains `V0102.bin` and `V0102.resource.bin`. To change it, pass `--output-dir DIR` to the extractor and `--stock DIR/V0102.bin` to each build. Keep the default for the strict test suite.
- `UPDATER` and `LAYOUT` are shell variables passed as arguments. Export `TC32_ROOT` to override the tool directory across commands. Use a trusted location. Archive hashes and compiler checks do not authenticate every previously installed host executable.
- Compare `image_sha256`, `image_bytes`, `project_version` and `stock_sha256` in each manifest with the expected values. On macOS run `shasum -a 256 build/vial/*.bin build/mod-tap/*.bin`. If either hash differs, stop before transfer and check the input, Python, compression library and tool versions.
