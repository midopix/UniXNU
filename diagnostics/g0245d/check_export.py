#!/usr/bin/env python3
"""Independent offline audit-chain checker for the G0245D public evidence.

Mirrors the shape of G0345D's diagnostics check_export.py: verifies the
published file inventory against manifest.json sha256, checks desensitization,
validates the v471 and v501 evidence fields against their own stated
boundaries, and runs negative controls so a tampered export cannot pass
unnoticed.

This check does NOT compile anything, repeat every original instruction audit,
or establish device execution. Read-only; BSD-2-Clause-Patent style.

Usage: python3 diagnostics/g0245d/check_export.py
"""
import copy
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


def decode_row(row):
    """Parse 'v501 k=v k=v ...' into a dict of ints (hex values allowed)."""
    parts = row.split()
    need(parts and parts[0] == 'v501', 'row tag is not v501')
    out = {}
    for item in parts[1:]:
        need('=' in item, 'malformed field: ' + item)
        key, value = item.split('=', 1)
        try:
            out[key] = int(value, 16)
        except ValueError:
            raise ValueError('non-numeric field %s=%s' % (key, value))
    return out


def validate_v501(ev):
    """Assertions for the v501 GIC/EL1 delivery evidence."""
    v = ev['v501_gic_el1']
    r = v['readings']
    row = decode_row(v['row_v501'])

    # The row and the structured readings must agree, field by field.
    pairs = {
        'wk': 'wk_gicr_waker',
        'ds': 'ds_gicd_ctlr_before',
        'ds2': 'ds2_gicd_ctlr_after_ns_write',
        'pd': 'pd_gicr_ispendr0',
        'i': 'i_gicr_isenabler0_readback',
        'c': 'c_isenabler0_after_clear_bit1',
        'w': 'w_isenabler0_after_set_bit27',
        's': 's_icc_iar1_after_self_sgi1',
        'irq': 'irq_entries',
        'da': 'daif',
    }
    for row_key, json_key in pairs.items():
        need(row[row_key] == r[json_key],
             'v501 row/json mismatch on %s' % row_key)

    # The four claims the document rests on, asserted numerically.
    need(r['ds2_gicd_ctlr_after_ns_write'] == 0,
         'v501 claims NS write to DS failed, but ds2 is not 0')
    need(r['c_isenabler0_after_clear_bit1'] == 0,
         'v501 claims the enable clear landed, but c is not 0')
    need(r['w_isenabler0_after_set_bit27'] == 2,
         'v501 claims bit 27 did not take, but w is not 0x2')
    need(r['i_gicr_isenabler0_readback'] == 2,
         'v501 enable readback is not SGI1-only')
    need(r['s_icc_iar1_after_self_sgi1'] == 0x3ff,
         'v501 claims spurious IAR1, but s is not 0x3ff')
    need(r['irq_entries'] == 0, 'v501 claims no IRQ ever entered, irq is not 0')
    need(r['daif'] == 0, 'v501 claims DAIF unmasked, da is not 0')
    need(r['rd_offset'] == 0, 'v501 redistributor offset is not the local one')
    need('irqE=0' in v['row_gic'], 'v501 GIC row does not report irqE=0')

    for key in ('supported_boundary', 'association_limitation', 'receipt_status'):
        need(isinstance(v.get(key), str) and len(v[key]) > 40,
             'v501 missing ' + key)
    need(isinstance(v.get('not_established'), list) and len(v['not_established']) >= 4,
         'v501 not_established too thin')

    # The UEFI handoff finding must stay a finding with limits attached, and
    # must not be presented as the single cause: the effect field says so.
    h = ev['uefi_hcr_el2_handoff']
    need('irqE stayed 0' in h['effect'],
         'uefi handoff effect must record that clearing the bits did not fix delivery')
    need(isinstance(h.get('not_established'), list) and len(h['not_established']) >= 3,
         'uefi handoff not_established too thin')
    need((ROOT / h['patch']).is_file(), 'uefi handoff patch file missing')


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

    # Desensitization: no device serial, no local home/drive paths, no
    # clipboard artefact names. Scanned over every G0245D file that is
    # published, not only the manifest entries.
    # Split literals so the detector itself carries no sensitive string.
    serial_prefix = 'S' + '0021'
    clip_prefix = 'clipboard-' + '2026'
    mnt_users = '/mnt/' + 'c/Users/'
    home_users = '/home/' + '[a-z]+/'
    drive_users = '[A-Za-z]:' + '\\\\?[\\\\/]Users[\\\\/]'
    forbidden = re.compile(
        serial_prefix + '|' + home_users + '|' + mnt_users + '|' +
        drive_users + '|' + clip_prefix, re.I)
    published = [ROOT / n for n in declared]
    published += [ROOT / 'docs/devices/g0245d.md']
    published += sorted((ROOT / 'scripts/g0245d').glob('*'))
    for p in published:
        if not p.is_file():
            continue
        text = p.read_text(encoding='utf-8')
        need(not forbidden.search(text), 'private path/serial leaked: ' + p.name)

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

    validate_v501(ev)

    s = ev['sahara_900e']
    need(s['reset_confirmed'] is True and s['reset_confirmation'],
         'sahara reset confirmation missing')
    need(s['hello_fields']['mode'] == 2 and s['hello_fields']['length'] == 48,
         'sahara HELLO fields mismatch')

    # Receipt anchors must be 64-hex sha256 values, not placeholders.
    anchors = ev['private_receipt_sha256']
    need(len(anchors) >= 3, 'receipt anchor count')
    for name, digest in anchors.items():
        need(re.fullmatch(r'[0-9a-f]{64}', digest), 'bad anchor: ' + name)
        need('PLACEHOLDER' not in digest, 'unfilled anchor: ' + name)

    # Negative controls: a tampered evidence file must be rejected by the
    # manifest check above, and a doctored v501 row must be rejected by the
    # field assertions.
    good = (HERE / 'evidence-summary.json').read_bytes()
    mutated = good.replace(b'570480', b'570481')
    need(mutated != good, 'negative control fixture invalid')
    need(hashlib.sha256(mutated).hexdigest() !=
         m['files']['diagnostics/g0245d/evidence-summary.json']['sha256'],
         'negative control accepted tampered evidence')

    doctored = copy.deepcopy(ev)
    doctored['v501_gic_el1']['readings']['ds2_gicd_ctlr_after_ns_write'] = 1
    doctored['v501_gic_el1']['row_v501'] = doctored['v501_gic_el1']['row_v501'].replace(
        'ds2=0', 'ds2=1')
    try:
        validate_v501(doctored)
    except (ValueError, KeyError):
        pass
    else:
        raise ValueError('negative control accepted a doctored v501 reading')

    print(json.dumps({
        'state': 'audit-chain-check-passed',
        'files_checked': len(declared),
        'stopwatch_ms': word4,
        'sts_ticks': sts,
        'v501_ds2_ns_write_rejected': True,
        'v501_enable_clear_landed': True,
        'v501_enable_set_bit27_refused': True,
        'v501_self_sgi_not_delivered': True,
        'receipt_anchors': len(anchors),
        'negative_control_rejected_tamper': True,
        'negative_control_rejected_doctored_row': True,
        'device_execution_established_by_this_check': False,
    }))


if __name__ == '__main__':
    try:
        check()
    except (ValueError, KeyError, json.JSONDecodeError) as e:
        print('AUDIT_CHECK_FAILED: ' + str(e), file=sys.stderr)
        sys.exit(1)
