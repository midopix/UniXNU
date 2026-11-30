#!/usr/bin/env python3
"""g0245d v501 -- redistributor forensics + a correctly encoded self-SGI.

v500 read a clean frame, and it said two things:

    v500 g=0 gw=0 i=00000002 iw=00000002 iar=3ff irq=0 da=0

1. `iw == i == 0x2`: enabling the vtimer PPI (27) never sticks.  Only the
   SGI 1 bit survives, and that one was already there before we touched
   anything.
2. `iar=3ff`: our self-SGI never arrived -- but that test was written
   wrong.  ICC_SGI1R_EL1 puts INTID in bits[55:48]; v498/v500 shifted
   MPIDR.Aff2 into bits[55:48] instead, so on a core with Aff2==0 the
   write raised INTID 0 on PE0, and SGI 0 is not enabled.  So the SGI
   result told us nothing.

v501 fixes the encoding and adds the reads that separate the remaining
explanations:

    wk  GICR_WAKER       processor asleep => SGI frame writes ignored
    ds  GICD_CTLR.DS     whether the GIC is in two-security-state mode
    ds2 DS after NS sets it  (spec says NS cannot; measure anyway)
    pd  GICR_ISPENDR0    is PPI 27 pending at all?
    i   GICR_ISENABLER0  what is enabled on entry
    c   ... after NS *clears* SGI 1 -- if bit1 survives, NS writes are
        being dropped wholesale on this redistributor, not just for 27
    w   ... after NS enables PPI 27 again
    s   ICC_IAR1_EL1 right after a correctly encoded self-SGI 1

Read-out (measured: c=0, w=0x2, ds2=0, s=3ff)
    c loses bit1 + w gains bit27 => NS owns this RD, PPI 27 was merely
                                   left Group 0 by firmware
    c keeps bit1               => every write is dropped: wrong RD, or the
                                   RD is asleep/secure -> check wk/ds2
    s=00000001                 => CPU interface + EL1 delivery are fine
    ds2=1                      => NS can set DS and we can finish in XNU

Paths come from the environment, mirroring scripts/g0245d/build_v501.sh:

    G0245D_DEV  device repo (UniXNU-g0245d-ios)      [required]
    G0245D_UX   UniXNU runtime checkout              [required]

The patch is incremental: it expects the tree to already carry the v500
probe (g0245d_gic_probe) and the v494..v500 kit rows.  It is idempotent and
refuses to run if its anchors are missing.
"""

import os
import sys

DEV_ROOT = os.environ.get("G0245D_DEV", "")
UX_ROOT = os.environ.get("G0245D_UX", "")
if not DEV_ROOT or not UX_ROOT:
    sys.exit("set G0245D_DEV (device repo) and G0245D_UX (UniXNU runtime)")

OUT = os.path.join(UX_ROOT, "out", "g0245d", "ios-16.5-20F66", "g0245d")
DEV = os.path.join(DEV_ROOT, "kits/g0245d/BootProgress.c")
RT_KIT = os.path.join(OUT, "tree/kits/g0245d/BootProgress.c")
FIQ = os.path.join(OUT, "tree/.cache/xnu-work/pexpert/arm/pe_fiq.c")

KIT_START = "      static unsigned int v500_n, v500_g, v500_gw, v500_i, v500_iw;\n"

KIT_NEW = """      static unsigned int v501_n, v501_wk, v501_ds, v501_ds2, v501_pd;
      static unsigned int v501_i0, v501_i1, v501_iw, v501_iar = 0x3ffu;
      extern void g0245d_gic_probe2(unsigned int *, unsigned int *,
          unsigned int *, unsigned int *, unsigned int *, unsigned int *,
          unsigned int *, unsigned int *);
      /* g0245d v501: v500's audit had a broken SGI encoding (Aff2 shifted
       * into the INTID field), so its "nothing delivered" result was
       * meaningless.  Redo the SGI, clear a known-good enable to see
       * whether NS writes land at all, and read WAKER / DS / pending. */
      if ((++v501_n & 3u) == 0u) {
        unsigned long long v501_old = __builtin_arm_rsr64("DAIF");
        __asm__ volatile("msr daifset, #2" ::: "memory");
        g0245d_gic_probe2(&v501_wk, &v501_ds, &v501_ds2, &v501_pd,
            &v501_i0, &v501_i1, &v501_iw, &v501_iar);
        if ((v501_old & 0x80ULL) == 0ULL) {
          __asm__ volatile("msr daifclr, #2" ::: "memory");
        }
      }
      (void)v496_ack; (void)v495_ct_seen; (void)v495_rpr; (void)v495_ct;
      (void)v495_hmin;
      snprintf(b,sizeof(b),"v501 wk=%x ds=%x ds2=%x pd=%08x i=%x c=%x w=%x s=%03x irq=%u da=%x",
        v501_wk,v501_ds,v501_ds2,v501_pd,v501_i0,v501_i1,v501_iw,v501_iar,
        (unsigned)__atomic_load_n(&irq_entries,__ATOMIC_RELAXED),
        (unsigned)((v494_da>>6)&0xf));
"""

FIQ_START = "/* g0245d v500: redistributor audit"

