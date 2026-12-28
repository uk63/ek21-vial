# Dual-role keys

Choose the `mod-tap` build. In Vial, assign a basic tap key and either a modifier or a layer for hold. Test with a spare key first.

| Encoding | Tap | Hold |
| --- | --- | --- |
| MT `0x2000–0x3fff` | Low byte, e.g. `0x2262` taps keypad 0 | Bits 8–11 select modifiers. Bit 12 selects the right side. `0x2262` holds left Shift. |
| LT `0x4000–0x43ff` | Low byte, e.g. `0x4262` taps keypad 0 | Bits 8–9 select layer 0–3. `0x4262` holds layer 2. |

The [state machine](../firmware/mod_tap.c) tracks up to four matrix positions. A press starts pending. On release before activation, only tap usages `0x04–0x91` generate a tap. Release is scheduled after 10 ms (160,000 ticks), or sooner if a new tap flushes the previous one. A fifth simultaneous dual-role press or a zero modifier mask falls through to stock handling.

A scan at or beyond 165 ms (2,640,000 ticks) activates the hold. Another key press promotes pending MT keys immediately. LT waits for the timer, so allow the hold to activate before pressing a key on the destination layer. The hook runs after the periodic poll at every scan. The debounced change handler alone cannot advance timers while a key is stationary.

LT saves the base layer and writes both base and momentary registers. Release restores both to the saved base. Updating only the base left later key presses on the wrong layer. Release matching uses matrix position even when the layer changes. Overlapping holds and wireless timing have no exhaustive hardware coverage.
