/* eghook.S -- END WARNING + SAFETY LOOP (eg.c).
 * eg_head: magic. eg_touch: touch hook (hit-tester pool 0x08D5278C, called
 * every panel frame: keys set here reach the deck) -> eg_tick(), then chain.
 * eg_flush: display-flush hook (pool 0x08C92E20) -> eg_edge(dev, req), then
 * chain. The installer puts the pools' previous values in the two prev words. */
        .section .entry,"ax"
        .global _eg_head
        .align 2
_eg_head:
        .long   0x31444745              /* "EGD1" */
        .long   0
        .global _eg_touch
_eg_touch:
        mov.l   .Ltick,r0
        mov.l   .Ltprev,r1
        bra     .Lgo                    /* (no pc-relative load in its slot: illegal on SH-4) */
        nop
        .global _eg_flush
        .align 2
_eg_flush:
        mov.l   .Ledge,r0
        mov.l   .Lprev,r1
.Lgo:
        sts.l   pr,@-r15
        mov.l   r1,@-r15
        mov.l   r4,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   r7,@-r15
        jsr     @r0
        nop
        mov.l   @r15+,r7
        mov.l   @r15+,r6
        mov.l   @r15+,r5
        mov.l   @r15+,r4
        mov.l   @r15+,r1
        lds.l   @r15+,pr
        mov.l   @r1,r0
        jmp     @r0
        nop
        .align 2
.Ltick:  .long  _eg_tick
.Ledge:  .long  _eg_edge
.Lprev:  .long  _eg_prev
.Ltprev: .long  _eg_tprev

        .section .data
        .align 2
        .global _eg_prev
_eg_prev:  .long 0x08E7D278      /* stock flush; installer overwrites */
        .global _eg_tprev
_eg_tprev: .long 0x08DD0128      /* stock hit-tester; installer overwrites */
