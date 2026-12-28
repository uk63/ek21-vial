# Architecture

## Hardware and evidence

The target is the legacy Telink TC32 EK21 keypad with a rotary encoder. Wired USB exposes separate configuration and update interfaces. Bluetooth and the external 2.4 GHz receiver use the stock radio paths. See [compatibility](compatibility.md) for observed transports. The exact silicon variant, physical flash capacity and board wiring are not established by the USB identifiers.

The following design comes from reverse engineering V0102 and inspecting the patch. Flash and RAM assignments are static findings unless identified as model assumptions in the [memory map](memory-map.md). Device observations are listed in [validation](validation.md).

## Patch construction and dispatch

The builder adds a freestanding TC32 section to a verified local image. The stock scheduler, radio stack, key storage and update receiver remain in place. Both variants share [entry.S](../firmware/entry.S). The assembler symbol `MOD_TAP` enables the extra scan and key hooks.

1. [definition.py](../tools/definition.py) converts the USB layout into encoder directions and a separate push key, formats wireless labels and embeds the compressed definition and fixed discovery identifiers.
2. [build.py](../tools/build.py) generates local includes for displaced position-independent instruction pairs. PC-relative loads and calls use relocated symbols. TC32 cc1 compiles C99 at `-Os` with jump tables disabled. A previous indirect jump through a misread table prevented keyboard ID replies. Avoid compiler division helpers in this freestanding target.
3. [vial.ld](../firmware/vial.ld) requires the entry at the payload base and rejects writable sections. The ELF check requires machine 0x8800, a single executable read-only allocation and no outstanding relocations.
4. The builder verifies each original site by digest, checks call destinations and branch round trips, patches USB discovery and VIA version, pads with erased bytes and updates length and CRC. See the [memory map](memory-map.md).
5. At runtime, assembly handles VIA writes, encoder writes and buffer reads. [hid_rx.c](../firmware/hid_rx.c) checks source, ownership and length for Vial dispatch, snapshots 32 bytes and rechecks the request and state before copying back. Final handoff depends on stock scheduler and interrupt behavior. [vial_v6.c](../firmware/vial_v6.c) implements the [protocol](protocol.md).

Host transfer code is separate. [ota.py](../tools/ota.py) models the receiver in memory. [transfer.py](../tools/transfer.py) journals attempts and stops on errors. Only [flash.py](../tools/flash.py) selects the USB implementation in [usb.py](../tools/usb.py).

## Dynamic key storage

Each logical layer has four rows of twelve 16-bit positions (96 bytes). These include unused cells and encoder directions. For a position, the reader takes the layer sector base, adds the signed stock slot offset and then `2 × (12 × row + column)`. It reads high byte first. The slot can differ between layers, so a multi-layer read must resolve the next slot at each boundary. The patch translates wireless keycodes at the host boundary and delegates persistence to stock write handlers. A reconnect test demonstrated persistence for one mapping. Power-loss behavior and flash wear remain unmeasured.
