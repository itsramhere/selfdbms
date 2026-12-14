#!/usr/bin/env python3
"""Independent recomputation of X-memtable-v1 (campaign C) from raw trial artifacts.

Does not import any repository analysis code. Usage: verify_c.py <campaign_dir> <out_json>
"""
import json, math, sys
from pathlib import Path
import numpy as np
from scipy import stats

root, outp = Path(sys.argv[1]), Path(sys.argv[2])
RATES, DOMS, SYNCS = (183, 366, 549, 732), ('same', 'shadow'), ('on', 'off')
MARGIN = math.log(1/0.90)

ledger = [json.loads(l) for l in (root/'ledger.jsonl').read_text().splitlines()]
fin = {}
for e in ledger:
    if e['event'] == 'FINISHED':
        fin.setdefault(e['trial_id'], {})[e['attempt']] = e['status']

rec = {}
for tid, att in fin.items():
    a = max(att)
    assert att[a] == 'SUCCESS', tid
    t = json.loads((root/'trials'/f'{tid}_a{a}.json').read_text())
    r = t['result']; s = t['spec']
    ph = r['stall_diagnostics']['phase_histograms']
    n = r['stall_diagnostics']['commit_count']
    win = r['timestamps']['measured_window_ns']
    hold_ns = sum(ph[p]['stats']['mean'] for p in ('validate', 'wal_write', 'wal_sync', 'apply'))*n
    commits = r['stall_diagnostics']['commits']
    fs = [c['WalSyncDoneNs']-c['WalWriteDoneNs'] for c in commits]
    reads = r['operations']['read_ops_completed']
    mem = r['lsm_diagnostics']['measured_memtable_point_reads']
    rec[(s['paced_write_rate_per_sec'], 'shadow' if s.get('write_key_domain') == 'shadow' else 'same',
         'on' if s['wal_sync'] else 'off', t['triplet'])] = dict(
        tid=tid, R=r['throughput']['read_ops_per_sec'], W=r['throughput']['write_ops_per_sec'],
        R_alt=r['operations']['read_ops_completed_in_window']*1e9/win,
        hold=hold_ns/win, free=1-hold_ns/win, mem=mem/reads, flushes=r['lsm_diagnostics']['measured_flushes'],
        commits=n, hold_per_commit=hold_ns/n if n else None,
        phases={p: ph[p]['stats']['mean'] for p in ('validate', 'wal_write', 'wal_sync', 'apply', 'lock_wait', 'flush_check')},
        largest_fsync=ph['wal_sync']['stats']['max'], fsync_ge25=sum(v >= 25e6 for v in fs),
        commits_dropped=r['stall_diagnostics']['commits_dropped'], ntrace=len(commits),
        final_sstables=r['lsm_diagnostics']['final_sstables'], start=r['timestamps']['start_iso'],
        cell=t['cell'])
assert len(rec) == 160
for (w, d, sy, k), v in rec.items():
    assert v['cell'] == f'M_w{w:04d}_{d}_{sy}', (v['cell'], w, d, sy)
K = range(1, 11)

def tci(x, level=.90):
    x = np.asarray(x, float); n = len(x); m = x.mean(); sd = x.std(ddof=1)
    h = stats.t.ppf((1+level)/2, n-1)*sd/math.sqrt(n)
    return dict(mean=float(m), sd=float(sd), n=n, ci=[float(m-h), float(m+h)])

def tost(x):
    x = np.asarray(x, float); n = len(x); m = x.mean(); se = x.std(ddof=1)/math.sqrt(n)
    pl = stats.t.sf((m+MARGIN)/se, n-1); pu = stats.t.cdf((m-MARGIN)/se, n-1)
    return float(max(pl, pu))

def holm(ps):
    keys = sorted(ps, key=lambda k: ps[k]); m = len(keys); out = {}; run = 0
    for i, k in enumerate(keys):
        run = max(run, min(1, (m-i)*ps[k])); out[k] = run
    return out

out = {}
# H-M1
slopes, ranges = {}, {}
for d in DOMS:
    sl, rg = [], []
    for k in K:
        x = np.log([rec[(w, d, 'on', k)]['free'] for w in RATES])
        y = np.log([rec[(w, d, 'on', k)]['R'] for w in RATES])
        sl.append(float(np.polyfit(x, y, 1)[0])); rg.append(float(x.max()-x.min()))
    slopes[d], ranges[d] = sl, rg
