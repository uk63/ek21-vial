# Compatibility

| Device or path | Status |
| --- | --- |
| Legacy EK21 CS7385-V0102, USB 320F:5055, bcdDevice 0x0102, product EPOMAKER EK21 | Target. Wired Vial behavior observed on hardware. |
| CS8E60-V0100, QMK-based EK21, later revisions, EK21-X or unknown board | Unsupported. Never substitute another updater. |
| 2.4 GHz receiver 320F:5088 | Stock HID replies observed. Patched wireless configuration and update unverified. Disconnect the receiver before USB updates. |
| BLE | Stock connection and service discovery observed. No verified Vial or update transport. |
| Vial Desktop and vial.rocks | Wired recognition, layout and editing observed. |
| usevia.app with protocol 11 requirement | Incompatible with the VIA 9 response. |

Confirm the board and original updater revision with the vendor if in doubt. Other products also use `320F:5055`. A matching updater hash identifies a file only. USB IDs and the fixed Vial serial are shared identifiers. They cannot authenticate a particular keypad or prove which firmware is installed. If the model, revision, product or input hashes are uncertain, stop.

Wireless firmware paths are retained. No new radio tests were performed. The [validation record](validation.md) distinguishes stock observations from patched behavior.
