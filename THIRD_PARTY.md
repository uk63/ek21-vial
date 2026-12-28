# Source and license scope

[MIT](LICENSE) applies only to original EK21-Vial contributions for which the contributors hold the necessary rights. The copyright notice is retained. No third-party source tree, binary toolchain, SDK or Vial application is bundled. Vial and QMK names describe protocol and keycode compatibility.

| External dependency | Origin and terms |
| --- | --- |
| pefile 2024.8.26 | [Python package](https://pypi.org/project/pefile/2024.8.26/), MIT, used for static PE resource access |
| hidapi 0.15.0 | [cython-hidapi](https://pypi.org/project/hidapi/0.15.0/), package offers GPLv3, BSD-style or original terms. Optional USB access only. |
| TC32 130 Linux, cc1 4.5.1.tc32-elf-1.5 | [Telink distribution](https://doc.telink-semi.cn/tools/vsc/linux/toolchains/tc32_130_Linux.tar.xz). External GCC and binutils tools. Complete bundle redistribution terms have not been established. Keep the archive and executables local. |
| Blink f006a4fc6f9b8de9272504fdff0dbbe5ce5dc580 | [Blink](https://github.com/jart/blink/tree/f006a4fc6f9b8de9272504fdff0dbbe5ce5dc580), ISC for the main project. See upstream for component notices. |
| GNU Make 4.4.1 | [GNU Make](https://www.gnu.org/software/make/), GPLv3 or later. Optional local fallback. |
| Debian libc6 2.36-9+deb12u14 | [glibc](https://www.gnu.org/software/libc/), predominantly LGPL-2.1-or-later with individual exceptions in the package copyright file |
| Debian zlib1g 1.2.13.dfsg-1 | [zlib](https://zlib.net/), zlib license. macOS setup adjusts ELF layout in a private runtime copy. |

The [CI workflow](.github/workflows/offline.yml) invokes GitHub’s external checkout v7.0.1 and setup-python v7.1.0 actions at fixed commits. Both actions carry MIT licenses and are used only by CI.

Toolchain versions and archive checksums are in [setup_tc32.py](tools/setup_tc32.py). Tool execution checks are in [build_tc32.py](tools/build_tc32.py). Python package metadata and local upstream license files informed this inventory.

## Source provenance

The implementation grew out of the two EK21 patch variants. The table describes the technical basis for each component. It cannot establish authorship by itself.

| Component | Basis and boundaries |
| --- | --- |
| [Vial v6 and VIA](firmware/vial_v6.c) | Vial-QMK and Vial GUI command formats, VIA keymap conventions and EK21 flash access. The UID and USB string are shared discovery values. |
| [Mod-Tap and Layer-Tap](firmware/mod_tap.c) | QMK-compatible key encodings with an EK21-specific scan timer, matrix positions and stock layer registers. The build does not link QMK or Vial-QMK. |
| [HID guard](firmware/hid_rx.c) and [assembly hooks](firmware/entry.S) | Reverse engineering of V0102 receive state and control flow. Some hooks reproduce the effect of displaced operations. Exact position-independent instruction pairs are read locally from the verified image. |
| [Image checks](tools/image.py) and [builder](tools/build.py) | V0102 layout, TC32 call encoding and a size ceiling based on Telink B87 SDK guidance. No SDK library is linked. The TC32 tools run externally. |
| [OTA model](tools/ota.py), [transfer logic](tools/transfer.py) and [USB adapter](tools/usb.py) | Stock protocol analysis and comparison with existing Telink USB OTA implementations, including telink-usb-ota and the zmk-tc32 host. Neither is invoked or linked. Compatible packet fields and checksums are required on the wire. |
| [Layout conversion](tools/definition.py) | Vial layout conventions and the user's original VIA JSON. Matrix data, labels and much of the layout come from that input. |

No substantial copied implementation was identified in the reviewed samples. Short similarities include the CRC16 initialization and byte loop in rainy75-zmk and the empty-read handling in rainy75-zmk-macos. A comparison cannot rule out adaptation. If third-party expression is identified, establish its license, attribution and compatibility before including it. The project MIT notice cannot relicense it.

## Excluded materials

EPOMAKER executables, firmware, definitions, extracted resources, generated layouts, displaced instruction bytes and combined firmware remain outside this license. Obtain inputs directly from the vendor under applicable terms. The repository stores checksums and generates required instruction pairs locally from the verified input.

No rights to redistribute vendor materials or alter technical protection measures are asserted. Keep any material of unresolved origin or uncertain permissions out of distributions. The appearance of a product name does not imply endorsement.

Distribute only the reviewed project sources, tests, documentation, license and project metadata. Exclude raw disassembly, device identifiers from individual units, dumps, transfer plans, journals, credentials, toolchains and all build outputs.

## Open questions before publication

- Confirm authorship and permission to license each contribution under MIT, including any third-party portions that may require separate notices.
- Review vendor copyright and license terms for extraction, layout conversion, reuse of displaced instructions and publication of the hook implementation and analysis-derived details.
- Determine whether technical protection measures apply to modification or installation and whether local law permits the proposed use and distribution of the tools.

These questions remain unresolved. Hold publication pending review.
