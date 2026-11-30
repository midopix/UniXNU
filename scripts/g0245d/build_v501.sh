#!/bin/bash
# g0245d XNU v501 -- build recipe (environment-variable driven).
#
# Required
#   G0245D_DEV      device repo checkout (UniXNU-g0245d-ios) at 93157b3+
#   G0245D_SOC      SoC module checkout (UniXNU-msm8996-common)
#   G0245D_UX       UniXNU runtime checkout (the tree with ./unixnu)
#   G0245D_FD       packed UEFI FD to embed, e.g. fd-bootshim-v497.bin
#   G0245D_BASEIMG  stock boot image used as the packing base
#   UNIXNU_TOOLCHAIN  cctools/clang toolchain root
#   UNIXNU_IPSW     iOS 16.5 20F66 restore IPSW
#
# Optional
#   G0245D_VER (default v501), G0245D_OUT (default $G0245D_UX/out/$G0245D_VER)
#
# Preconditions: xnu-work is at baseline aca3bea with the v501 tree already in
# place (consolidated patch applied) -- this script does not re-apply sources,
# it only refreshes the kit, gates the tree, builds, packs and names the image.
set -o pipefail

: "${G0245D_DEV:?set G0245D_DEV to the UniXNU-g0245d-ios checkout}"
: "${G0245D_SOC:?set G0245D_SOC to the UniXNU-msm8996-common checkout}"
: "${G0245D_UX:?set G0245D_UX to the UniXNU runtime checkout}"
: "${G0245D_FD:?set G0245D_FD to the packed UEFI FD}"
: "${G0245D_BASEIMG:?set G0245D_BASEIMG to the stock boot image}"
: "${UNIXNU_TOOLCHAIN:?set UNIXNU_TOOLCHAIN to the cctools/clang root}"
: "${UNIXNU_IPSW:?set UNIXNU_IPSW to the iOS 16.5 20F66 restore IPSW}"

DEV=$G0245D_DEV
SOC=$G0245D_SOC
UX=$G0245D_UX
VERSION=${G0245D_VER:-v501}
O=$UX/out/g0245d/ios-16.5-20F66/g0245d
W=$O/tree/.cache/xnu-work
OUT=${G0245D_OUT:-$UX/out/$VERSION}
FD=$G0245D_FD
BASEIMG=$G0245D_BASEIMG

export UNIXNU_TOOLCHAIN
export PATH="$UNIXNU_TOOLCHAIN/CommandLineTools/usr/bin:$UNIXNU_TOOLCHAIN/bin:$PATH"
export XNU_BOOT_PROGRESS=1
export UNIXNU_IPSW
export XNU_EXTRA_LD_ARCHIVES="-Wl,-force_load,$O/tree/build/nativeufs8996/libNativeUfs8996.a"

mkdir -p "$OUT" || exit 1
cd "$UX" || exit 1

# --- 1. source gates (fail fast, never build a tree that lost the patches) ---
git -C "$W" rev-parse --short HEAD | grep -qx aca3bea || { echo "NO_BASE_COMMIT $(git -C "$W" rev-parse --short HEAD)"; exit 1; }
grep -q 'g0245d_gic_probe2' "$W/pexpert/arm/pe_fiq.c"  || { echo NO_V501_FIQ_DEF; exit 1; }
grep -q 'g0245d_gic_probe2(&v501_wk' "$DEV/kits/g0245d/BootProgress.c" || { echo NO_V501_CALL; exit 1; }
grep -q 'DASH' "$W/osfmk/arm/arm_init.c"               || { echo NO_DASH_BASE; exit 1; }
grep -q 'GIC EL=' "$DEV/kits/g0245d/BootProgress.c"    || { echo NO_V486_KIT; exit 1; }
[ -f "$FD" ]      || { echo NO_FD "$FD"; exit 1; }
[ -f "$BASEIMG" ] || { echo NO_BASEIMG "$BASEIMG"; exit 1; }
echo "source gates OK"

for f in BootProgress.c BootProgressCore.h BootProgressDisplay.h; do
    cp -f "$DEV/kits/g0245d/$f" "$O/tree/kits/g0245d/$f" || exit 1
done

rm -f "$O/tree/build/boot-progress/BootProgress.o" \
      "$O/tree/build/boot-progress/libBootProgress.a"
OBJ=$O/tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837
rm -f "$OBJ/mach.development.bcm2837.unstripped"
rm -f "$OBJ/pexpert/arm/pe_fiq.o"

# --- 2. kernel -------------------------------------------------------------
./unixnu build kernel -D "$DEV" --os ios-16.5-20F66 \
    --local-module "soc:msm8996=$SOC" -j"$(nproc)" >"$OUT/kernel-build.log" 2>&1 \
    || { echo BUILD_FAILED; tail -80 "$OUT/kernel-build.log"; exit 1; }

./unixnu prelink --skip-prelink -D "$DEV" --os ios-16.5-20F66 \
    --local-module "soc:msm8996=$SOC" --unique-chip-id 0x47403234 \
    >"$OUT/prelink.log" 2>&1 || { echo PRELINK_FAILED; tail -20 "$OUT/prelink.log"; exit 1; }

K=$O/kernel/kernel.macho
[ -f "$K" ] || { echo NO_KERNEL; exit 1; }
SZ=$(stat -c %s "$K")
[ "$SZ" -le 25000000 ] || { echo "KERNEL_TOO_BIG $SZ"; exit 1; }

# --- 3. string gates -------------------------------------------------------
# Long tags only: short literals get folded into the constant pool and will not
# show up in `strings`, which makes them useless as build gates.
fail=0
for p in 'v501 wk=%x ds=%x' 'g0245d v493 restore v295 gic init' \
         'DASH-v3 dashboard render' 'R o=%x w=%x' 'GIC EL=' \
         'v482 ir in' 'fbr11 exit' 'v484 pmap ok'; do
    N=$(strings "$K" | grep -cF "$p" || true)
    echo "gate: $p = $N"
    [ "$N" -gt 0 ] || fail=1
done
[ "$fail" -eq 0 ] || { echo GATE_FAILED; exit 1; }

# --- 4. payload + pack -----------------------------------------------------
./unixnu payload -D "$DEV" --os ios-16.5-20F66 \
    --local-module "soc:msm8996=$SOC" --unique-chip-id 0x47403234 \
    >"$OUT/payload.log" 2>&1 || { echo PAYLOAD_FAILED; tail -20 "$OUT/payload.log"; exit 1; }
grep -q 'staged kernel stripped to' "$OUT/payload.log" || { echo NOT_STRIPPED; exit 1; }

P=$O/payload/payload.img
python3 "$DEV/tools/pack_fd.py" \
    --base "$BASEIMG" --fd "$FD" \
    --ramdisk "$P" --out "$OUT/boot.img" >"$OUT/pack.log" 2>&1 \
    || { echo PACK_FAILED; tail -20 "$OUT/pack.log"; exit 1; }

cp -f "$K" "$OUT/kernel.macho"
cp -f "$P" "$OUT/payload.img"
(cd "$OUT" && md5sum boot.img > MD5.txt)
echo "=== ${VERSION^^}_BUILD_OK ==="
cat "$OUT/MD5.txt"
