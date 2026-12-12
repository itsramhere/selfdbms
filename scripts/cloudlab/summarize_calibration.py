#!/usr/bin/env python3
"""Summarize calibrate.sh envelopes into per-run and per-cell CSVs, plus feasibility.json.

feasibility.json applies the rules fixed in X_CLOUDLAB_PREREGISTRATION.md section 9
before any node data, so no judgement is made after seeing it. It reads only
feasibility numbers (CPUs, hold share, flushes), never read ratios or q errors.
"""
import csv
import json
import os
import statistics
import sys
from collections import defaultdict
from pathlib import Path

FIELDS = ('run', 'arm', 'writers', 'k_config', 'delay', 'repeat', 'status',
          'read_ops_per_sec', 'write_ops_per_sec', 'q', 'k_measured',
          'writer_share_cv', 'hold_share', 'measured_flushes', 'errors')


def row(path, planned):
    env = json.loads(path.read_text())
    res = env.get('result') or {}
    cpl = res.get('coupling') or {}
    tp = res.get('throughput') or {}
    hold = ((res.get('phase_stats') or {}).get('commit_lock_hold') or {}).get('mean_ns')
    w = tp.get('write_ops_per_sec')
    return dict(planned, status=env.get('status'), hold_share=hold*w/1e9 if hold is not None and w else None,
                read_ops_per_sec=tp.get('read_ops_per_sec'), write_ops_per_sec=tp.get('write_ops_per_sec'),
                q=cpl.get('q'), k_measured=cpl.get('k'), writer_share_cv=cpl.get('writer_share_cv'),
                measured_flushes=(res.get('lsm_diagnostics') or {}).get('measured_flushes'),
                errors=(res.get('operations') or {}).get('error_ops_count'))


MIN_CPUS = 16             # D: 4 readers + 8 writers + flush worker and runtime, unshared
MIN_HOLD_SPREAD = 0.05    # C: hold share at 732/s minus at 183/s, Lease, absolute


def feasibility(out, rows, cells):
    """Write feasibility.json; merges with an earlier one so both grids can be checked."""
    path = out/'feasibility.json'
    result = json.loads(path.read_text()) if path.exists() else {}
    cpus = os.cpu_count()
    result['d_cpus'] = dict(logical_cpus=cpus, minimum=MIN_CPUS, ok=cpus is not None and cpus >= MIN_CPUS)
    hold = {}
    for (arm, w, k, d), rs in cells.items():
        vals = [r['hold_share'] for r in rs if r['hold_share'] is not None]
        if arm == 'AMIN' and d.startswith('p') and vals:
            hold[int(d[1:])] = statistics.fmean(vals)
    if 183 in hold and 732 in hold:
        spread = hold[732]-hold[183]
        result['c_hold_share'] = dict(by_rate=hold, spread=spread, minimum=MIN_HOLD_SPREAD,
                                      run_c=spread >= MIN_HOLD_SPREAD)
    w8 = [r for r in rows if r['status'] == 'SUCCESS' and r['writers'] == 8]
    if w8:
        result['memtable_w8'] = dict(max_flushes_per_window=max(r['measured_flushes'] or 0 for r in w8),
                                     rule='memtable stays 1 MiB whatever this shows; flushes are reported per trial')
    path.write_text(json.dumps(result, indent=2, sort_keys=True)+'\n')


def main(out):
    out = Path(out)
    rows = []
    for line in (out/'runlist.tsv').read_text().splitlines():
        idx, arm, w, k, d, rep = line.split('\t')
        planned = dict(run=idx, arm=arm, writers=int(w), k_config=int(k), delay=d, repeat=int(rep))
        path = out/'runs'/f'{idx}_{arm}_w{w}_k{k}_d{d}_r{rep}.json'
        rows.append(row(path, planned) if path.exists() else dict(planned, status='MISSING'))
    with open(out/'summary.csv', 'w', newline='') as f:
        csv.DictWriter(f, FIELDS).writeheader()
        csv.DictWriter(f, FIELDS).writerows(rows)
    cells = defaultdict(list)
    for r in rows:
        if r['status'] == 'SUCCESS':
            cells[(r['arm'], r['writers'], r['k_config'], r['delay'])].append(r)
    keys = ('read_ops_per_sec', 'write_ops_per_sec', 'q', 'k_measured', 'hold_share')
    with open(out/'summary_cells.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['arm', 'writers', 'k_config', 'delay', 'n'] + [f'mean_{k}' for k in keys] + ['max_flushes'])
        for cell in sorted(cells):
            rs = cells[cell]
            means = [statistics.fmean(r[k] for r in rs if r[k] is not None) if any(r[k] is not None for r in rs) else '' for k in keys]
            w.writerow(list(cell) + [len(rs)] + means + [max(r['measured_flushes'] or 0 for r in rs)])
    feasibility(out, rows, cells)
    bad = [r for r in rows if r['status'] != 'SUCCESS']
    if bad:
        print(f'{len(bad)} of {len(rows)} runs not successful', file=sys.stderr)


if __name__ == '__main__':
    main(sys.argv[1])
