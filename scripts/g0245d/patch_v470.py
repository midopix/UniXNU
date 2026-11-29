#!/usr/bin/env python3
"""v470: stop UFS scratch writes from inside the heartbeat.

Hypothesis: every scratch write polls the UFS doorbell for up to 1e6
iterations with interrupts off, and g0245d_hb() only pets the APSS
watchdog once per heartbeat.  A stalled UFS transfer therefore freezes
the heartbeat (screen shows hb307 9230/9187 and never advances) and the
APSS WDT bites ~12s later -- what looks like an "8s reset loop".

v470 removes the write entirely (the divider still ticks) so the next
boot either sails past hb 9230 (UFS is guilty) or freezes at the same
spot (UFS is innocent, look elsewhere).
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.environ.get("XNU_WORK", ""), "osfmk/arm/arm_init.c")

src = open(path, encoding="utf-8", errors="surrogateescape").read()
if "v470 no hb ufs" in src:
    print("v470: already applied")
    sys.exit(0)

old = """\t\tif ((++v446_div & 1u) == 0u) {\n\t\t\tufs8996_scratch_write(0x53434730u,"""
new = """\t\t/* g0245d v470 no hb ufs: one scratch write polls the UFS\n\t\t * doorbell for up to 1e6 iterations with interrupts off, while\n\t\t * the heartbeat pets the watchdog only once.  A stuck transfer\n\t\t * freezes the heartbeat and the WDT bites ~12s later.  Stop\n\t\t * writing from the heartbeat; the divider still advances. */\n\t\tstatic const char volatile v470_tag[] = "v470 no hb ufs";\n\t\t(void)v470_tag[0];\n\t\t++v446_div;\n\t\tif (0) {\n\t\t\tufs8996_scratch_write(0x53434730u,"""

if old not in src:
    print("v470: anchor not found", file=sys.stderr)
    sys.exit(1)

src = src.replace(old, new, 1)
open(path, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v470: applied")
