# v471 watchdog / stopwatch evidence audit

Read-only audit of flashed G0245D boot image MD5
`bc6a1831d23ae52e0aff704be815b5da` (kernel SHA256
`a4118c4923ed24538214a77cb74700da7ec6a0f541c5b6cf55fda47c12f7b9e5`).
No source, configuration, image or device change was made by this audit.

## What was flashed and when

- `state.json` reports `result=ok`, `version=v471`, flash at
  `2026-11-29 21:30:05`, 1.9 s, serial `$G0245D_SERIAL`.
- The local `boot.img` MD5 matches the flashed MD5; size 56,741,888 bytes.
- Two photos were taken at ~21:31, about one minute after the flash and
  after the console had frozen.

## What the photos show

- The `v454` row reads `00000000 000021e3 000002b0 0008b470`. v471 widened
  this row from three to four words; word 4 is monotonic milliseconds read
  from `CNTPCT_EL0 / CNTFRQ_EL0`. `0x8b470` = 570,480 decimal.
- The `v453` row reads `00000001 0000029a 00050000 00060000`: EN=1,
  STS=`0x29a`=666 ticks, BARK=`0x50000`, BITE=`0x60000`. At the 32768 Hz
  APSS WDT clock, STS ~= 20 ms, BARK = 10 s, BITE = 12 s.
- `hb307` reads `8720/8677 v371 asid`; the prior boot's persisted snapshot in
  `v432` held hb=9152 / trace=9195.
- The diagnostic rows in both photos are byte-for-byte identical.

## What is supported

- Under the association to the flashed image, the 12 s APSS-WDT-bite
  explanation does **not** fit: the rendered stopwatch is ~570 s, about
  47x BITE, and STS shows the watchdog was petted ~20 ms before the freeze.
- `hb` is not an elapsed-time counter. The v470 experiment removed the UFS
  scratch write from the heartbeat yet hb *decreased* (9230 -> 8568/8924),
  which rules out "hb is a clock" and "the UFS write stalls the heartbeat".
- The device reached at least `v371 asid` / `v363 post` on this boot.

## What is not established

- Whether `CNTPCT_EL0` is zeroed on warm reset. If it is not, 570,480 ms is
  an accumulator since a prior reset, not boot-relative uptime. This is the
  single largest open question in interpreting the stopwatch.
- The exact fault PC or exception class at the wedge; no panic log or
  debugger state was captured.
- The cause of the lost 900E observation window after v469's permanent
  petting. Sahara RESET was accepted, but the device did not re-enumerate
  as fastboot, 900E, or a serial port within 150 s.
- Any mountroot, launchd or userland progress.

## Association limitation

Photo identity and chronology support association with the flashed image but
do not independently prove the image hash or the flash transfer. Flash
identity is anchored separately by the private receipt whose sha256 is
recorded in `diagnostics/g0245d/evidence-summary.json`.

## Sahara transport finding

The 900E port returns a fixed 48-byte packet to every write:
`01 00 00 00 | 30 00 00 00 | 02 00 00 00 | 01 00 00 00 | 00 04 00 00 | 02 00 00 00`.
These fields match Sahara v2 HELLO (cmd=1, len=0x30, version=2,
version_min=1, max_cmd_len=0x400, mode=2 IMAGE_TX_PENDING), not AT/DIAG.
The sequence HELLO_RESP -> END_TX -> DONE -> DONE_RESP -> RESET ->
RESET_RESP completed, and the pipeline logged `device enumeration cleared`
at 19:01:52. Earlier "software-unrecoverable 900E" notes were based on AT
commands and are superseded.

JSON evidence: `diagnostics/g0245d/evidence-summary.json`.
Reproduction script: `scripts/g0245d/gen_receipts.py`.
