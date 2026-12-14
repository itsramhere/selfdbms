#!/usr/bin/env python3
"""Independent recomputation of Campaign D (X-clwriters-v1) from raw trial artifacts.

Does not import the frozen analysis. Usage: verify_d.py <campaign dir> <committed json> <sens json> <outdir>
"""
import json, math, sys, glob, os, statistics as st
from datetime import datetime, timezone
from scipy import stats

root, committed, sensjson, outdir = sys.argv[1:5]
TOL, SENS = 0.15, (0.10, 0.20)
BANDS = {'second': (1.90, 2.10), 'inline': (0.95, 1.05)}
WS, TS, ARMS = (1, 2, 4, 8), ('second', 'inline'), ('A', 'AMIN')


def ts(s):
    s = s.rstrip('Z')
    if '.' in s:
        a, b = s.split('.')
        s = a + '.' + b[:6]
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


# ledger: last attempt per trial, start/end
ledger = [json.loads(l) for l in open(os.path.join(root, 'ledger.jsonl'))]
fin = {}
for row in ledger:
    if row['event'] == 'FINISHED':
        fin[row['trial_id']] = row
assert len(fin) == 160, len(fin)
assert all(r['status'] == 'SUCCESS' and r['attempt'] == 1 for r in fin.values())

recs = {}
for tid, row in fin.items():
    a = json.load(open(os.path.join(root, 'trials', f"{tid}_a{row['attempt']}.json")))
    res = a['result']
    sp = a['spec']
    w = sp['writer_concurrency']; r = sp['reader_concurrency']
    cell = a['cell']; ent, trt = cell.rsplit('_', 1)
    assert a['status'] == 'SUCCESS' and res['status'] == 'SUCCESS'
    assert sp['write_key_domain'] == 'disjoint' and sp['reader_delay_us'] == 20 and sp['memtable_threshold_bytes'] == 1 << 20
    assert sp.get('inline_flush_check', False) == (trt == 'inline')
    win = res['timestamps']['measured_window_ns'] / 1e9
    ops = res['operations']
    R = ops['read_ops_completed_in_window'] / win
    W = ops['write_ops_completed_in_window'] / win
    q = R / (r * W)
    cpl, ps = res['coupling'], res['phase_stats']
    k = ps['acquisitions_per_commit']
    h = ps['read_lock_hold']['mean_ns']; o = ps['reader_outside_lock']['mean_ns']
    C = 1e9 / (k * W)
    x = (h + o) / C
    m = max(1, math.ceil(x - 1e-12))
    qs = k / m
    qsm = k / max(1.0, x + 0.5)
    boundary = x >= 0.9 and abs(x - round(x)) < 0.10
    pw = res['per_writer']
    assert len(pw) == w
    pw_rate = [p['write_ops_per_sec'] for p in pw]
    pw_cnt = [p['completed_in_window'] for p in pw]
    mu = sum(pw_cnt) / w
    cv = (math.sqrt(sum((c - mu) ** 2 for c in pw_cnt) / w) / mu) if w > 1 else 0.0
    cv_s = (st.stdev(pw_cnt) / mu) if w > 1 else 0.0
    conflicts = sum(p.get('conflict_aborts', 0) for p in pw)
    pw_err = sum(p.get('errors', 0) for p in pw)
    lsm = res['lsm_diagnostics']
    recs[tid] = dict(tid=tid, entry=ent, w=w, t=trt, arm=a['arm'], rnd=a['triplet'], R=R, W=W, q=q,
                     q_art=cpl['q'], W_art=cpl['write_ops_per_sec'], k=k, k_art=cpl['k'], h=h, o=o, x=x, m=m,
                     q_hat=qs, q_sm=qsm, boundary=boundary, step_err=qs / q - 1, sm_err=qsm / q - 1,
                     pw_rate=pw_rate, pw_mean=sum(pw_rate) / w, pw_min=min(pw_rate), pw_max=max(pw_rate),
                     sum_pw=sum(p['completed_in_window'] for p in pw), w_cnt=ops['write_ops_completed_in_window'],
                     cv_pop=cv, cv_samp=cv_s, cv_art=cpl.get('writer_share_cv'),
                     wp50=res['latency_write_nanos']['p50'], wp99=res['latency_write_nanos']['p99'],
                     pw_p50=[p['latency_write_nanos']['p50'] for p in pw], pw_p99=[p['latency_write_nanos']['p99'] for p in pw],
                     conflicts=conflicts, pw_errors=pw_err, err_ops=ops['error_ops_count'], val_err=ops['validation_error_count'],
                     flushes=lsm['measured_flushes'], sst=lsm['final_sstables'], compactions=lsm['measured_compactions'],
                     start=ts(fin[tid]['start_utc']), end=ts(fin[tid]['end_utc']))