a = tci(slopes['shadow']); b = tci(np.subtract(slopes['shadow'], slopes['same']))
out['H_M1'] = dict(shadow=dict(a, values=slopes['shadow'], supported=a['ci'][0] >= .8 and a['ci'][1] <= 1.25),
                   same=dict(tci(slopes['same']), values=slopes['same']),
                   diff=dict(b, supported=b['ci'][0] > 0),
                   log_free_range_on=ranges)
out['H_M1']['supported'] = out['H_M1']['shadow']['supported'] and out['H_M1']['diff']['supported']
# also log-free-range for sync off cells and the slope SE decomposition
for d in DOMS:
    resid_sd = []
    for k in K:
        x = np.log([rec[(w, d, 'on', k)]['free'] for w in RATES])
        y = np.log([rec[(w, d, 'on', k)]['R'] for w in RATES])
        p = np.polyfit(x, y, 1); e = y-np.polyval(p, x)
        resid_sd.append(float(math.sqrt((e**2).sum()/2)));
    out['H_M1'][f'resid_sd_{d}'] = resid_sd
    out['H_M1'][f'sxx_sqrt_{d}'] = [float(math.sqrt(((np.log([rec[(w, d, 'on', k)]['free'] for w in RATES]) -
                                     np.log([rec[(w, d, 'on', k)]['free'] for w in RATES]).mean())**2).sum())) for k in K]
# H-M2
data = np.array([[rec[(w, 'same', 'off', k)]['R'] for w in RATES] for k in K])
pg = stats.page_trend_test(data, predicted_ranks=[1, 2, 3, 4], method='auto')
ranks = stats.rankdata(data, axis=1)
L_hand = float((ranks*np.array([1, 2, 3, 4])).sum())
# normal approx p for L (Page): mean = n k (k+1)^2/4, var = n k^2 (k+1)(k^2-1)/144
n_, k_ = 10, 4
muL = n_*k_*(k_+1)**2/4; varL = n_*k_**2*(k_+1)*(k_**2-1)/144
r2 = tci(np.log(data[:, 0]/data[:, 3]))
out['H_M2'] = dict(L=float(pg.statistic), L_hand=L_hand, p=float(pg.pvalue), method=pg.method,
                   p_normal_hand=float(stats.norm.sf((L_hand-muL)/math.sqrt(varL))),
                   mean_ranks=ranks.mean(0).tolist(), ratio=math.exp(r2['mean']),
                   ratio_ci=[math.exp(c) for c in r2['ci']], log=r2,
                   supported=bool(pg.pvalue < .05 and r2['ci'][1] < math.log(.9)))
# H-M3
lr = [math.log(rec[(183, 'shadow', 'off', k)]['R']/rec[(732, 'shadow', 'off', k)]['R']) for k in K]
s3 = tci(lr); p3 = tost(lr)
out['H_M3'] = dict(ratio=math.exp(s3['mean']), ratio_ci=[math.exp(c) for c in s3['ci']], p_tost=p3,
                   supported=p3 < .05 and s3['ci'][0] > -MARGIN and s3['ci'][1] < MARGIN)
# H-M4
q, ps = {}, {}
for w in RATES:
    for d in DOMS:
        lq = []
        for k in K:
            on, off = rec[(w, d, 'on', k)], rec[(w, d, 'off', k)]
            C = off['R']/off['free']
            lq.append(math.log(on['R']/(C*on['free'])))
        st = tci(lq); key = f'w{w:04d}_{d}'
        q[key] = dict(Q=math.exp(st['mean']), Q_ci=[math.exp(c) for c in st['ci']], p_tost=tost(lq), sd_log=st['sd'])
        ps[key] = q[key]['p_tost']
for key, p in holm(ps).items():
    q[key]['holm_p'] = p; q[key]['equivalent'] = p < .05
