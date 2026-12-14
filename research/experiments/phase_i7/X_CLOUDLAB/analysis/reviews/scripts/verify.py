"""Independent recomputation of Campaign A (X-clcoupling-v1) from raw trial artifacts."""
import json, math, sys, glob, os
from datetime import datetime, timezone
from scipy import stats
import numpy as np

root, frozen_path, outdir = sys.argv[1], sys.argv[2], sys.argv[3]
F = json.load(open(frozen_path))

def ts(s):
    s = s.rstrip('Z'); main, _, frac = s.partition('.')
    return datetime.fromisoformat(main).replace(tzinfo=timezone.utc).timestamp() + float('0.' + (frac or '0'))

led = [json.loads(l) for l in open(os.path.join(root, 'ledger.jsonl'))]
fin = {r['trial_id']: r for r in led if r['event'] == 'FINISHED'}
assert len(fin) == 320 and all(r['status'] == 'SUCCESS' and r['attempt'] == 1 for r in fin.values())
assert sum(r['event'] == 'STARTED' for r in led) == 320

T = {}
for tid, lr in fin.items():
    a = json.load(open(os.path.join(root, 'trials', f'{tid}_a1.json')))
    res, sp = a['result'], a['spec']
    c, ps, ops = res['coupling'], res['phase_stats'], res['operations']
    win = res['timestamps']['measured_window_ns'] / 1e9
    r = sp['reader_concurrency']
    reads, commits = ops['read_ops_completed_in_window'], ops['write_ops_completed_in_window']
    q = reads / (r * commits)
    assert math.isclose(q, c['q'], rel_tol=1e-12), tid
    R, W = reads / win, commits / win
    k, h, o = c['k'], ps['read_lock_hold']['mean_ns'], ps['reader_outside_lock']['mean_ns']
    C = 1e9 / (k * c['write_ops_per_sec'])
    x = (h + o) / C
    m = max(1, math.ceil(x - 1e-12))
    parts = tid.split('_')
    T[tid] = dict(entry='_'.join(parts[:3]), r=r, d=int(parts[2][1:]), trt=parts[3], rnd=int(parts[4][1:]),
                  arm=parts[5], q=q, R=R, W=W, k=k, h=h, o=o, x=x, m=m,
                  step=k / m, smooth=k / max(1.0, x + .5),
                  boundary=(x >= .9 and abs(x - round(x)) < .1),
                  start=ts(lr['start_utc']), end=ts(lr['end_utc']),
                  flushes=res['lsm_diagnostics']['measured_flushes'],
                  read_lock_wait=ps['read_lock_wait']['mean_ns'],
                  inline_spec=sp.get('inline_flush_check', False), d_spec=sp.get('reader_delay_us'))
    assert T[tid]['inline_spec'] == (parts[3] == 'inline') and T[tid]['d_spec'] == T[tid]['d']

entries = sorted({t['entry'] for t in T.values()})
def get(e, trt, arm, rnd): return T[f'{e}_{trt}_t{rnd:02d}_{arm}']

def tci(v):
    n = len(v); mu = float(np.mean(v)); sd = float(np.std(v, ddof=1)); se = sd / math.sqrt(n)
    h = stats.t.ppf(.975, n - 1) * se
    return n, mu, sd, se, (mu - h, mu + h)

def holm(ps):
    keys = sorted(ps, key=lambda k: ps[k]); m = len(keys); out = {}; run = 0
    for i, k in enumerate(keys):
        run = max(run, min(1, (m - i) * ps[k])); out[k] = run
    return out

rep = {}
# H-CA1
bands = {'second': (1.9, 2.1), 'inline': (.95, 1.05)}
ca1 = {}
for e in entries:
    for trt, (lo, hi) in bands.items():
        v = [get(e, trt, 'A', k)['q'] for k in range(1, 11)]
        n, mu, sd, se, ci = tci(v)
        pl = stats.t.sf((mu - lo) / se, n - 1); pu = stats.t.cdf((mu - hi) / se, n - 1)
        ca1[f'{e}_{trt}'] = dict(mean=mu, sd=sd, ci=ci, p=max(pl, pu), ci_inside=lo <= ci[0] and ci[1] <= hi, min=min(v), max=max(v))
for k, p in holm({k: v['p'] for k, v in ca1.items()}).items():
    ca1[k]['holm'] = p; ca1[k]['supported'] = p < .05
rep['H_CA1'] = ca1
# H-CA2
ca2 = {}
for e in entries:
    if e.endswith('d2000'): continue
    logs = [math.log(get(e, 'inline', 'A', k)['R'] / get(e, 'inline', 'AMIN', k)['R'])
            - math.log(get(e, 'second', 'A', k)['R'] / get(e, 'second', 'AMIN', k)['R']) for k in range(1, 11)]
    n, mu, sd, se, ci = tci(logs)
    ca2[e] = dict(gm=math.exp(mu), ci=(math.exp(ci[0]), math.exp(ci[1])), p=stats.t.cdf(mu / se, n - 1), logs=logs)