def tci(v):
    n = len(v); m = sum(v) / n
    if n < 2:
        return m, None, None
    sd = st.stdev(v); half = stats.t.ppf(.975, n - 1) * sd / math.sqrt(n)
    return m, (m - half, m + half), sd


def holm(ps):
    items = sorted(ps.items(), key=lambda kv: kv[1]); m = len(items); out = {}; run = 0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1, (m - i) * p)); out[k] = run
    return out


def hcd1(keep):
    fam = {}
    for w in WS:
        for t in TS:
            v = [recs[tid]['q'] for tid in keep if recs[tid]['w'] == w and recs[tid]['t'] == t and recs[tid]['arm'] == 'A']
            m, ci, sd = tci(v); n = len(v); lo, hi = BANDS[t]; se = sd / math.sqrt(n)
            pl = stats.t.sf((m - lo) / se, n - 1); pu = stats.t.cdf((m - hi) / se, n - 1)
            fam[f'CD_w{w}_{t}'] = dict(n=n, mean=m, ci=ci, p=max(pl, pu), ci_inside=lo <= ci[0] and ci[1] <= hi)
    for k, p in holm({k: v['p'] for k, v in fam.items()}).items():
        fam[k]['holm'] = p
    return fam


def hcd2(keep):
    fam = {}
    for w in WS:
        for t in TS:
            for arm in ARMS:
                rows = [recs[tid] for tid in keep if recs[tid]['w'] == w and recs[tid]['t'] == t and recs[tid]['arm'] == arm]
                sc = [r for r in rows if not r['boundary'] and r['q'] > 0]
                out = dict(n_trials=len(rows), n=len(sc), boundary=[r['tid'] for r in rows if r['boundary']],
                           x_mean=sum(r['x'] for r in rows) / len(rows), m=sorted({r['m'] for r in rows}))
                for p, key in (('step', 'step_err'), ('smooth', 'sm_err')):
                    e = [r[key] for r in sc]
                    m, ci, _ = tci(e) if e else (None, None, None)
                    out[p] = dict(mean=m, ci=ci, passes=None if m is None else abs(m) <= TOL,
                                  **{f'pass@{s:.2f}': None if m is None else abs(m) <= s for s in SENS})
                fam[f'CD_w{w}_{t}_{arm}'] = out
    return fam


allk = sorted(recs)
# D3 overlap units, independently
W1 = (ts('2026-12-13T17:37:39Z'), ts('2026-12-13T18:55:56Z'))
W2 = (ts('2026-12-13T18:59:00Z'), ts('2026-12-13T19:01:00Z'))
ov = lambda r, w: r['start'] < w[1] and r['end'] > w[0]
bad_units = sorted({(r['entry'], r['rnd']) for r in recs.values() if ov(r, W1) or ov(r, W2)})
bad_trials = {r['tid'] for r in recs.values() if ov(r, W1) or ov(r, W2)}
keep_sens = [tid for tid in allk if (recs[tid]['entry'], recs[tid]['rnd']) not in bad_units]
sens_ledger_ids = {json.loads(l)['trial_id'] for l in open(os.path.join(os.path.dirname(root), 'sens_clwriters', 'ledger.jsonl'))}

