# V0102 memory map

Addresses are specific to the pinned image. Flash ranges below have inclusive endpoints unless marked otherwise.

| Flash address | Purpose |
| --- | --- |
| 0x00000 and 0x20000 | Modeled alternating 128 KiB OTA bank bases. Image cap 0x1f000 bytes. |
| Image + 0x08, + 0x18 | KNLT marker and little-endian length including terminal CRC |
| 0x1092a, 0x10948, 0x10994 | Receive context, direct EP6 path and dispatch. Stock continuation at 0x10998, reply at 0x109a4. |
| 0x13516, 0x13606, 0x13660 | Alternate USB receive path |
| 0x131f4–0x131ff, 0x1c0b0, 0x10d2a | Serial descriptor handler, string index and VIA 9 response |
| 0xf96e, 0xfa7e, 0xfeb6 | Optional key hooks and scan tick. Consumed events continue at 0xfa1a. |
| 0xd388, 0xead8, 0xf680 | Stock flash read, key send and periodic poll |
| 0xf884, 0xe874 | Stock key change and layer handlers |
| 0x1c210 | Payload starts at former stock CRC. End exclusive 0x1c8dc for vial or 0x1cc00 for mod-tap. |
| 0x52000–0x55fff | Keymap flash, one 4 KiB sector per layer, separate from both banks |

After the payload, pad to a 16-byte boundary with FF and append little-endian `zlib.crc32(body) ^ 0xffffffff`. The MT image leaves 9,212 bytes to the cap. Bank placement in the model does not establish physical flash capacity or protection state.

| RAM or register | Use |
| --- | --- |
| 0x008461c0–0x00847985 | Stock BSS bounds inferred from startup constants at 0x17c and 0x180 |
| 0x00846340, 0x00848000 | IRQ and downward-growing SVC stack tops from 0x174 and 0x178 |
| 0x00847988–0x008479af | 40 bytes of dual-role state. Worst-case stack clearance unmeasured. |
| 0x00800740 | 32-bit 16 MHz system tick |
| 0x00845d08, 0x00845d68, 0x00845dc8, 0x00845e28 | 96-byte layer caches |
| 0x00846ec4, 0x00847276, 0x00847580, 0x00847172 | Signed flash slot offsets for layers 0–3 |
| 0x008471e0, 0x00847539 | Press flag (FF down, 00 up) and matrix index 0–47 |
| 0x00847308, 0x00846eea | 16-bit base layer and 8-bit momentary layer |
| 0x0084726c, 0x0084726e–0x00847273, 0x00847280 | Modifier byte, six-key buffer and update flags |
| 0x008471bc, 0x00846392, 0x0084730b | Shared report, mode and USB pending flag |
| 0x00846370, 0x00846371 | Radio pending flag and report length |

## Image checks and manufacturing data

The local builder keeps the stock header, replaces the former CRC location with the payload, then updates the length and terminal CRC. The [extractor](../tools/extract_firmware.py) checks the 128 KiB PE resource separately from the shorter image. Bytes outside the image are not a device backup.

Earlier static analysis and emulation identified a 16-byte startup comparison consistent with the optional manufacturing signature in [Telink's SDK documentation](https://doc.telink-semi.cn/doc/en/software/res/sdk/ble/tc_ble_en/tc_ble_single_connection_en/#firmware-digital-signature). The model cannot establish which units enforce it, what image changes it covers or the physical flash protection state. The builder does not generate manufacturing data. Matching CRCs and reference hashes cannot resolve these questions.
