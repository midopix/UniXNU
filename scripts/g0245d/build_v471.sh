#!/bin/bash
# v471 build pipeline: v470 (no UFS in heartbeat) + a millisecond stopwatch
# on the v454 row so every photo is a timing measurement.
set -o pipefail

# Machine-independent build recipe. Every host-specific path comes from the
# environment (source g0245d-env.sh, or set these on a fresh machine).
#   G0245D_BASE   base directory holding repos + runtime   (e.g. $HOME)
#   G0245D_DEV    device repo  UniXNU-g0245d-ios
#   G0245D_SOC    SoC module   UniXNU-msm8996-common
#   G0245D_UX     UniXNU-runtime with ./unixnu driver
#   G0245D_PATCH  path to patch_v471.py (this directory by default)
BASE=${G0245D_BASE:-$HOME}
DEV=${G0245D_DEV:-$BASE/UniXNU-g0245d-ios}
SOC=${G0245D_SOC:-$BASE/UniXNU-msm8996-common}
UX=${G0245D_UX:-$BASE/UniXNU-runtime}
O=$UX/out/g0245d/ios-16.5-20F66/g0245d
W=$O/tree/.cache/xnu-work
OUT=${G0245D_OUT:-$BASE/g0245d-auto/auto/v471}
PATCH=${G0245D_PATCH:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/patch_v471.py}

[ -f "$BASE/g0245d-env.sh" ] && source "$BASE/g0245d-env.sh"
mkdir -p "$OUT"
cd "$UX" || exit 1

[ -f "$W/osfmk/arm/arm_init.c" ] || { echo "NO_ARM_INIT"; exit 1; }
[ -f "$PATCH" ] || { echo "NO_PATCH"; exit 1; }

# --- 1. patch ---------------------------------------------------------
cp -f "$W/osfmk/arm/arm_init.c" "$OUT/arm_init.c.before-v471" 2>/dev/null
XNU_WORK=$W python3 "$PATCH" "$W/osfmk/arm/arm_init.c" || { echo PATCH_FAILED; exit 1; }

# --- 2. kernel --------------------------------------------------------
./unixnu build kernel -D "$DEV" --os ios-16.5-20F66 \
    --local-module "soc:msm8996=$SOC" -j"$(nproc)" >"$OUT/kernel-build.log" 2>&1 \
    || { echo BUILD_FAILED; tail -40 "$OUT/kernel-build.log"; exit 1; }

./unixnu prelink --skip-prelink -D "$DEV" --os ios-16.5-20F66 \
    --local-module "soc:msm8996=$SOC" --unique-chip-id 0x47403234 \
    >"$OUT/prelink.log" 2>&1 || { echo PRELINK_FAILED; tail -20 "$OUT/prelink.log"; exit 1; }

K=$O/kernel/kernel.macho
[ -f "$K" ] || { echo "NO_KERNEL"; exit 1; }
SZ=$(stat -c %s "$K")
[ "$SZ" -le 25000000 ] || { echo "KERNEL_TOO_BIG $SZ"; exit 1; }

# --- 3. gates ---------------------------------------------------------
fail=0
for p in 'v471 ms' 'v470 no hb ufs' 'v454 pet budget' 'v453 wdt row' \
         'v452 wdt pet' 'v442' 'v435' 'v433 ud row' 'v407' \
         'v374 c7' 'v371 lr' 'v363 post' ; do
    N=$(strings "$K" | grep -cF "$p" || true)
    echo "gate: $p = $N"
    [ "$N" -gt 0 ] || fail=1
done
[ "$fail" -eq 0 ] || { echo GATE_FAILED; exit 1; }

# --- 4. payload + boot image -----------------------------------------
./unixnu payload -D "$DEV" --os ios-16.5-20F66 \
    --local-module "soc:msm8996=$SOC" --unique-chip-id 0x47403234 \
    >"$OUT/payload.log" 2>&1 || { echo PAYLOAD_FAILED; tail -20 "$OUT/payload.log"; exit 1; }

P=$O/payload/payload.img
python3 "$DEV/tools/pack_fd.py" \
    --base "$DEV/assets/stock-boot-trimmed.img" \
    --fd "$DEV/assets/GOOD-fd-bootshim-v195.bin" \
    --ramdisk "$P" --out "$OUT/boot.img" >"$OUT/pack.log" 2>&1 \
    || { echo PACK_FAILED; tail -20 "$OUT/pack.log"; exit 1; }

cp -f "$K" "$OUT/kernel.macho"
cp -f "$P" "$OUT/payload.img"
(cd "$OUT" && md5sum boot.img > MD5.txt)
echo "=== DONE ==="
cat "$OUT/MD5.txt"
