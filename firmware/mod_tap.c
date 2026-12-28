/* Minimal QMK/Vial v6 Mod-Tap (MT: 0x2000..0x3FFF) and Layer-Tap (LT: 0x4000..0x43FF)
 * state machine for EK21 V0102.
 * Uses explicit RAM state at 0x00847988 (right after .bss end 0x00847985, well below
 * main SVC stack top 0x00848000) so the image stays free of writable .data/.bss.
 *
 * Tick source: Telink reg_system_tick (0x00800740), verified 16 MHz -> 16,000 ticks/ms.
 * Tuning profile: USB-primary with BT / 2.4 GHz compatibility.
 */

extern void ek21_send_key(unsigned int mod_mask, unsigned int keycode);

#define REG_SYSTEM_TICK   (*(volatile unsigned int *)0x00800740u)
#define REG_KEY_PRESS     (*(volatile unsigned char *)0x008471e0u)
#define REG_MATRIX_IDX    (*(volatile unsigned char *)0x00847539u)
#define REG_LAYER         (*(volatile unsigned short *)0x00847308u)
#define REG_MO_LAYER      (*(volatile unsigned char *)0x00846eeau)

#define TAPPING_TERM_TICKS  2640000u /* 165 ms @ 16 MHz */
#define TAP_RELEASE_TICKS    160000u /*  10 ms @ 16 MHz (safe for USB + BT/2.4G) */
#define MT_SLOTS                  4u

#define STATE_MASK  0x03u
#define MT_IDLE     0x00u
#define MT_PENDING  0x01u
#define MT_HELD     0x02u
#define KIND_LT     0x04u
#define SAVED_SHIFT 4u
#define SAVED_MASK  0x30u

struct mt_slot {
    unsigned char flags;      /* bits 0..1: state, bit 2: KIND_LT, bits 4..5: saved layer */
    unsigned char matrix_idx;
    unsigned char arg;        /* MT: HID mod mask, LT: target layer (0..3) */
    unsigned char tap_kc;
    unsigned int press_tick;
};

struct mt_state {
    struct mt_slot slots[MT_SLOTS];
    unsigned char initialized;
    unsigned char release_kc;
    unsigned char release_delay;
    unsigned char reserved;
    unsigned int release_tick;
};

#define MT_STATE ((volatile struct mt_state *)0x00847988u)

static unsigned char mt_qmk_mod_to_hid(unsigned int kc)
{
    unsigned int mod5 = (kc >> 8) & 0x1fu;
    unsigned char low4 = (unsigned char)(mod5 & 0x0fu);
    return (mod5 & 0x10u) ? (unsigned char)(low4 << 4) : low4;
}

static void mt_ensure_init(void)
{
    volatile struct mt_state *st = MT_STATE;
    if (st->initialized == 0x5au) {
        return;
    }
    for (unsigned int i = 0; i < MT_SLOTS; ++i) {
        st->slots[i].flags = MT_IDLE;
        st->slots[i].matrix_idx = 0xffu;
        st->slots[i].arg = 0u;
        st->slots[i].tap_kc = 0u;
        st->slots[i].press_tick = 0u;
    }
    st->release_kc = 0u;
    st->release_delay = 0u;
    st->reserved = 0u;
    st->release_tick = 0u;
    st->initialized = 0x5au;
}

static void mt_emit(unsigned int is_press, unsigned int mod_mask, unsigned int keycode)
{
    unsigned char prev = REG_KEY_PRESS;
    REG_KEY_PRESS = is_press ? 0xffu : 0x00u;
    ek21_send_key(mod_mask, keycode);
    REG_KEY_PRESS = prev;
}

static void mt_activate_hold(volatile struct mt_slot *slot)
{
    unsigned char f = slot->flags;
    if (f & KIND_LT) {
        unsigned char prev_layer = (unsigned char)(REG_LAYER & 0x03u);
        unsigned char target = (unsigned char)(slot->arg & 0x03u);
        slot->flags = (unsigned char)((f & KIND_LT) | MT_HELD | (prev_layer << SAVED_SHIFT));
        REG_LAYER = (unsigned short)target;
        REG_MO_LAYER = target;
    } else {
        slot->flags = MT_HELD;
        mt_emit(1u, slot->arg, 0u);
    }
}

static void mt_release_hold(unsigned char f, unsigned char arg)
{
    if (f & KIND_LT) {
        unsigned char prev = (unsigned char)((f & SAVED_MASK) >> SAVED_SHIFT);
        REG_LAYER = (unsigned short)prev;
        REG_MO_LAYER = prev;
    } else {
        mt_emit(0u, arg, 0u);
    }
}

