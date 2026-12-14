"""Independent recomputation of H-CE1..3 from Campaign E per-trial artifacts."""
import json, math, sys, glob, os
from collections import defaultdict
from scipy import stats
import numpy as np

root, committed = sys.argv[1], sys.argv[2]
C = json.load(open(committed))
# ledger: latest successful attempt per trial
att = {}
for line in open(os.path.join(root, 'ledger.jsonl')):
    e = json.loads(line)
    if e['event'] == 'FINISHED':
        att[e['trial_id']] = (e['attempt'], e['status'])
assert len(att) == 80 and all(s == 'SUCCESS' for _, s in att.values()), att
T = {}
for tid, (a, _) in att.items():
    t = json.load(open(os.path.join(root, 'trials', f'{tid}_a{a}.json')))
    res = t['result']; cfg = res['config']
    r = cfg['reader_concurrency']
    assert cfg['read_path'] == 'direct' and cfg.get('reader_delay_us') in (None, 0) and cfg['phase_stats']
    assert cfg.get('inline_flush_check', False) == (t['cell'].endswith('inline'))
    assert r == int(t['cell'].split('_')[1][1:])
    win = res['timestamps']['measured_window_ns'] / 1e9
    R = res['operations']['read_ops_completed_in_window'] / win
    W = res['operations']['write_ops_completed_in_window'] / win
    ps = res['phase_stats']
    k = ps['acquisitions_per_commit']
    h = ps['read_lock_hold']['mean_ns']; o = ps['reader_outside_lock']['mean_ns']
    q = R / (r * W)
    Cns = 1e9 / (k * W); x = (h + o) / Cns
    m = max(1, math.ceil(x - 1e-12)); step = k / m; smooth = k / max(1.0, x + .5)
    boundary = x >= .9 and abs(x - round(x)) < .1
    lat = res['latency_read_nanos']
    T[tid] = dict(cell=t['cell'], entry='_'.join(t['cell'].split('_')[:2]), trt=t['cell'].split('_')[2],
                  arm=t['arm'], round=t['triplet'], r=r, R=R, W=W, q=q, q_art=res['coupling']['q'], k=k,
                  k_art=res['coupling']['k'], h=h, o=o, io=ps.get('read_io', {}).get('mean_ns'),
                  io_n=ps.get('read_io', {}).get('count'), x=x, m=m, step=step, smooth=smooth, boundary=boundary,
                  p50=lat['p50'], p99=lat['p99'], mean_lat=lat['mean'], wait=ps['read_lock_wait']['mean_ns'],
                  chold=ps['commit_lock_hold']['mean_ns'], wlat50=res['latency_write_nanos']['p50'],
                  flushes=res['lsm_diagnostics']['measured_flushes'], sst=res['lsm_diagnostics']['final_sstables'],
                  hits=res['operations']['actual_hit_count'], miss=res['operations']['actual_miss_count'],
                  Rthr=res['throughput']['read_ops_per_sec'], Wthr=res['throughput']['write_ops_per_sec'])

def holm(ps):
    keys = sorted(ps, key=lambda k: ps[k]); m = len(keys); out = {}; run = 0
    for i, k in enumerate(keys):
        run = max(run, min(1, (m - i) * ps[k])); out[k] = run
    return out

dis = []
def chk(name, mine, theirs, tol=1e-9):
    if theirs is None or mine is None:
        if mine != theirs: dis.append((name, mine, theirs))
        return
    if abs(mine - theirs) > tol * max(1, abs(theirs)): dis.append((name, mine, theirs))

# per-trial checks vs committed
for tid, v in T.items():
    c = C['trials'][tid]
    for a, b in (('q', 'q'), ('k', 'k'), ('h', 'h_ns'), ('o', 'o_ns'), ('x', 'x'), ('step', 'q_hat'), ('smooth', 'q_hat_smooth'), ('R', 'R'), ('W', 'W')):
        chk(f'{tid}.{a}', v[a], c.get(b), 1e-6)
    if bool(c['boundary']) != v['boundary']: dis.append((tid + '.boundary', v['boundary'], c['boundary']))
    chk(f'{tid}.q_vs_artifact', v['q'], v['q_art'], 1e-6)

