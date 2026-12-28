# Vial, VIA and update protocols

## USB discovery

The keypad keeps `320F:5055`. EP0 string index 3 returns the fixed 28-byte UTF-16LE descriptor `vial:f64c2b3c`. Raw HID usage page `FF60`, usage `61` carries 32-byte reports. VIA `01` returns `01 00 09`. Vial uses `FE` followed by the subcommand below. All command values are hexadecimal.

| Command | Behavior |
| --- | --- |
| FE 00 | Little-endian 32-bit version 6 followed by the shared eight-byte keyboard UID `1e53aa8db2e37429` |
| FE 01 | Little-endian 32-bit compressed definition size |
| FE 02 | Little-endian 16-bit page number at bytes 2–3. Return up to 32 bytes, zero-padded. |
| FE 03 | Layer and encoder index. Encoder 0 returns counterclockwise then clockwise keycodes, big-endian. |
| FE 04 | Layer 0–3, encoder 0, direction 0–1, big-endian keycode. Assembly maps valid writes to VIA 05, row 3, column equal to direction. |
| FE 05 | Reports unlocked, no unlock in progress |
| FE 09 | All FF, no QMK settings |
| FE 0D | All zero, no dynamic entries |

Unknown subcommands and out-of-range definition pages set bytes 0 and 2 to 1 and 9. The definition uses XZ, LZMA2 preset 6, a 64 KiB dictionary and CRC32.

VIA `12` accepts a big-endian byte offset and 1–28 bytes within the 384-byte keymap. The handler recomputes the flash slot at each 96-byte boundary. Reads translate stock `7F00–7F03` to `7E00–7E03`. VIA `05` and encoder writes reverse this mapping. The push switch is matrix position (1,11).

## USB update model

The separate OTA interface uses usage page `FF1C`, usage `92` and 33-byte reports with report ID 5. A nine-byte wrapper carries START (`FF01`), indexed data or FINISH (`FF02`). Each data block holds a little-endian index, 16 bytes padded with FF and CRC16 over index and data (initial FFFF, reflected polynomial A001). FINISH includes the last index and its 16-bit complement.

The host expects the next index at bytes 9–10 of a 33-byte acknowledgement. Unexpected length, report type, index, timeout, disconnection or journal failure stops the transfer. No automatic retries or resume. FINISH cannot establish successful boot. See [recovery](recovery.md).

## Trust boundaries

The host hashes select known files. The CRC32 checks the image and CRC16 checks data blocks. These checks do not authenticate a keypad or establish manufacturer approval. The OTA receiver behavior described here is a model based on stock analysis. Device-side enforcement and final boot remain separate questions.

The added Vial handler always reports unlocked. It provides no physical unlock sequence. A host with access to the configuration interface can change mappings. This response describes the patch's configuration policy only. It says nothing about flash write protection or manufacturing checks.