static void mt_promote_other_pending_mt(unsigned int ignore_idx)
{
    volatile struct mt_state *st = MT_STATE;
    for (unsigned int i = 0; i < MT_SLOTS; ++i) {
        unsigned char f = st->slots[i].flags;
        if ((f & STATE_MASK) == MT_PENDING && !(f & KIND_LT) && st->slots[i].matrix_idx != ignore_idx) {
            mt_activate_hold(&st->slots[i]);
        }
    }
}

/* Called on every key event in 0x0000f884 right after the 16-bit big-endian keycode is loaded.
 * Returns 1 if MT/LT consumed the event (skip stock dispatch), 0 to run stock dispatch.
 */
unsigned int ek21_mt_process(unsigned int kc)
{
    mt_ensure_init();
    volatile struct mt_state *st = MT_STATE;
    unsigned int idx = REG_MATRIX_IDX;
    unsigned int is_press = (REG_KEY_PRESS != 0u) ? 1u : 0u;

    /* 1. Release of an active MT/LT slot */
    if (!is_press) {
        for (unsigned int i = 0; i < MT_SLOTS; ++i) {
            unsigned char f = st->slots[i].flags;
            if ((f & STATE_MASK) != MT_IDLE && st->slots[i].matrix_idx == idx) {
                unsigned char arg = st->slots[i].arg;
                unsigned char tap = st->slots[i].tap_kc;
                st->slots[i].flags = MT_IDLE;
                st->slots[i].matrix_idx = 0xffu;

                if ((f & STATE_MASK) == MT_HELD) {
                    mt_release_hold(f, arg);
                } else if (tap >= 0x04u && tap <= 0x91u) {
                    /* Flush any previous pending tap release before starting a new tap. */
                    if (st->release_kc != 0u) {
                        mt_emit(0u, 0u, st->release_kc);
                        st->release_kc = 0u;
                        st->release_delay = 0u;
                    }
                    mt_emit(1u, 0u, tap);
                    st->release_kc = tap;
                    st->release_tick = REG_SYSTEM_TICK;
                    st->release_delay = 1u;
                }
                return 1u;
            }
        }
        return 0u;
    }

    unsigned int is_mt = (kc >= 0x2000u && kc <= 0x3fffu) ? 1u : 0u;
    unsigned int is_lt = (kc >= 0x4000u && kc <= 0x43ffu) ? 1u : 0u;

    /* 2. Press of a non-MT/LT key interrupts any pending MT slot (permissive hold) */
    if (!is_mt && !is_lt) {
        mt_promote_other_pending_mt(idx);
        return 0u;
    }

    /* 3. Press of an MT (0x2000..0x3FFF) or LT (0x4000..0x43FF) key */
    mt_promote_other_pending_mt(idx);
    unsigned char arg = is_mt ? mt_qmk_mod_to_hid(kc) : (unsigned char)((kc >> 8) & 0x03u);
    unsigned char tap = (unsigned char)(kc & 0xffu);
    if (is_mt && arg == 0u) {
        return 0u;
    }
    for (unsigned int i = 0; i < MT_SLOTS; ++i) {
        if ((st->slots[i].flags & STATE_MASK) == MT_IDLE) {
            st->slots[i].flags = (unsigned char)(MT_PENDING | (is_lt ? KIND_LT : 0u));
            st->slots[i].matrix_idx = (unsigned char)idx;
            st->slots[i].arg = arg;
            st->slots[i].tap_kc = tap;
            st->slots[i].press_tick = REG_SYSTEM_TICK;
            return 1u;
        }
    }
    return 0u;
}

/* Called periodically right after stock 0x0000f680() inside 0x0000feac. */
void ek21_mt_tick(void)
{
    mt_ensure_init();
    volatile struct mt_state *st = MT_STATE;
    unsigned int now = REG_SYSTEM_TICK;

    if (st->release_kc != 0u) {
        if ((unsigned int)(now - st->release_tick) >= TAP_RELEASE_TICKS) {
            mt_emit(0u, 0u, st->release_kc);
            st->release_kc = 0u;
            st->release_delay = 0u;
        }
    }

    for (unsigned int i = 0; i < MT_SLOTS; ++i) {
        if ((st->slots[i].flags & STATE_MASK) == MT_PENDING) {
            if ((unsigned int)(now - st->slots[i].press_tick) >= TAPPING_TERM_TICKS) {
                mt_activate_hold(&st->slots[i]);
            }
        }
    }
}
