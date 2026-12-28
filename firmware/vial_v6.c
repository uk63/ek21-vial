/* Vial v6 protocol handler for unmodified official Vial GUI / Vial Web.
 * Preserves stock EK21 V0102 keycode numbering (v6 native: MO=0x5220+, RGB=0x7820+).
 * Translates custom wireless keycodes 0x7F00..0x7F03 <-> Vial v6 QK_KB_0..3 (0x7E00..0x7E03).
 * Uses explicit if/else if dispatch to avoid TC32 GCC 4.5.1 jump-table codegen bugs.
 */
#include "definition_v6.inc"

extern void ek21_flash_read(unsigned int addr, unsigned int len, unsigned char *buf);

static unsigned short ek21_keymap_get(unsigned int layer, unsigned int row, unsigned int col)
{
    static const unsigned int slot_ptrs[4] = {
        0x00846ec4u,
        0x00847276u,
        0x00847580u,
        0x00847172u,
    };
    if (layer >= 4 || row >= 4 || col >= 12) {
        return 0;
    }
    int slot = *(volatile short *)slot_ptrs[layer];
    unsigned int base = 0x00052000u + (layer << 12);
    unsigned int addr = (unsigned int)(slot + (int)base) + ((row * 12u + col) << 1);
    unsigned char buf[2] = {0, 0};
    ek21_flash_read(addr, 2u, buf);
    return (unsigned short)(((unsigned short)buf[0] << 8) | buf[1]);
}

static unsigned short ek21_to_vial_kc(unsigned short kc)
{
    if (kc >= 0x7f00u && kc <= 0x7f03u) {
        return (unsigned short)(0x7e00u + (kc - 0x7f00u));
    }
    return kc;
}

/* Layer-boundary-safe VIA CMD_VIA_KEYMAP_GET_BUFFER (0x12).
 * Avoids stock V0102 over-reading past 96-byte (0x60) layer Flash boundaries into 0xFF.
 */
unsigned int ek21_via_get_buffer(unsigned char *report)
{
    static const unsigned int slot_ptrs[4] = {
        0x00846ec4u,
        0x00847276u,
        0x00847580u,
        0x00847172u,
    };
    unsigned int offset = ((unsigned int)report[1] << 8) | report[2];
    unsigned int size = report[3];
    if (offset >= 384u || size == 0u || size > 28u || offset + size > 384u) {
        return 0;
    }
    for (unsigned int i = 0; i < size; ++i) {
        unsigned int pos = offset + i;
        unsigned int layer = 0u;
        unsigned int in_layer = pos;
        while (in_layer >= 96u) {
            in_layer -= 96u;
            ++layer;
        }
        unsigned int aligned = in_layer & ~1u;
        int slot = *(volatile short *)slot_ptrs[layer];
        unsigned int addr = (unsigned int)(slot + (int)(0x00052000u + (layer << 12))) + aligned;
        unsigned char buf[2] = {0, 0};
        ek21_flash_read(addr, 2u, buf);
        unsigned short kc = (unsigned short)(((unsigned short)buf[0] << 8) | buf[1]);
        kc = ek21_to_vial_kc(kc);
        report[4u + i] = (unsigned char)((pos & 1u) ? (kc & 0xffu) : (kc >> 8));
    }
    return 1;
}

const unsigned char *ek21_vial_serial_desc(void)
{
    return vial_serial_desc;
}

static void put_le32(unsigned char *response, unsigned int value)
{
    for (unsigned int i = 0; i < 4; ++i) {
        response[i] = (unsigned char)(value >> (8 * i));
    }
}

static void zero_report(unsigned char *report)
{
    for (unsigned int i = 0; i < 32; ++i) {
        report[i] = 0;
    }
}

void ek21_vial_dispatch(unsigned char *report, unsigned int length)
{
    if (length != 32 || report[0] != 0xfe) {
        return;
    }

    unsigned int sub = report[1];
    unsigned int arg0 = report[2];
    unsigned int arg1 = report[3];
    unsigned int page = arg0 | ((unsigned int)arg1 << 8);

    if (sub == 0x00) { /* CMD_VIAL_GET_KEYBOARD_ID */
        zero_report(report);
        put_le32(report, VIAL_VERSION);
        for (unsigned int i = 0; i < sizeof(vial_uid); ++i) {
            report[4 + i] = vial_uid[i];
        }
        return;
    }
    if (sub == 0x01) { /* CMD_VIAL_GET_SIZE */
        zero_report(report);
        put_le32(report, sizeof(vial_definition));
        return;
    }
    if (sub == 0x02) { /* CMD_VIAL_GET_DEFINITION */
        if (page * 32 >= sizeof(vial_definition)) {
            report[0] = 1;
            report[2] = 9;
            return;
        }
        zero_report(report);
        unsigned int start = page * 32;
        for (unsigned int i = 0; i < 32 && start + i < sizeof(vial_definition); ++i) {
            report[i] = vial_definition[start + i];
        }
        return;
    }
    if (sub == 0x03) { /* CMD_VIAL_GET_ENCODER: arg0=layer, arg1=encoder_idx */
        zero_report(report);
        if (arg0 < 4 && arg1 == 0) {
            unsigned short ccw = ek21_to_vial_kc(ek21_keymap_get(arg0, 3, 0));
            unsigned short cw  = ek21_to_vial_kc(ek21_keymap_get(arg0, 3, 1));
            report[0] = (unsigned char)(ccw >> 8);
            report[1] = (unsigned char)(ccw & 0xff);
            report[2] = (unsigned char)(cw >> 8);
            report[3] = (unsigned char)(cw & 0xff);
        }
        return;
    }
    if (sub == 0x04) { /* CMD_VIAL_SET_ENCODER: valid writes are handled in entry.S */
        return;
    }
    if (sub == 0x05) { /* CMD_VIAL_GET_UNLOCK_STATUS: unlocked=1, in_progress=0 */
        zero_report(report);
        report[0] = 1;
        report[1] = 0;
        return;
    }
    if (sub == 0x09) { /* CMD_VIAL_QMK_SETTINGS_QUERY: no QMK settings supported */
        for (unsigned int i = 0; i < 32; ++i) {
            report[i] = 0xff;
        }
        return;
    }
    if (sub == 0x0d) { /* CMD_VIAL_DYNAMIC_ENTRY_OP: 0 dynamic entries */
        zero_report(report);
        return;
    }

    report[0] = 1;
    report[2] = 9;
}