res = dict(H_CD1=hcd1(allk), H_CD2=hcd2(allk), H_CD1_sens=hcd1(keep_sens), H_CD2_sens=hcd2(keep_sens),
           d3=dict(bad_units=bad_units, n_bad_units=len(bad_units), n_overlap_trials=len(bad_trials),
                   sens_ledger_match=set(keep_sens) == sens_ledger_ids))

# compare with committed
C = json.load(open(committed)); S = json.load(open(sensjson))
diffs = []
for tag, mine, theirs in (('', res['H_CD1'], C['H_CD1']), ('sens', res['H_CD1_sens'], S['H_CD1'])):
    for k, v in mine.items():
        t = theirs['settings'][k]
        for a, b, nm in ((v['mean'], t['mean'], 'mean'), (v['ci'][0], t['t_ci'][0], 'ci0'), (v['p'], t['p_raw'], 'p'), (v['holm'], t['holm_p'], 'holm')):
            if not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-300):
                diffs.append((tag, 'H_CD1', k, nm, a, b))
for tag, mine, theirs in (('', res['H_CD2'], C['H_CD2']), ('sens', res['H_CD2_sens'], S['H_CD2'])):
    for k, v in mine.items():
        t = theirs['settings'][k]
        if v['n'] != t['n']:
            diffs.append((tag, 'H_CD2', k, 'n', v['n'], t['n']))
        for p in ('step', 'smooth'):
            a, b = v[p]['mean'], t['predictors'][p]['mean_error']
            if (a is None) != (b is None) or (a is not None and not math.isclose(a, b, rel_tol=1e-9)):
                diffs.append((tag, 'H_CD2', k, p, a, b))
            if v[p]['passes'] != t['predictors'][p]['passes']:
                diffs.append((tag, 'H_CD2', k, p + '_pass', v[p]['passes'], t['predictors'][p]['passes']))
# per-trial q, x agreement with committed trials
maxdq = max(abs(recs[t]['q'] - C['trials'][t]['q']) / C['trials'][t]['q'] for t in allk)
maxdx = max(abs(recs[t]['x'] - C['trials'][t]['x']) for t in allk)
maxqa = max(abs(recs[t]['q'] - recs[t]['q_art']) / recs[t]['q_art'] for t in allk)
maxka = max(abs(recs[t]['k'] - recs[t]['k_art']) for t in allk)
cvd = max(abs(recs[t]['cv_pop'] - recs[t]['cv_art']) for t in allk if recs[t]['cv_art'] is not None)
cvs = max(abs(recs[t]['cv_samp'] - recs[t]['cv_art']) for t in allk if recs[t]['cv_art'] is not None)
res['checks'] = dict(diffs=diffs, max_rel_dq_vs_committed=maxdq, max_dx_vs_committed=maxdx,
                     max_rel_dq_vs_artifact=maxqa, max_dk_vs_artifact=maxka,
                     cv_pop_vs_artifact=cvd, cv_samp_vs_artifact=cvs,
                     sum_per_writer_eq_total=all(recs[t]['sum_pw'] == recs[t]['w_cnt'] for t in allk),
                     total_conflicts=sum(r['conflicts'] for r in recs.values()),
                     total_pw_errors=sum(r['pw_errors'] for r in recs.values()),
                     total_err_ops=sum(r['err_ops'] for r in recs.values()),
                     total_val_err=sum(r['val_err'] for r in recs.values()),
                     total_compactions=sum(r['compactions'] for r in recs.values()),
                     committed_per_writer_p50_all_none=all(pw['write_p50'] is None for v in C['per_writer'].values() for pw in v),
                     boundary_trials=[t for t in allk if recs[t]['boundary']])

for r in recs.values():
    r['start'] = r['start'].isoformat(); r['end'] = r['end'].isoformat()
    r['overlap'] = r['tid'] in bad_trials
res['trials'] = recs
json.dump(res, open(os.path.join(outdir, 'verify_d.json'), 'w'), indent=1, default=str)
print(json.dumps(res['checks'], indent=1, default=str))
print('d3', res['d3'])