for k, p in holm({k: v['p'] for k, v in ca2.items()}).items():
    ca2[k]['holm'] = p; ca2[k]['supported'] = p < .05
rep['H_CA2'] = ca2
# H-CA3
ca3 = {}
for e in entries:
    if not e.endswith(('d0200', 'd2000')): continue
    logs = [math.log(get(e, 'inline', 'A', k)['W'] / get(e, 'second', 'A', k)['W']) for k in range(1, 11)]
    n, mu, sd, se, ci = tci(logs)
    ca3[e] = dict(gm=math.exp(mu), ci=(math.exp(ci[0]), math.exp(ci[1])), p=stats.t.sf(mu / se, n - 1))
for k, p in holm({k: v['p'] for k, v in ca3.items()}).items():
    ca3[k]['holm'] = p; ca3[k]['supported'] = p < .05
rep['H_CA3'] = ca3
# H-CA4
ca4 = {}
for e in entries:
    for trt in ('second', 'inline'):
        for arm in ('A', 'AMIN'):
            rows = [get(e, trt, arm, k) for k in range(1, 11)]
            sc = [t for t in rows if t['q'] > 0 and not t['boundary']]
            es = [t['step'] / t['q'] - 1 for t in sc]; em = [t['smooth'] / t['q'] - 1 for t in sc]
            cell = dict(n=len(sc), boundary=[t['rnd'] for t in rows if t['boundary']],
                        step=float(np.mean(es)), smooth=float(np.mean(em)),
                        x=[t['x'] for t in rows], kmeas=[t['k'] for t in rows])
            cell['step_ci'] = tci(es)[4] if len(es) > 1 else None
            cell['pass'] = abs(cell['step']) <= .15
            ca4[f'{e}_{trt}_{arm}'] = cell
rep['H_CA4'] = ca4

# ---- comparison with frozen output
dis = []
def cmp(label, a, b, tol=1e-9):
    if a is None or b is None or not math.isclose(a, b, rel_tol=tol, abs_tol=1e-12):
        dis.append(f'{label}: mine={a} frozen={b}')
for k, v in ca1.items():
    f = F['H_CA1']['settings'][k]
    cmp(k + ' mean', v['mean'], f['mean']); cmp(k + ' ci0', v['ci'][0], f['t_ci'][0]); cmp(k + ' ci1', v['ci'][1], f['t_ci'][1])
    cmp(k + ' p', v['p'], f['p_raw']); cmp(k + ' holm', v['holm'], f['holm_p'])
    if v['supported'] != f['supported']: dis.append(f'{k} supported mine={v["supported"]} frozen={f["supported"]}')
for fam, d in (('H_CA2', ca2), ('H_CA3', ca3)):
    for k, v in d.items():
        f = F[fam]['settings'][k]
        cmp(f'{fam} {k} gm', v['gm'], f['geometric_mean_ratio']); cmp(f'{fam} {k} p', v['p'], f['p_raw'])
        cmp(f'{fam} {k} holm', v['holm'], f['holm_p']); cmp(f'{fam} {k} ci0', v['ci'][0], f['t_ci'][0])
        if v['supported'] != f['supported']: dis.append(f'{fam} {k} supported mine={v["supported"]} frozen={f["supported"]}')
for k, v in ca4.items():
    f = F['H_CA4']['settings'][k]
    cmp(k + ' step', v['step'], f['predictors']['step']['mean_error']); cmp(k + ' smooth', v['smooth'], f['predictors']['smooth']['mean_error'])
    if v['n'] != f['n']: dis.append(f'{k} n mine={v["n"]} frozen={f["n"]}')
    if v['pass'] != f['supported']: dis.append(f'{k} pass mine={v["pass"]} frozen={f["supported"]}')
# trial-level fields
for tid, t in T.items():
    f = F['trials'][tid]
    for a, b in (('q', 'q'), ('R', 'R'), ('W', 'W'), ('k', 'k'), ('x', 'x'), ('step', 'q_hat'), ('smooth', 'q_hat_smooth')):
        cmp(f'{tid} {a}', t[a], f[b])
    if t['boundary'] != f['boundary']: dis.append(f'{tid} boundary')
verd = {h: F[h]['verdict'] for h in ('H_CA1', 'H_CA2', 'H_CA3', 'H_CA4')}
mine = {'H_CA1': all(v['supported'] for v in ca1.values()), 'H_CA2': all(v['supported'] for v in ca2.values()),
        'H_CA3': all(v['supported'] for v in ca3.values()), 'H_CA4': all(v['pass'] for v in ca4.values())}
json.dump(dict(T=T, rep=rep, disagreements=dis, frozen_verdicts=verd, my_all_pass=mine), open(os.path.join(outdir, 'verify.json'), 'w'), indent=1, default=lambda o: o.item() if hasattr(o, 'item') else list(o))
print('disagreements:', len(dis)); print('\n'.join(dis[:30])); print(verd, mine)