idx = defaultdict(dict)
for tid, v in T.items(): idx[(v['entry'], v['round'])][(v['trt'], v['arm'])] = tid
entries = ['CE_r04', 'CE_r16']
out = {}
# H-CE1
bands = {'second': (1.90, 2.10), 'inline': (.95, 1.05)}
p1 = {}; ce1 = {}
for e in entries:
    for t, (lo, hi) in bands.items():
        q = np.array([T[idx[(e, k)][(t, 'A')]]['q'] for k in range(1, 11)])
        n = len(q); mu = q.mean(); sd = q.std(ddof=1); se = sd / math.sqrt(n)
        pl = stats.t.sf((mu - lo) / se, n - 1); pu = stats.t.cdf((mu - hi) / se, n - 1)
        half = stats.t.ppf(.975, n - 1) * se
        p1[f'{e}_{t}'] = max(pl, pu)
        ce1[f'{e}_{t}'] = dict(n=n, mean=mu, sd=sd, ci=[mu - half, mu + half], p=max(pl, pu))
for k, hp in holm(p1).items():
    ce1[k]['holm'] = hp; ce1[k]['supported'] = hp < .05
    half4 = stats.t.ppf(1 - .05 / 8, 9) * ce1[k]['sd'] / math.sqrt(10)
    ce1[k]['bonf_ci'] = [ce1[k]['mean'] - half4, ce1[k]['mean'] + half4]
    cs = C['H_CE1']['settings'][k] if 'settings' in C['H_CE1'] else C['H_CE1']['results'][k]
    chk(f'CE1.{k}.mean', ce1[k]['mean'], cs['mean']); chk(f'CE1.{k}.holm', hp, cs['holm_p'], 1e-6)
    if cs['supported'] != ce1[k]['supported']: dis.append((f'CE1.{k}.verdict', ce1[k]['supported'], cs['supported']))
out['H_CE1'] = ce1
# H-CE2
p2 = {}; ce2 = {}
for e in entries:
    d = []
    for k in range(1, 11):
        g = idx[(e, k)]
        li = math.log(T[g['inline', 'A']]['R']) - math.log(T[g['inline', 'AMIN']]['R'])
        ls = math.log(T[g['second', 'A']]['R']) - math.log(T[g['second', 'AMIN']]['R'])
        d.append(li - ls)
    d = np.array(d); n = len(d); mu = d.mean(); se = d.std(ddof=1) / math.sqrt(n)
    p = stats.t.cdf(mu / se, n - 1); half = stats.t.ppf(.975, n - 1) * se
    p2[e] = p
    ce2[e] = dict(n=n, ratio=math.exp(mu), ci=[math.exp(mu - half), math.exp(mu + half)], p=p, sd_log=d.std(ddof=1),
                  RA_over_RAMIN_inline=float(np.exp(np.mean([math.log(T[idx[(e,k)]['inline','A']]['R']/T[idx[(e,k)]['inline','AMIN']]['R']) for k in range(1,11)]))),
                  RA_over_RAMIN_second=float(np.exp(np.mean([math.log(T[idx[(e,k)]['second','A']]['R']/T[idx[(e,k)]['second','AMIN']]['R']) for k in range(1,11)]))))
for k, hp in holm(p2).items():
    ce2[k]['holm'] = hp; ce2[k]['supported'] = hp < .05
    hb = stats.t.ppf(1 - .05 / 4, 9) * ce2[k]['sd_log'] / math.sqrt(10)
    ce2[k]['bonf_ci'] = [ce2[k]['ratio'] * math.exp(-hb), ce2[k]['ratio'] * math.exp(hb)]
    cs = C['H_CE2'].get('settings', C['H_CE2'].get('results'))[k]
    chk(f'CE2.{k}.holm', hp, cs['holm_p'], 1e-6); chk(f'CE2.{k}.ratio', ce2[k]['ratio'], math.exp(cs['mean_log']), 1e-9)
    if cs['supported'] != ce2[k]['supported']: dis.append((f'CE2.{k}.verdict', ce2[k]['supported'], cs['supported']))
