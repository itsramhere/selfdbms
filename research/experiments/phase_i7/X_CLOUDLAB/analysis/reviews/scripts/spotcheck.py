"""Independent recomputation of a_trace and repeat_share (prereg Section 7.5).

Written from the preregistration text, not by calling x_q_model. Uses numpy.
Windows are bounded by exclusive acquisitions (writer commit lock_acquired and
flush_acquired). Each read (by its lock_acquired) is placed in the window closed by
the next exclusive acquisition. N = reads strictly between the first and last
acquisition; P = distinct (reader, window) pairs; a_trace = P/(r * windows);
repeat_share = 1 - P/N. Wrap handling per 7.5 (only applied if overwritten > 0).
"""
import gzip, json, sys
import numpy as np


def load(path):
    with gzip.open(path, 'rt') as f:
        header = f.readline().strip().split(',')
        idx = {n: i for i, n in enumerate(header)}
        rw, rt, acq, firsts = [], [], [], {}
        for line in f:
            c = line.rstrip('\n').split(',')
            op, w = c[idx['op']], int(c[idx['worker']])
            le, la = c[idx['lock_enter']], c[idx['lock_acquired']]
            st = [int(v) for v in (le, la) if v]
            if st:
                key = (op, w)
                firsts[key] = min(firsts.get(key, min(st)), min(st))
            if op == 'w':
                if la:
                    acq.append(int(la))
                fa = c[idx['flush_acquired']]
                if fa:
                    acq.append(int(fa))
            elif la:
                rw.append(w); rt.append(int(la))
    return np.array(rw), np.array(rt, dtype=np.int64), np.sort(np.array(acq, dtype=np.int64)), firsts


def measure(path, readers, overwritten):
    rw, rt, acq, firsts = load(path)
    if overwritten:
        acq = acq[acq >= max(firsts.values())]
    lo, hi = acq[0], acq[-1]
    m = (rt > lo) & (rt < hi)
    win = np.searchsorted(acq, rt[m], side='left')
    pairs = np.unique(win.astype(np.int64) * 1000 + rw[m])
    n, p = int(m.sum()), len(pairs)
    return p / (readers * (len(acq) - 1)), 1 - p / n, n, p, len(acq) - 1


if __name__ == '__main__':
    trials_dir, analysis_json = sys.argv[1], sys.argv[2]
    out = json.load(open(analysis_json))
    for tid in sys.argv[3:]:
        art = json.load(open(f'{trials_dir}/{tid}_a1.json'))
        pt = art['result']['phase_trace']
        r = art['result']['coupling']['readers']
        a, rs, n, p, w = measure(f'{trials_dir}/{pt["file"]}', r, pt['overwritten'])
        j = out['trials'][tid]
        print(f'{tid}: mine a_trace={a:.12f} repeat_share={rs:.12f} (N={n}, P={p}, windows={w}) | '
              f'json a_trace={j["a_trace"]:.12f} repeat_share={j["repeat_share"]:.12f} | '
              f'match={abs(a-j["a_trace"])<1e-12 and abs(rs-j["repeat_share"])<1e-12}')