out['H_M4'] = dict(combos=q, supported=all(v['equivalent'] for v in q.values()))
# H-X
flushes = [v['tid'] for v in rec.values() if v['flushes'] > 0]
cellmean = lambda w, d, sy, m: float(np.mean([rec[(w, d, sy, k)][m] for k in K]))
shadow_mem = {f'{w}_{sy}': cellmean(w, 'shadow', sy, 'mem') for w in RATES for sy in SYNCS}
shadow_mem_max_trial = max(rec[(w, 'shadow', sy, k)]['mem'] for w in RATES for sy in SYNCS for k in K)
same_mem = {sy: [cellmean(w, 'same', sy, 'mem') for w in RATES] for sy in SYNCS}
out['H_X'] = dict(flush_trials=flushes, shadow_mem=shadow_mem, shadow_mem_max_trial=shadow_mem_max_trial,
                  same_mem=same_mem,
                  supported=not flushes and all(v < .001 for v in shadow_mem.values()) and
                  all(all(a < b for a, b in zip(m, m[1:])) for m in same_mem.values()))
# Descriptives per cell
desc = {}
for w in RATES:
    for d in DOMS:
        for sy in SYNCS:
            rows = [rec[(w, d, sy, k)] for k in K]
            off = [rec[(w, d, 'off', k)] for k in K]
            cap = [o['R']/o['free'] for o in off]
            lR = np.log([r['R'] for r in rows])
            desc[f'M_w{w:04d}_{d}_{sy}'] = dict(
                R=float(np.mean([r['R'] for r in rows])), W=float(np.mean([r['W'] for r in rows])),
                hold=float(np.mean([r['hold'] for r in rows])), hold_min=min(r['hold'] for r in rows),
                hold_max=max(r['hold'] for r in rows), free=float(np.mean([r['free'] for r in rows])),
                mem=float(np.mean([r['mem'] for r in rows])), capacity=float(np.mean(cap)),
                Q=q[f'w{w:04d}_{d}']['Q'] if sy == 'on' else 1.0,
                sd_logR=float(lR.std(ddof=1)), hold_per_commit_ns=float(np.mean([r['hold_per_commit'] for r in rows])),
                phases={p: float(np.mean([r['phases'][p] for r in rows])) for p in rows[0]['phases']},
                largest_fsync_ns=max(r['largest_fsync'] for r in rows),
                largest_fsync_ns_mean=float(np.mean([r['largest_fsync'] for r in rows])),
                fsync_ge25=sum(r['fsync_ge25'] for r in rows), commits_dropped=sum(r['commits_dropped'] for r in rows),
                R_alt_maxreldiff=max(abs(r['R_alt']/r['R']-1) for r in rows),
                final_sstables=sorted({r['final_sstables'] for r in rows}))
out['cells'] = desc
# capacity ratio shadow/same (sync off)
cr = {}
for w in RATES:
    l = [math.log((rec[(w, 'shadow', 'off', k)]['R']/rec[(w, 'shadow', 'off', k)]['free']) /
                  (rec[(w, 'same', 'off', k)]['R']/rec[(w, 'same', 'off', k)]['free'])) for k in K]
    st = tci(l, .90)
    cr[w] = dict(ratio=math.exp(st['mean']), ci90=[math.exp(c) for c in st['ci']])
out['shadow_over_same_capacity'] = cr
# pooled within-rate slope (sync on), separate intercept per rate
for d in DOMS:
    num = den = 0
    for w in RATES:
        x = np.log([rec[(w, d, 'on', k)]['free'] for k in K]); y = np.log([rec[(w, d, 'on', k)]['R'] for k in K])
        x, y = x-x.mean(), y-y.mean(); num += (x*y).sum(); den += (x*x).sum()
    out.setdefault('pooled_within', {})[d] = float(num/den)
# round-level hold shares by rate and sync for comparison with calibration
out['hold_by_rate'] = {f'{w}_{sy}': float(np.mean([rec[(w, d, sy, k)]['hold'] for d in DOMS for k in K]))
                       for w in RATES for sy in SYNCS}
# temporal order: drift by round
out['run_span'] = [min(v['start'] for v in rec.values()), max(v['start'] for v in rec.values())]
outp.write_text(json.dumps(out, indent=1))
print(json.dumps({k: out[k] for k in ('H_M1', 'H_M2', 'H_M3', 'H_X', 'shadow_over_same_capacity', 'pooled_within', 'hold_by_rate')}, indent=1))
for k, v in out['H_M4']['combos'].items():
    print(k, v)
