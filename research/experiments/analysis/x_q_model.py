#!/usr/bin/env python3
"""Generalized reads-per-reader-per-commit (q) model; reads artifacts only, never launches trials.

Measured q = R/(rW), with R and W in-window read and commit throughput summed
over all workers and r the reader count.

Model. With saturated writers on a writer-preferring lock, every exclusive
release opens one reader admission window, and a reader is admitted at most
once per window. Releases arrive every C = 1/(kW) seconds, where k is the
measured exclusive acquisitions per commit and W is summed over all N writers,
so N enters only through W. A reader released at a window spends h + o (its
read hold plus its time outside the lock, I/O included) before it asks again,
so it is next admitted ceil((h + o)/C) windows later:

    m     = max(1, ceil((h + o)/C))     windows per read
    q_hat = k / m
    w_hat = m*C - (h + o)               predicted read-lock wait

h and o come from phase_stats; neither is a function of R, so q_hat is a
prediction. Readers are closed-loop, so a reader's rate is 1/E[cycle] (renewal
reward) and means of h and o suffice even when read costs are mixed. Near an
integer value of x = (h + o)/C the step makes the prediction fragile: such
trials are flagged `boundary` and not scored.

q_hat_jitter = k/(x + 1/2) for x >= 1 (k below) is a secondary, exploratory
variant: it assumes the reader's arrival phase within a window is uniform,
which removes the step. It is reported, not scored.

w_hat is exploratory. It assumes equal windows and no jitter; under k = 2 the
commit-to-flush-check window is much shorter than the next one, so a random
arrival waits longer than the mean window suggests (inspection paradox).

Trace check. With trace_phases, every read's lock acquisition is placed in the
window closed by the next exclusive acquisition after it. Acquisitions bound the
windows, not releases: a release is stamped after Unlock returns, so a reader it
admits can stamp first, while an acquisition is stamped after Lock returns,
which is after every reader in the window has released. `repeat_share` is the
fraction of reads that repeat a reader's window. Above REPEAT_LIMIT the status
gains `+repeats`; it is a diagnostic, not an exclusion, because cheap reads
(misses that skip I/O, memtable hits) legitimately re-enter within one window
whenever no writer is queued yet.
`a_trace` is reads per reader per window, measured. Exclusive acquisitions by
the flush worker are not traced and not counted in k.
"""
import argparse
import bisect
import csv
import gzip
import json
import math
from pathlib import Path
import sys

BOUNDARY = 0.10      # |x - round(x)| below this, for x >= 0.9, is flagged
REPEAT_LIMIT = 0.05  # repeat_share above this adds +repeats to the status
FIELDS = ('trial', 'arm', 'readers', 'writers', 'k', 'W', 'R', 'q', 'C_ns', 'h_ns', 'o_ns',
          'x', 'm', 'q_hat', 'q_error', 'q_hat_jitter', 'q_jitter_error', 'w_meas_ns', 'w_hat_ns', 'w_error',
          'a_trace', 'repeat_share', 'status')


def renewal(k, w_per_sec, h_ns, o_ns):
    """Return (C_ns, x, m, q_hat, w_hat_ns) for the renewal model."""
    if not (k >= 1 and w_per_sec > 0 and h_ns >= 0 and o_ns >= 0):
        raise ValueError(f'invalid model inputs k={k} W={w_per_sec} h={h_ns} o={o_ns}')
    c_ns = 1e9 / (k * w_per_sec)
    x = (h_ns + o_ns) / c_ns
    m = max(1, math.ceil(x - 1e-12))
    return c_ns, x, m, k / m, m * c_ns - (h_ns + o_ns)


def on_boundary(x):
    return x >= 1 - BOUNDARY and abs(x - round(x)) < BOUNDARY


def _ns(row, name):
    v = row[name]
    return int(v) if v != '' else None


def trace_admission(path, readers):
    """Measure reads per reader per window and the share of repeated windows."""
    acquisitions, reads = [], []
    with gzip.open(path, 'rt', newline='') as f:
        for row in csv.DictReader(f):
            if row['op'] == 'w':
                for name in ('lock_acquired', 'flush_acquired'):
                    t = _ns(row, name)
                    if t is not None:
                        acquisitions.append(t)
            else:
                t = _ns(row, 'lock_acquired')
                if t is not None:
                    reads.append((int(row['worker']), t))
    acquisitions.sort()
    if len(acquisitions) < 2 or not reads:
        return None, None
    lo, hi = acquisitions[0], acquisitions[-1]
    seen, inside = set(), 0
    for worker, t in reads:
        if lo < t < hi:
            inside += 1
            seen.add((worker, bisect.bisect_left(acquisitions, t)))
    windows = len(acquisitions) - 1
    if inside == 0:
        return 0.0, None
    return len(seen) / (readers * windows), 1 - len(seen) / inside


def analyze(env_path, use_trace=True):
    env_path = Path(env_path)
    env = json.loads(env_path.read_text(encoding='utf-8'))
    res = env.get('result') or {}
    cpl, ps = res.get('coupling'), res.get('phase_stats')
    row = dict(trial=env.get('trial_id'), arm=env.get('arm'))
    if env.get('status') != 'SUCCESS' or not cpl or not ps:
        return dict(row, status='no_phase_stats' if env.get('status') == 'SUCCESS' else 'failed')
    k, w, r = cpl.get('k') or 0, cpl['write_ops_per_sec'], cpl['readers']
    h, o = ps['read_lock_hold']['mean_ns'], ps['reader_outside_lock']['mean_ns']
    row.update(readers=r, writers=cpl['writers'], k=k, W=w, R=cpl['read_ops_per_sec'], q=cpl['q'], h_ns=h, o_ns=o,
               w_meas_ns=ps['read_lock_wait']['mean_ns'])
    if r == 0 or w <= 0 or k < 1:
        return dict(row, status='no_coupling')
    c, x, m, q_hat, w_hat = renewal(k, w, h, o)
    q_jit = k / (x + 0.5) if x >= 1 else k
    row.update(C_ns=c, x=x, m=m, q_hat=q_hat, q_error=q_hat/row['q'] - 1 if row['q'] else None,
               q_hat_jitter=q_jit, q_jitter_error=q_jit/row['q'] - 1 if row['q'] else None,
               w_hat_ns=w_hat, w_error=(w_hat - row['w_meas_ns']) / c)
    status = 'boundary' if on_boundary(x) else 'scored'
    trace = res.get('phase_trace')
    if use_trace and trace and trace.get('file'):
        tpath = env_path.with_name(trace['file'])
        if tpath.exists():
            row['a_trace'], row['repeat_share'] = trace_admission(tpath, r)
            if trace.get('overwritten'):
                status += '+ring_overwrote'
            if row['repeat_share'] is not None and row['repeat_share'] > REPEAT_LIMIT:
                status += '+repeats'
    return dict(row, status=status)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('envelopes', nargs='+', help='trial or adhoc envelope JSON files')
    p.add_argument('--out', help='CSV output (default stdout)')
    p.add_argument('--no-trace', action='store_true', help='skip phase trace files')
    args = p.parse_args(argv)
    rows = [analyze(e, not args.no_trace) for e in args.envelopes]
    out = open(args.out, 'w', newline='') if args.out else sys.stdout
    writer = csv.DictWriter(out, FIELDS, extrasaction='ignore')
    writer.writeheader()
    writer.writerows(rows)
    if args.out:
        out.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