FIQ_NEW = """/* g0245d v501: redistributor forensics.  Caller must have IRQs masked.
 *
 *   wk  GICR_WAKER            bit1 ProcessorSleep, bit2 ChildrenAsleep
 *   pd  GICR_ISPENDR0         is the vtimer PPI 27 pending at all?
 *   ds  GICD_CTLR.DS read from NS
 *   ds2 GICD_CTLR.DS after NS tries to set it
 *   i0  GICR_ISENABLER0 on entry
 *   i1  ... after NS clears the known-good SGI 1 enable
 *   iw  ... after NS enables PPI 27 again
 *   iar ICC_IAR1_EL1 right after a correctly encoded self-SGI 1
 */
void
g0245d_gic_probe2(unsigned int *wk, unsigned int *ds, unsigned int *ds2,
    unsigned int *pd, unsigned int *i0, unsigned int *i1,
    unsigned int *iw, unsigned int *iar)
{
\tunsigned int ctl, n, en;

\t*wk = *ds = *ds2 = *pd = *i0 = *i1 = *iw = 0;
\t*iar = 0x3ffu;
\tif (g0245d_gicr_pe == 0) {
\t\treturn;
\t}

\t__asm__ volatile("dsb sy" ::: "memory");

\t*wk = _gic_read32(g0245d_gicr_pe + GICR_WAKER);
\t*pd = _gic_read32(g0245d_gicr_pe + GICR_ISENABLER0 + 0x100u);

\tctl = gicd_read32(GICD_CTLR);
\t*ds = (ctl >> 6) & 1u;
\tgicd_write32(GICD_CTLR, ctl | (1u << 6));
\tfor (n = 0; n < 100000u; n++) {
\t\tif ((gicd_read32(GICD_CTLR) & GICD_CTLR_RWP) == 0u) {
\t\t\tbreak;
\t\t}
\t}
\t*ds2 = (gicd_read32(GICD_CTLR) >> 6) & 1u;

\ten = _gic_read32(g0245d_gicr_pe + GICR_ISENABLER0);
\t*i0 = en;

\t/* Can NS clear an enable it is not supposed to own? */
\t_gic_write32(g0245d_gicr_pe + GICR_ISENABLER0 + 0x80u,
\t    1u << G0245D_IPI_SGI);
\t__asm__ volatile("dsb sy" ::: "memory");
\t*i1 = _gic_read32(g0245d_gicr_pe + GICR_ISENABLER0);

\t/* Put it back exactly as we found it. */
\t_gic_write32(g0245d_gicr_pe + GICR_ISENABLER0, en);
\t__asm__ volatile("dsb sy" ::: "memory");

\t/* And can NS enable the vtimer PPI? */
\t_gic_write32(g0245d_gicr_pe + GICR_ISENABLER0,
\t    en | (1u << G0245D_VTIMER_INTID));
\t__asm__ volatile("dsb sy" ::: "memory");
\t*iw = _gic_read32(g0245d_gicr_pe + GICR_ISENABLER0);
\t_gic_write32(g0245d_gicr_pe + GICR_ISENABLER0 + 0x80u,
\t    (1u << G0245D_VTIMER_INTID));
\t__asm__ volatile("dsb sy" ::: "memory");

\t{
\t\tunsigned long long mp = __builtin_arm_rsr64("MPIDR_EL1");
\t\tunsigned long long sgi, a;

\t\t/* ICC_SGI1R_EL1: [15:0] target list, [23:16] Aff1,
\t\t * [39:32] Aff2, [47:44] Aff3, [55:48] INTID. */
\t\tsgi = (1ULL << 48) |
\t\t    (1ULL << (mp & 0xfULL)) |
\t\t    (((mp >> 8) & 0xffULL) << 16) |
\t\t    (((mp >> 32) & 0xffULL) << 32);
\t\t__builtin_arm_wsr64("ICC_SGI1R_EL1", sgi);
\t\t__asm__ volatile("isb" ::: "memory");
\t\ta = __builtin_arm_rsr64("ICC_IAR1_EL1");
\t\t*iar = (unsigned int)(a & 0xffffffULL);
\t\tif (*iar < 1020u) {
\t\t\t__builtin_arm_wsr64("ICC_EOIR1_EL1", a);
\t\t}
\t}
}

"""


def slice_replace(path, start, end, new, tag):
    if not os.path.exists(path):
        print("%s: MISSING" % path)
        return
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        s = f.read()
    if tag in s:
        print("%s: already %s" % (path, tag))
        return
    a = s.find(start)
    if a < 0:
        sys.exit("%s: start anchor not found" % path)
    if s.count(start) != 1:
        sys.exit("%s: start anchor not unique" % path)
    if end is None:
        b = s.find("        (unsigned)((v494_da>>6)&0xf));\n", a)
        if b < 0:
            sys.exit("%s: kit end anchor not found" % path)
        b = b + len("        (unsigned)((v494_da>>6)&0xf));\n")
    else:
        b = s.find(end, a)
        if b < 0 or b <= a:
            sys.exit("%s: end anchor not found" % path)
    s = s[:a] + new + s[b:]
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(s)
    print("%s: patched (%s)" % (path, tag))


for p in (DEV, RT_KIT):
    slice_replace(p, KIT_START, None, KIT_NEW, "v501 wk=%x ds=%x")

# pe_fiq.c: drop v500's probe + vt_off, install probe2, keep the #elif chain.
with open(FIQ, encoding="utf-8", errors="surrogateescape") as f:
    s = f.read()
if "g0245d_gic_probe2" in s:
    print("%s: already g0245d_gic_probe2" % FIQ)
else:
    a = s.find(FIQ_START)
    b = s.find("#elif defined(G0245D_GICV2)\n", a)
    if a < 0 or b < 0:
        sys.exit("pe_fiq.c: anchors not found (a=%d b=%d)" % (a, b))
    s = s[:a] + FIQ_NEW + s[b:]
    with open(FIQ, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(s)
    print("%s: patched (probe2)" % FIQ)
