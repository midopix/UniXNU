# g0245d tooling

Everything here is desensitized: no device serial, no local home or drive
paths. Scripts take paths from the environment.

| File | Purpose |
|---|---|
| `sahara_probe.py` | Probe the 900E port: is it Sahara (EDL)? Prints HELLO fields |
| `sahara_reset.py` | HELLO_RESP -> DONE -> **RESET** (software reset, no key press) |
| `sahara_debug.py` | `HELLO_RESP(mode=3)` -> MEMORY_DEBUG table -> scan RAM for panic/trace |
| `patch_v470.py` | Single-variable test: stop the heartbeat from writing UFS scratch |
| `patch_v471.py` | 4th word on the `v454` row = milliseconds since boot (stopwatch) |
| `patch_v501.py` | Redistributor forensics: WAKER / DS / ISPENDR / enable-clear vs enable-set, plus a correctly encoded self-SGI 1 |
| `build_v471.sh` | Build recipe for the v471 tree |
| `build_v501.sh` | Build recipe for the v501 tree (gates, build, prelink, payload, pack) |
| `uefi-sec-hcr-el2.patch` | Stop Mu-Silicium SEC from routing every physical IRQ to EL2 |

## What is not here

`patch_v501.py` is **incremental**: it rewrites the v500 probe block in place.
The consolidated diff that produces the whole v491..v501 tree from baseline
`aca3bea` is not published in this repository (it carries build-host receipts
and a 100k-line kernel diff); the published evidence and readings in
`diagnostics/g0245d/` are what this repository asserts.

## Conventions worth keeping

- Build gates must use **long** string literals. Short ones (`"hb307 "`,
  `"v489 gic ds="`) are folded into the constant pool by the compiler and do
  not appear in `strings`, so a missing gate result means "bad gate", not
  "bad build".
- `boot.img` is not bit-reproducible across builds (payload segment). The
  build tag printed on the panel is the version of record, not the MD5.
- Every probe that touches GIC redistributor registers while enabling an
  interrupt must run with `msr daifset, #2` around it; v499 crashed into the
  900E EDL port within a minute because it did not.
