"""Descriptive measures for campaign B from the raw traces (no tests, no verdicts).

For every traced trial:
  - read-lock wait = lock_acquired - lock_enter, per read (all reads in the trace)
  - split: each read whose lock_acquired lies strictly between first and last exclusive
    acquisition is assigned to the window closed by the next exclusive acquisition; the
    window is 'after_commit' (commit release -> flush-check acquisition: closed by a
    flush_acquired) or 'after_flushcheck' (flush-check release -> next commit acquisition:
    closed by a commit lock_acquired).
Writes per-trial quantiles to a JSON and a pooled summary per entry x arm.
"""
import glob, gzip, json, os, sys
import numpy as np
import pandas as pd

trials_dir, out_path = sys.argv[1], sys.argv[2]
Q = [0.1, 0.25, 0.5, 0.75, 0.9, 0.99]
cols = ['op', 'worker', 'lock_enter', 'lock_acquired', 'lock_released', 'flush_acquired', 'flush_released']
res, pooled = {}, {}
for jf in sorted(glob.glob(os.path.join(trials_dir, '*_traced_*_a1.json'))):
    art = json.load(open(jf))
    tid = art['trial_id']
    entry, arm = tid.split('_traced_')[0], art['arm']
    pt = art['result']['phase_trace']
    df = pd.read_csv(os.path.join(trials_dir, pt['file']), usecols=cols)
    w = df[df.op == 'w']
    r = df[(df.op == 'r') & df.lock_acquired.notna()]
    commit = w.lock_acquired.dropna().to_numpy(np.int64)
    flush = w.flush_acquired.dropna().to_numpy(np.int64)
    acq = np.concatenate([commit, flush]); kind = np.concatenate([np.zeros(len(commit), int), np.ones(len(flush), int)])
    o = np.argsort(acq, kind='stable'); acq, kind = acq[o], kind[o]
    wait = (r.lock_acquired - r.lock_enter).to_numpy(np.float64) / 1e3  # us
    ra = r.lock_acquired.to_numpy(np.int64)
    inside = (ra > acq[0]) & (ra < acq[-1])
    nxt = np.searchsorted(acq, ra[inside], side='left')
    closed_by_flush = kind[nxt] == 1
    w_in = wait[inside]
    rec = dict(entry=entry, arm=arm, n_reads=int(len(r)),
               wait_us_q={str(q): float(np.quantile(wait, q)) for q in Q}, wait_us_mean=float(wait.mean()),
               share_after_commit=float(closed_by_flush.mean()),
               wait_after_commit_us_median=float(np.median(w_in[closed_by_flush])) if closed_by_flush.any() else None,
               wait_after_flushcheck_us_median=float(np.median(w_in[~closed_by_flush])) if (~closed_by_flush).any() else None,
               n_after_commit_windows=int(len(flush)), n_after_flushcheck_windows=int(len(commit)))
    res[tid] = rec
    p = pooled.setdefault(f'{entry}_{arm}', dict(wait=[], ac=[], af=[]))
    p['wait'].append(wait); p['ac'].append(w_in[closed_by_flush]); p['af'].append(w_in[~closed_by_flush])
    print(tid, rec['wait_us_q']['0.5'], rec['share_after_commit'], flush=True)

summary = {}
for key, p in sorted(pooled.items()):
    wa, ac, af = (np.concatenate(p[k]) for k in ('wait', 'ac', 'af'))
    summary[key] = dict(
        n_reads=int(len(wa)), wait_us_q={str(q): float(np.quantile(wa, q)) for q in Q}, wait_us_mean=float(wa.mean()),
        share_after_commit=float(len(ac) / (len(ac) + len(af))),
        after_commit=dict(n=int(len(ac)), q={str(q): float(np.quantile(ac, q)) for q in Q} if len(ac) else None),
        after_flushcheck=dict(n=int(len(af)), q={str(q): float(np.quantile(af, q)) for q in Q} if len(af) else None),
        hist_log10_us=np.histogram(np.log10(np.clip(wa, 1e-3, None)), bins=np.linspace(-3, 4, 71))[0].tolist())
json.dump(dict(per_trial=res, pooled=summary, note='DESCRIPTIVE ONLY; pooled over 15 traced trials per entry x arm'),
          open(out_path, 'w'), indent=1)
