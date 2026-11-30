# v501 GIC / EL1 interrupt-delivery evidence audit

Read-only audit of the flashed G0245D boot image MD5
`9e538f0f0d0ddb2f5b5056aacd540008` (build tag `v501`). No source,
configuration, image or device change was made by this audit.

Scope: what the on-screen diagnostics of v501 — together with the
immediately preceding v499/v500 builds — do and do not establish about why
`ICC_IAR1_EL1` never returns an INTID on this device.

## What was flashed

- The auto-flash receipt reports `result=ok` for build tag `v501`,
  image MD5 `9e538f0f0d0ddb2f5b5056aacd540008`, transfer time under 2 s.
- The same device had previously booted v499 (`785f01ef…`) and v500
  (`a4c11484…`); identity of the booted image is taken from the build tag
  printed on the panel, not from the MD5 (the packer is not bit-reproducible
  in the payload segment).
- After the v501 boot the console froze and stayed frozen; the photo was
  taken while the device was already past its last heartbeat.

## What the panel rows show

Two fixed rows were read from one photo:

```
GIC EL=1 SRE=1 PMR=f8 GRP1=1 GICD=00000012 irqE=0 | R o=0 w=0 i=00000002 g=0
v501 wk=0 ds=0 ds2=0 pd=00000000 i=00000002 c=00000000 w=00000002 s=3ff irq=0 da=0
```

Field decoding (source-level meaning, from the v501 patch):

| field | source | value | meaning |
|---|---|---|---|
| `wk` | `GICR_WAKER` | 0 | redistributor not in sleep/quiescent state |
| `ds` | `GICD_CTLR` before | 0 | distributor reports DisableSecurity=0 |
| `ds2` | `GICD_CTLR` after NS write of bit 6 | 0 | **the NS write to DS did not take effect** |
| `pd` | `GICR_ISPENDR0` | 0 | no latched pending interrupt at that instant |
| `i` | `GICR_ISENABLER0` readback | `0x2` | only SGI 1 enabled |
| `c` | `ISENABLER0` after clearing bit 1 | 0 | **the clear landed** |
| `w` | `ISENABLER0` after setting bit 27 | `0x2` | **bit 27 did not take** |
| `s` | `ICC_IAR1_EL1` after self-raised SGI 1 | `0x3ff` | no interrupt delivered |
| `irq` | in-kernel IRQ entry counter | 0 | no IRQ has ever reached EL1 |
| `da` | `(DAIF>>6)&0xf` | 0 | D/A/I/F all unmasked |
| `o` | redistributor offset chosen | 0 | the redistributor of the running CPU |
| `g` | `GICR_IGROUPR0` readback | 0 | all-zero group readback (see boundaries) |

`ICC_SGI1R_EL1` was encoded per the architecture: target list in bits
[15:0], Aff1 [23:16], Aff2 [39:32], INTID [55:48]. Earlier builds (v498,
v500) shifted the affinity into the INTID field and therefore raised SGI 0
towards PE0; their "self-SGI does not arrive" reading is void and is not
used here.

## What this supports

On the flashed v501 image, with IRQ and FIQ unmasked inside EL1, the
following hold simultaneously:

1. The kernel executes at EL1 (`EL=1`) and the GIC system registers are
   enabled (`SRE=1`, `PMR=f8`, `GRP1=1`).
2. Writes to this redistributor's enable register are not rejected as a
   whole: clearing the already-set SGI 1 bit reads back as cleared.
3. Setting the virtual-timer PPI 27 enable bit does not take, in the same
   register, in the same boot.
4. A self-raised SGI 1 — encoded correctly this time — is not delivered to
   the CPU interface: `IAR1` returns the spurious ID `0x3ff`.
5. Attempting to set `GICD_CTLR.DS` from non-secure has no effect, which is
   consistent with DS being a secure-only field.

Taken together with earlier builds in which the GIC reported PPI 27 pending
(`ICC_HPPIR1 = 0x01b`) and the CPU interface handed out 27 exactly once
(`ak=1`), the surviving explanation space is narrow: either PPI 27 and SGI 1
sit in a group that non-secure software cannot program, or the
redistributor→CPU-interface forwarding path is disabled for that group.

## What is not established

- Which of the two remaining explanations is true. `GICR_IGRPMODR0` and
  `GICR_CTLR` were not sampled in v501; `g=0` is a readback that earlier
  builds also produced after writing `0xffffffff`, so its evidential value is
  low until the write/read pair is done with barriers on both sides.
- That the readback values reflect writes issued by this core rather than a
  stale read: v501 inserts `dsb` around the register pokes, but there is no
  independent memory-mapped confirmation.
- That the virtual timer keeps firing after `ISPENDR0` was sampled as 0; a
  level-triggered PPI can de-assert between samples.
- Any PC, fault address or panic string: no debugger or panic log was
  captured, only on-screen counters.
- That the v499 crash into the EDL port (900E) was caused by enabling PPI 27
  with IRQs unmasked; it is the best-supported explanation, not a proof.

## Association limitation

The panel rows are rendered by the kernel under audit and photographed from
the device screen. The build tag ties the rows to `v501`, and the tag is
printed by the same code path that prints the rows. Photo identity and
chronology support the association to the flashed image, but do not
independently prove image hash or transfer integrity; that evidence is the
separate flash receipt, whose SHA256 is anchored in `evidence-summary.json`
and not distributed here.

## Reproduction probe (v502, not yet run)

Four additional fields on the same row distinguish the two survivors:

| field | register | reading that decides |
|---|---|---|
| `rc` | `GICR_CTLR` | any `DPG0/DPG1/DPG1A` bit set ⇒ group forwarding is off |
| `gm` | `GICR_IGRPMODR0` | non-zero ⇒ PPI 27 was moved to Secure Group 1 |
| `sg` | `GICR_ISPENDR0` after self-SGI | bit 1 absent ⇒ the SGI never reached the RD |
| `a` | `ICC_IAR1_EL1` | `0x001` ⇒ the path works and only the enable was wrong |
