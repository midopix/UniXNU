# G0245D public evidence chain

This directory mirrors the audit-chain shape used by
`Yuanchu000I/UniXUN-g0345d` (`device/g0345d-ios16.5`). It makes each published
claim carry its own evidence boundary instead of standing as a bare assertion.

Files (paths relative to the repository root, listed in `manifest.json`):

- `diagnostics/g0245d/evidence-summary.json` — machine-readable summary of
  the v471 stopwatch observation and the Sahara/900E finding. Every claim has
  `supported_boundary`, `not_established`, and `association_limitation`.
- `docs/evidence/v471-watchdog-stopwatch.md` — the human-readable audit note.
- `diagnostics/g0245d/manifest.json` — sha256/byte inventory of the published
  evidence files (not a whole-repository manifest).
- `diagnostics/g0245d/check_export.py` — offline checker: verifies hashes,
  desensitization, field decoding, and runs negative controls. It explicitly
  does **not** establish device execution.

`private_receipt_sha256` in `evidence-summary.json` anchors three private
receipts (build, photo observation, Sahara-reset zombie state). The receipts
contain local paths and the device serial and are **not** distributed here;
their sha256 anchors let a holder of the private receipts verify that the
public claims were derived from the same source records.

## Reproduce the check

```sh
python3 diagnostics/g0245d/check_export.py
# {"state":"audit-chain-check-passed","files_checked":2,
#  "stopwatch_ms":570480,"sts_ticks":666,"receipt_anchors":3,
#  "negative_control_rejected_tamper":true,
#  "device_execution_established_by_this_check":false}
```

Regenerating the private receipts is done by `scripts/g0245d/gen_receipts.py`,
which lives in the private tree (it needs the local paths and serial). Only
its sha256 anchors are published.
