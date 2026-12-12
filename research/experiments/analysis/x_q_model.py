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

Two predictors, fixed before any campaign data (X_CLOUDLAB_PREREGISTRATION.md
section 7):

  step (primary)    q_hat        = k / max(1, ceil(x))
  smooth (secondary) q_hat_smooth = k / max(1, x + 1/2)

Step assumes every cycle has the same length h + o, so a reader always skips
the same number of windows. Its domain is k >= 1, W > 0, h, o >= 0; clipping at
m = 1 caps it at k (a reader cannot be admitted twice in one window). It jumps
by k/m - k/(m+1) at every integer x, so trials within BOUNDARY of an integer
(x >= 0.9) are flagged `boundary`.

Smooth assumes cycle lengths vary from cycle to cycle by at least one window,
so the fractional part of a cycle's length in windows is uniform and
E[ceil(X)] = E[X] + 1/2. The max(1, .) clip is the same cap at k, and is
continuous: smooth equals k for x <= 1/2 and has no jump anywhere. It is not
undefined near integers, so it has no boundary flag of its own; for paired
comparison both predictors are scored on the same trials.

w_hat is exploratory. It assumes equal windows and no jitter; under k = 2 the
commit-to-flush-check window is much shorter than the next one, so a random
arrival waits longer than the mean window suggests (inspection paradox).

Trace check. With trace_phases, every read's lock acquisition is placed in the
window closed by the next exclusive acquisition after it. Acquisitions bound the
windows, not releases: a release is stamped after Unlock returns, so a reader it
admits can stamp first, while an acquisition is stamped after Lock returns,
which is after every reader in the window has released. `repeat_share` is the
fraction of reads that repeat a reader's window: 1 - P/N, where N counts reads
whose lock acquisition lies strictly between the first and last traced exclusive
acquisition and P counts the distinct (reader, window) pairs among them. It is
computed per trial and never pooled across trials. Above REPEAT_LIMIT (strictly) the status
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
          'x', 'm', 'q_hat', 'q_error', 'q_hat_smooth', 'q_smooth_error', 'w_meas_ns', 'w_hat_ns', 'w_error',
          'a_trace', 'repeat_share', 'status')


def renewal(k, w_per_sec, h_ns, o_ns):
    """Return (C_ns, x, m, q_hat, w_hat_ns) for the renewal model."""
    if not (k >= 1 and w_per_sec > 0 and h_ns >= 0 and o_ns >= 0):
        raise ValueError(f'invalid model inputs k={k} W={w_per_sec} h={h_ns} o={o_ns}')
    c_ns = 1e9 / (k * w_per_sec)
    x = (h_ns + o_ns) / c_ns
    m = max(1, math.ceil(x - 1e-12))
    return c_ns, x, m, k / m, m * c_ns - (h_ns + o_ns)


def smooth(k, x):
    """Secondary predictor k / max(1, x + 1/2); continuous, capped at k."""
    return k / max(1.0, x + 0.5)


def on_boundary(x):
    return x >= 1 - BOUNDARY and abs(x - round(x)) < BOUNDARY


def boundary_distance(x):
    """Distance from x to the nearest integer, in windows."""
    return abs(x - round(x))


DISTANCE_BINS = ((0.0, BOUNDARY), (BOUNDARY, 0.25), (0.25, 0.5 + 1e-12))


def distance_bin(x):
    """Residual bin: 'x<0.5' (both predictors give k), else by distance to an integer."""
    if x < 0.5:
        return 'x<0.5'
    d = boundary_distance(x)
    for lo, hi in DISTANCE_BINS:
        if lo <= d < hi:
            return f'd[{lo:.2f},{min(hi, .5):.2f})'
    raise ValueError(x)


def fit_metrics(pairs):
    """Agreement of predictions with measurements over (q, q_hat) pairs.

    Absolute errors are in q units (reads per reader per commit); relative error is
    q_hat/q - 1 and is defined only for q > 0 (MAPE reports its own n).
    """
    pairs = [(q, p) for q, p in pairs if q is not None and p is not None]
    out = dict(n=len(pairs), mae=None, rmse=None, max_abs_error=None, mape=None, mape_n=0,
               mean_relative_error=None, max_abs_relative_error=None)
    if not pairs:
        return out
    err = [p - q for q, p in pairs]
    rel = [p / q - 1 for q, p in pairs if q > 0]
    out.update(mae=sum(map(abs, err)) / len(err), rmse=math.sqrt(sum(e * e for e in err) / len(err)),
               max_abs_error=max(map(abs, err)), mape_n=len(rel))
    if rel:
        out.update(mape=sum(map(abs, rel)) / len(rel), mean_relative_error=sum(rel) / len(rel),
                   max_abs_relative_error=max(map(abs, rel)))
    return out


def _ns(row, name):
    v = row[name]
    return int(v) if v != '' else None


def trace_admission(path, readers, wrapped=False):
    """Measure reads per reader per window and the share of repeated windows.

    wrapped: some worker's ring overwrote operations (phase_trace.overwritten > 0).
    """
    acquisitions, reads, first = [], [], {}
    with gzip.open(path, 'rt', newline='') as f:
        for row in csv.DictReader(f):
            worker = (row['op'], int(row['worker']))
            stamps = [t for t in (_ns(row, 'lock_enter'), _ns(row, 'lock_acquired')) if t is not None]
            if stamps:
                first[worker] = min(first.get(worker, stamps[0]), *stamps)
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
    if wrapped and first:
        # A wrapped ring keeps only its worker's latest operations. Count windows
        # only from the first acquisition after every worker's earliest recorded
        # operation, so no window is missing reads that a ring dropped.
        start = max(first.values())
        acquisitions = [t for t in acquisitions if t >= start]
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
    q_sm = smooth(k, x)
    row.update(C_ns=c, x=x, m=m, q_hat=q_hat, q_error=q_hat/row['q'] - 1 if row['q'] else None,
               q_hat_smooth=q_sm, q_smooth_error=q_sm/row['q'] - 1 if row['q'] else None,
               w_hat_ns=w_hat, w_error=(w_hat - row['w_meas_ns']) / c)
    status = 'boundary' if on_boundary(x) else 'scored'
    trace = res.get('phase_trace')
    if use_trace and trace and trace.get('file'):
        tpath = env_path.with_name(trace['file'])
        if tpath.exists():
            row['a_trace'], row['repeat_share'] = trace_admission(tpath, r, bool(trace.get('overwritten')))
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
