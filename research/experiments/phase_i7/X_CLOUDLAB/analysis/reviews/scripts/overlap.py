"""DESCRIPTIVE consistency check: do read-lock holds overlap exclusive holds in the trace?"""
import sys, json, numpy as np, pandas as pd
d, tid = sys.argv[1], sys.argv[2]
art = json.load(open(f'{d}/{tid}_a1.json')); r = art['result']['coupling']['readers']
df = pd.read_csv(f"{d}/{art['result']['phase_trace']['file']}")
w = df[df.op=='w']; rd = df[(df.op=='r') & df.lock_acquired.notna()].copy()
ex = np.concatenate([w[['lock_acquired','lock_released']].dropna().to_numpy(np.int64), w[['flush_acquired','flush_released']].dropna().to_numpy(np.int64)])
ex = ex[np.argsort(ex[:,0])]
ra, rr = rd.lock_acquired.to_numpy(np.int64), rd.lock_released.to_numpy(np.int64)
i = np.searchsorted(ex[:,0], ra, side='right') - 1  # last exclusive acquisition at or before read acquisition
ok = i >= 0
inside_excl = ok & (ra < ex[np.clip(i,0,None),1])
j = np.searchsorted(ex[:,0], ra, side='left')
valid = j < len(ex)
release_after_next = valid & (rr > ex[np.clip(j,0,len(ex)-1),0])
print(tid, 'reads', len(ra), 'read acquired while an exclusive hold is open:', int(inside_excl.sum()),
      'read released after the next exclusive acquisition:', int(release_after_next.sum()))
# where do the repeats sit? gap between a reader's consecutive reads in the same window
rd['win'] = j
rd = rd[(ra > ex[0,0]) & (ra < ex[-1,0])]
rd = rd.sort_values(['worker','lock_acquired'])
rd['prev_win'] = rd.groupby('worker').win.shift()
rd['prev_rel'] = rd.groupby('worker').lock_released.shift()
rep = rd[rd.win == rd.prev_win]
gap = (rep.lock_acquired - rep.prev_rel)/1e3
print('  repeats', len(rep), 'share', round(len(rep)/len(rd),4), 'gap from own release to re-acquire (us) quantiles',
      np.round(np.quantile(gap,[.1,.5,.9]),2).tolist())
nrep = rd[rd.win != rd.prev_win]
print('  non-repeat gap quantiles (us)', np.round(np.quantile(((nrep.lock_acquired-nrep.prev_rel)/1e3).dropna(),[.1,.5,.9]),2).tolist())
