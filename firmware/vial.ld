ENTRY(ek21_vial_entry)

SECTIONS
{
    . = EK21_LOAD;
    .vial : {
        KEEP(*(.text.entry))
        *(.text .text.* .rodata .rodata.*)
    }
    .unexpected : { *(.data .data.* .bss .bss.* COMMON .got* .plt* .init* .fini*) }
    /DISCARD/ : { *(.comment .note* .eh_frame*) }
    ASSERT(SIZEOF(.unexpected) == 0, "Vial handler may not require writable sections")
    ASSERT((ek21_vial_entry & 0xfffffffe) == EK21_LOAD, "unexpected Vial entry point")
}
