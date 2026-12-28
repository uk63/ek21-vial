/* Length/ownership guard for the V0102 pre-dispatch trampolines. */
void ek21_vial_dispatch(unsigned char *report, unsigned int length);

enum {
    REPORT_SIZE = 32,
    USB_DIRECT = 0x100,
    USB_ALTERNATE = 0x200,
    RF_PENDING = 0x300
};

struct rx_state {
    unsigned char mode;
    unsigned char usb_pending;
    unsigned char rf_pending;
    unsigned char rf_length;
};

static unsigned int received_length(unsigned int context, struct rx_state state)
{
    if (state.usb_pending != 0) {
        return 0;
    }
    if (context == RF_PENDING) {
        if (state.mode == 2 && state.rf_pending == 1) {
            return state.rf_length;
        }
        return 0;
    }
    if (state.mode == 0 && state.rf_pending == 0) {
        unsigned int source = context & ~0xffu;
        if (source == USB_DIRECT || source == USB_ALTERNATE) {
            return context & 0xffu;
        }
    }
    return 0;
}

#ifndef EK21_RX_HOST
static struct rx_state read_state(void)
{
    struct rx_state state;
    state.mode = *(volatile unsigned char *)0x846392;
    state.usb_pending = *(volatile unsigned char *)0x84730b;
    state.rf_pending = *(volatile unsigned char *)0x846370;
    state.rf_length = *(volatile unsigned char *)0x846371;
    return state;
}
#else
/* Native tests provide deterministic state transitions without device or MMIO access. */
struct rx_state read_state(void);
#endif

unsigned int ek21_vial_receive(volatile unsigned char *shared, unsigned int context)
{
    unsigned int length = received_length(context, read_state());
    if (length != REPORT_SIZE) {
        return 0;
    }
    unsigned char request[REPORT_SIZE];
    unsigned char reply[REPORT_SIZE];
    for (unsigned int i = 0; i < REPORT_SIZE; ++i) {
        request[i] = shared[i];
        reply[i] = request[i];
    }
    if (request[0] != 0xfe) {
        return 0;
    }

    ek21_vial_dispatch(reply, length);
    for (unsigned int i = 0; i < REPORT_SIZE; ++i) {
        if (shared[i] != request[i]) {
            return 0;
        }
    }
    if (received_length(context, read_state()) != length) {
        return 0;
    }
    /* The stock scheduler/IRQ ownership is needed through the response handoff. */
    for (unsigned int i = 0; i < REPORT_SIZE; ++i) {
        shared[i] = reply[i];
    }
    return 1;
}