out['H_CE2'] = ce2
# H-CE3
ce3 = {}
for e in entries:
    for t in ('second', 'inline'):
        for arm in ('A', 'AMIN'):
            rows = [T[idx[(e, k)][(t, arm)]] for k in range(1, 11)]
            sc = [r for r in rows if r['q'] > 0 and not r['boundary']]
            es = np.array([r['step'] / r['q'] - 1 for r in sc]); em = np.array([r['smooth'] / r['q'] - 1 for r in sc])
            n = len(sc); half = stats.t.ppf(.975, n - 1) * es.std(ddof=1) / math.sqrt(n) if n > 1 else None
            key = f'{e}_{t}_{arm}'
            ce3[key] = dict(n_scored=n, n_boundary=sum(r['boundary'] for r in rows), step_err=es.mean() if n else None,
                            smooth_err=em.mean() if n else None, ci=[es.mean() - half, es.mean() + half] if half else None,
                            passes=abs(es.mean()) <= .15 if n else None,
                            smooth_passes=abs(em.mean()) <= .15 if n else None,
                            q=np.mean([r['q'] for r in rows]), q_sd=np.std([r['q'] for r in rows], ddof=1),
                            step=np.mean([r['step'] for r in rows]), smooth=np.mean([r['smooth'] for r in rows]),
                            k=np.mean([r['k'] for r in rows]), W=np.mean([r['W'] for r in rows]),
                            h_us=np.mean([r['h'] for r in rows]) / 1e3, o_us=np.mean([r['o'] for r in rows]) / 1e3,
                            io_us=np.mean([r['io'] for r in rows]) / 1e3, io_frac=np.mean([r['io_n'] / (r['R'] * 10) for r in rows]),
                            x=[r['x'] for r in rows], m=[r['m'] for r in rows],
                            x_mean=np.mean([r['x'] for r in rows]),
                            p50_us=np.mean([r['p50'] for r in rows]) / 1e3, p99_us=np.mean([r['p99'] for r in rows]) / 1e3,
                            p50_range=[min(r['p50'] for r in rows) / 1e3, max(r['p50'] for r in rows) / 1e3],
                            p99_range=[min(r['p99'] for r in rows) / 1e3, max(r['p99'] for r in rows) / 1e3],
                            wait_us=np.mean([r['wait'] for r in rows]) / 1e3, chold_us=np.mean([r['chold'] for r in rows]) / 1e3,
                            R=np.mean([r['R'] for r in rows]), flushes=[r['flushes'] for r in rows],
                            sst=sorted(set(r['sst'] for r in rows)),
                            miss_frac=np.mean([r['miss'] / (r['hits'] + r['miss']) for r in rows]))
            cc = C['H_CE3'].get('settings', C['H_CE3'].get('results'))[key]
            chk(f'CE3.{key}.step', ce3[key]['step_err'], cc['mean_error'], 1e-9)
            chk(f'CE3.{key}.smooth', ce3[key]['smooth_err'], cc['predictors']['smooth']['mean_error'], 1e-9)
            if cc['supported'] != ce3[key]['passes']: dis.append((f'CE3.{key}.verdict', ce3[key]['passes'], cc['supported']))
            if cc['n'] != n: dis.append((f'CE3.{key}.n', n, cc['n']))
            ce3[key]['ci_class_committed'] = cc['predictors']['step']['ci_class']
out['H_CE3'] = ce3
out['disagreements'] = dis
out['per_trial'] = T
json.dump(out, open(sys.argv[3], 'w'), indent=1, default=float)
print('disagreements:', len(dis)); [print(d) for d in dis[:30]]
