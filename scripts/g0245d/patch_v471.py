#!/usr/bin/env python3
"""v471: put a stopwatch on the heartbeat.

v470 (no UFS writes in the heartbeat) has been confirmed on device by the
v432 row still showing the previous boot's record (9152/9195) while this
boot's hb reads 8568 -- the scratch write is gone.  The kernel still dies,
and it dies at 8568 / 8924 / 9230, i.e. hb is NOT a clock: it is just the
reading at the instant of death.

So measure actual time.  Append a 4th word to the v454 row:
milliseconds since boot, straight off the ARM generic timer
(CNTPCT_EL0 / CNTFRQ_EL0).  Every photo then becomes a stopwatch reading.

  all photos at t ~= 8000   -> something external kills us at 8 s
  all photos at t ~= 12000  -> APSS WDT bite (BARK=10 s / BITE=12 s)
  t scattered, hb scattered -> the kernel really wedges

Pure observation: no control flow, no behaviour change.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.environ.get("XNU_WORK", ""), "osfmk/arm/arm_init.c")

src = open(path, encoding="utf-8", errors="surrogateescape").read()
if "v471 ms" in src:
    print("v471: already applied")
    sys.exit(0)

# ---- 1. the timer helper, right before g0245d_hb() -------------------
anchor_fn = "static void\ng0245d_hb(void)\n{"
helper = """/* g0245d v471 ms: monotonic milliseconds since boot, straight off the
 * ARM generic timer.  Turns each photo into a stopwatch reading so we can
 * tell a fixed-schedule kill from a real wedge. */
static unsigned int
g0245d_ms(void)
{
\tstatic unsigned long long v471_frq;
\tunsigned long long v471_pc;

\tif (v471_frq == 0ull) {
\t\t__asm__ volatile("mrs %0, cntfrq_el0" : "=r"(v471_frq));
\t\tif (v471_frq == 0ull || v471_frq < 1000ull) {
\t\t\tv471_frq = 19200000ull;
\t\t}
\t}
\t__asm__ volatile("mrs %0, cntpct_el0" : "=r"(v471_pc));
\treturn (unsigned int)(v471_pc / (v471_frq / 1000ull));
}

static void
g0245d_hb(void)
{"""

if anchor_fn not in src:
    print("v471: hb anchor not found", file=sys.stderr)
    sys.exit(1)
src = src.replace(anchor_fn, helper, 1)

# ---- 2. widen the v454 row from 3 to 4 words -------------------------
old_vals = """\t\tunsigned int vals[3];
\t\t(void)v454_row_tag[0];
\t\tvals[0] = g0245d_wdt_pet_budget;
\t\tvals[1] = g0245d_wdt_pets;
\t\tufs8996_wdt_status(wv);
\t\tvals[2] = wv[1];"""
new_vals = """\t\tunsigned int vals[4];
\t\t(void)v454_row_tag[0];
\t\tvals[0] = g0245d_wdt_pet_budget;
\t\tvals[1] = g0245d_wdt_pets;
\t\tufs8996_wdt_status(wv);
\t\tvals[2] = wv[1];
\t\t/* g0245d v471 ms: 4th word = ms since boot (the stopwatch). */
\t\tvals[3] = g0245d_ms();
\t\t{
\t\t\tstatic const char volatile v471_tag[] = "v471 ms";
\t\t\t(void)v471_tag[0];
\t\t}"""
if old_vals not in src:
    print("v471: v454 vals anchor not found", file=sys.stderr)
    sys.exit(1)
src = src.replace(old_vals, new_vals, 1)

old_loop = """\t\tg0245d_con_puts("v454");
\t\tfor (kk = 0u; kk < 3u; kk++) {"""
new_loop = """\t\tg0245d_con_puts("v454");
\t\tfor (kk = 0u; kk < 4u; kk++) {"""
if old_loop not in src:
    print("v471: v454 loop anchor not found", file=sys.stderr)
    sys.exit(1)
src = src.replace(old_loop, new_loop, 1)

open(path, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v471: applied")
