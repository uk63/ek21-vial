/* V0102 Vial v6 entry points. Local includes restore displaced instructions. */
    .section .text.entry,"ax",%progbits
    .balign 4
    .global ek21_vial_entry
    .global ek21_usb_direct
    .global ek21_dispatch
    .global ek21_usb_alt_entry
    .global ek21_usb_alt_count
    .global ek21_usb_alt_exit
    .global ek21_usb_serial_desc
    .global ek21_flash_read
    .ifdef MOD_TAP
    .global ek21_send_key
    .global ek21_mt_hook
    .global ek21_mt_scan_tick
    .endif

/* After the original five-word push. Restore the displaced mode load. */
ek21_vial_entry:
    tpush {r0, r1}
    tloadr r5, .Lmode
    tloadrb r3, [r5]
    tloadr r6, [sp, #24]
    tshftr r6, r6, #1
    tloadr r1, .Lusb_caller
    tcmp r6, r1
    tjne .Lentry_rf
    tcmp r3, #0
    tjne .Lentry_none
    tshftr r6, r0, #8
    tcmp r6, #2
    tjne .Lentry_none
    tmov r6, r0
    tj .Lentry_return
.Lentry_rf:
    tloadr r1, .Lrf_caller
    tcmp r6, r1
    tjne .Lentry_none
    tcmp r3, #2
    tjne .Lentry_none
    tmovs r6, #3
    tshftl r6, r6, #8
    tj .Lentry_return
.Lentry_none:
    tmovs r6, #0
.Lentry_return:
    tpop {r0, r1}
    tjex lr

/* Capture the direct EP6 pointer before the original reset and byte loop. */
ek21_usb_direct:
    .include "restore_10948.inc"
    tpush {r0, r1}
    tloadr r0, .Lusb_pending
    tloadrb r1, [r0]
    tcmp r1, #0
    tjne .Ldirect_unknown
    tloadr r0, [sp, #24]
    tshftr r0, r0, #1
    tloadr r1, .Lusb_caller
    tcmp r0, r1
    tjne .Ldirect_unknown
    tmovs r6, #1
    tshftl r6, r6, #8
    tor r6, r6, r4
    tj .Ldirect_return
.Ldirect_unknown:
    tmovs r6, #0
.Ldirect_return:
    tpop {r0, r1}
    tjex lr

/* Replaces the two stock loads at 0x10994. Unsupported input resumes stock dispatch at 0x10998. */
ek21_dispatch:
    tloadr r4, .Lreport
    tloadrb r3, [r4]
    tcmp r3, #254
    tjeq .Ldispatch_fe_check
    tcmp r3, #0x12
    tjeq .Ldispatch_get12
    tcmp r3, #0x05
    tjne .Ldispatch_stock
    /* VIA SET 05: map QK_KB_0..3 (0x7E00..0x7E03) -> EK21 custom (0x7F00..0x7F03) */
    tloadrb r3, [r4, #4]
    tcmp r3, #0x7e
    tjne .Ldispatch_set05_done
    tloadrb r3, [r4, #5]
    tcmp r3, #0x03
    tjhi .Ldispatch_set05_done
    tmovs r3, #0x7f
    tstorerb r3, [r4, #4]
.Ldispatch_set05_done:
    tmovs r3, #0x05
    tj .Ldispatch_stock

/* Intercept FE 04 (CMD_VIAL_SET_ENCODER) and rewrite to VIA SET 05 (row=3, col=dir). */
.Ldispatch_fe_check:
    tloadrb r3, [r4, #1]
    tcmp r3, #0x04
    tjne .Ldispatch_fe
    tpush {r0, r1, r2}
    tloadrb r0, [r4, #2]
    tcmp r0, #4
    tjcs .Lfe04_invalid
    tloadrb r1, [r4, #3]
    tcmp r1, #0
    tjne .Lfe04_invalid
    tloadrb r1, [r4, #4]
    tcmp r1, #1
    tjhi .Lfe04_invalid
    tloadrb r2, [r4, #5]
    tloadrb r3, [r4, #6]
    tcmp r2, #0x7e
    tjne .Lfe04_write
    tcmp r3, #0x03
    tjhi .Lfe04_write
    tmovs r2, #0x7f
.Lfe04_write:
    tstorerb r0, [r4, #1]
    tmovs r0, #3
    tstorerb r0, [r4, #2]
    tstorerb r1, [r4, #3]
    tstorerb r2, [r4, #4]
    tstorerb r3, [r4, #5]
    tmovs r3, #0x05
    tstorerb r3, [r4, #0]
    tpop {r0, r1, r2}
    tj .Ldispatch_stock
.Lfe04_invalid:
    tpop {r0, r1, r2}
    tj .Ldispatch_fe

.Ldispatch_fe:
    tpush {r0, r1, r2, r3, r7, lr}
    tmov r2, ip
    tpush {r2}
    tmov r7, sp
    tmov r2, sp
    tmovs r3, #7
    tbclr r2, r3
    tmov sp, r2
    tmov r0, r4
    tmov r1, r6
    tjl ek21_vial_receive
    tmov sp, r7
    tcmp r0, #0
    tjeq .Ldispatch_reject
    tloadr r0, .Lrespond
    tstorer r0, [sp, #24]
.Ldispatch_reject:
    tloadr r6, [sp, #36]
    tpop {r2}
    tmov ip, r2
    tpop {r0, r1, r2, r3, r7, pc}

.Ldispatch_get12:
    tpush {r0, r1, r2, r3, r7, lr}
    tmov r2, ip
    tpush {r2}
    tmov r7, sp
    tmov r2, sp
    tmovs r3, #7
    tbclr r2, r3
    tmov sp, r2
    tmov r0, r4
    tjl ek21_via_get_buffer
    tmov sp, r7
    tcmp r0, #0
    tjeq .Ldispatch_reject
    tloadr r0, .Lrespond
    tstorer r0, [sp, #24]
    tj .Ldispatch_reject

.Ldispatch_stock:
    tloadr r6, [sp, #8]
    tjex lr

/* Use the already-saved r6 inside the alternate receiver. */
ek21_usb_alt_entry:
    tsub sp, #0x40
    tloadr r3, .Lusb_state
    tmovs r6, #0
    tjex lr
ek21_usb_alt_count:
    .include "restore_13606.inc"
    tpush {r0, r2}
    tloadr r0, .Lusb_pending
    tloadrb r2, [r0]
    tcmp r2, #0
    tjne .Lalt_unknown
    tmovs r6, #2
    tshftl r6, r6, #8
    tor r6, r6, r1
    tj .Lalt_count_return
.Lalt_unknown:
    tmovs r6, #0
.Lalt_count_return:
    tpop {r0, r2}
    tjex lr
ek21_usb_alt_exit:
    .include "restore_13660.inc"
    tmov r0, r6
    tjex lr

/* Called from 0x131f4 (GET_DESCRIPTOR STRING index=3). */
ek21_usb_serial_desc:
    tpush {lr}
    tjl ek21_vial_serial_desc
    tstorer r0, [r6]
    tmovs r0, #28
    tstorerh r0, [r4]
    tpop {pc}

/* Trampoline to stock flash read routine at 0x0000d388(addr, len, buf). */
ek21_flash_read:
    tpush {lr}
    tjl ek21_stock_flash_read
    tpop {pc}

    .ifdef MOD_TAP
/* Trampoline to stock key sender at 0x0000ead8(mod_mask, keycode). */
ek21_send_key:
    tpush {lr}
    tjl ek21_stock_send_key
    tpop {pc}

/* Consumed events return to 0xfa1a. */
ek21_mt_hook:
    .include "restore_f96e.inc"
    tpush {r0, r1, r2, r3, r7, lr}
    tmov r2, ip
    tpush {r2}
    tmov r7, sp
    tmov r2, sp
    tmovs r1, #7
    tbclr r2, r1
    tmov sp, r2
    tmov r0, r3
    tjl ek21_mt_process
    tmov sp, r7
    tcmp r0, #0
    tjeq .Lmt_not_consumed
    tloadr r0, .Lmt_skip_dispatch
    tstorer r0, [sp, #24]
.Lmt_not_consumed:
    tpop {r2}
    tmov ip, r2
    tpop {r0, r1, r2, r3, r7, pc}

/* Replaces tjl 0x0000f680 at 0x0000feb6 inside 0x0000feac (runs every scan). */
ek21_mt_scan_tick:
    tpush {r7, lr}
    tjl ek21_stock_poll
    tmov r7, sp
    tmov r0, sp
    tmovs r1, #7
    tbclr r0, r1
    tmov sp, r0
    tjl ek21_mt_tick
    tmov sp, r7
    tpop {r7, pc}

    .endif
    .balign 4
.Lmode:             .word 0x846392
.Lreport:           .word 0x8471bc
.Lusb_pending:      .word 0x84730b
.Lusb_state:        .word 0x800103
.Lusb_caller:       .word (0x1aa6 >> 1)
.Lrf_caller:        .word (0x1b02 >> 1)
.Lrespond:          .word 0x109a4
    .ifdef MOD_TAP
.Lmt_skip_dispatch: .word 0x0000fa1a
    .endif
