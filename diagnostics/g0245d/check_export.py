#!/usr/bin/env python3
"""Independent offline audit-chain checker for the G0245D public evidence.

Mirrors the shape of G0345D's diagnostics check_export.py: verifies the
published file inventory against manifest.json sha256, checks desensitization,
validates the v471 evidence fields against their own stated boundaries, and
runs negative controls so a tampered export cannot pass unnoticed.

This check does NOT compile anything, repeat every original instruction audit,
or establish device execution. Read-only; BSD-2-Clause-Patent style.

Usage: python3 diagnostics/g0245d/check_export.py
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # repository root
HERE = Path(__file__).resolve().parent              # diagnostics/g0245d


def need(ok, message):
    if not ok:
        raise ValueError(message)


def check():
    m = json.loads((HERE / 'manifest.json').read_text(encoding='utf-8'))
    need(m['schema_version'] == 1, 'manifest schema')
    declared = m['files']
    # Only the files this manifest declares are audited; the rest of the repo
    # is out of scope by design (it is a real source tree, not a clean export).
    for name, entry in declared.items():
        p = ROOT / name
        need(p.is_file() and not p.is_symlink(), 'missing/linked file: ' + name)
        data = p.read_bytes()
        need(len(data) == entry['bytes'], 'byte count differs: ' + name)
        need(hashlib.sha256(data).hexdigest() == entry['sha256'],
             'sha256 differs: ' + name)
        need(b'\0' not in data, 'binary content: ' + name)

    # Desensitization: no device serial, no local home/drive paths.
    # Split literals so the detector itself carries no sensitive string.
    serial_prefix = 'S' + '0021'
    clip_prefix = 'clipboard-' + '2026'
    mnt_users = '/mnt/' + 'c/Users/'
    home_users = '/home/' + '[a-z]+/'
    drive_users = '[A-Za-z]:' + '\\\\?[\\\\/]Users[\\\\/]'
    forbidden = re.compile(
        serial_prefix + '|' + home_users + '|' + mnt_users + '|' +
        drive_users + '|' + clip_prefix, re.I)
    for name in declared:
        text = (ROOT / name).read_text(encoding='utf-8')
        need(not forbidden.search(text), 'private path/serial leaked: ' + name)

    ev = json.loads((HERE / 'evidence-summary.json').read_text(encoding='utf-8'))
    v = ev['v471']
    obs = v['observation']

    # The stopwatch word must decode to the claimed millisecond value.
    word4 = int(obs['v454_row'].split()[3], 16)
    need(word4 == obs['v454_word4_ms'] == 570480, 'stopwatch word decode mismatch')
    need(word4 > obs['wdt_bite_ticks'], 'stopwatch does not exceed BITE')

    # STS/BARK/BITE rows must match the decoded fields.
    sts, bark, bite = (int(x, 16) for x in obs['v453_row'].split()[1:4])
    need(sts == obs['wdt_sts_ticks'] == 666, 'STS decode mismatch')
    need(bark == obs['wdt_bark_ticks'] == 327680, 'BARK decode mismatch')
    need(bite == obs['wdt_bite_ticks'] == 393216, 'BITE decode mismatch')

    # Boundary discipline: every claim must carry its limits.
    for key in ('supported_boundary', 'association_limitation'):
        need(isinstance(v.get(key), str) and len(v[key]) > 40,
             'v471 missing ' + key)
    need(isinstance(v.get('not_established'), list) and len(v['not_established']) >= 3,
         'v471 not_established too thin')
    s = ev['sahara_900e']
    need(s['reset_confirmed'] is True and s['reset_confirmation'],
         'sahara reset confirmation missing')
    need(s['hello_fields']['mode'] == 2 and s['hello_fields']['length'] == 48,
         'sahara HELLO fields mismatch')

    # Receipt anchors must be 64-hex sha256 values, not placeholders.
    anchors = ev['private_receipt_sha256']
    need(len(anchors) == 3, 'receipt anchor count')
    for name, digest in anchors.items():
        need(re.fullmatch(r'[0-9a-f]{64}', digest), 'bad anchor: ' + name)
        need('PLACEHOLDER' not in digest, 'unfilled anchor: ' + name)

    # Negative controls: a tampered evidence file must be rejected by the
    # manifest check above. Verify the checker actually detects mutation.
    good = (HERE / 'evidence-summary.json').read_bytes()
    mutated = good.replace(b'570480', b'570481')
    need(mutated != good, 'negative control fixture invalid')
    need(hashlib.sha256(mutated).hexdigest() != m['files']['diagnostics/g0245d/evidence-summary.json']['sha256'],
         'negative control accepted tampered evidence')

    print(json.dumps({
        'state': 'audit-chain-check-passed',
        'files_checked': len(declared),
        'stopwatch_ms': word4,
        'sts_ticks': sts,
        'receipt_anchors': len(anchors),
        'negative_control_rejected_tamper': True,
        'device_execution_established_by_this_check': False,
    }))


if __name__ == '__main__':
    try:
        check()
    except (ValueError, KeyError, json.JSONDecodeError) as e:
        print('AUDIT_CHECK_FAILED: ' + str(e), file=sys.stderr)
        sys.exit(1)
