"""DESCRIPTIVE drill-down: per-window composition by window type for one trial."""
import sys, json, numpy as np, pandas as pd
d, tid = sys.argv[1], sys.argv[2]
art = json.load(open(f'{d}/{tid}_a1.json')); r = art['result']['coupling']['readers']
df = pd.read_csv(f"{d}/{art['result']['phase_trace']['file']}", usecols=['op','worker','lock_enter','lock_acquired','lock_released','flush_acquired','flush_released'])
w = df[df.op=='w']; rd = df[(df.op=='r') & df.lock_acquired.notna()]
c, f = w.lock_acquired.dropna().to_numpy(np.int64), w.flush_acquired.dropna().to_numpy(np.int64)
acq = np.concatenate([c,f]); kind = np.r_[np.zeros(len(c),int), np.ones(len(f),int)]; o=np.argsort(acq); acq,kind=acq[o],kind[o]
ra = rd.lock_acquired.to_numpy(np.int64); m=(ra>acq[0])&(ra<acq[-1])
win = np.searchsorted(acq, ra[m]); wk = rd.worker.to_numpy()[m]
t = pd.DataFrame(dict(win=win, wk=wk, kind=kind[win]))
per = t.groupby(['win','wk']).size()
print(tid, 'windows', len(acq)-1, 'flush acquisitions', len(f), 'commits', len(c))
for kd, name in ((1,'after commit (closed by flush check)'),(0,'after flush check (closed by commit)')):
    wins = np.where(kind[1:]==kd)[0]+1  # windows closed by this kind (index = closing acq)
    sub = t[t.kind==kd]
    distinct = sub.groupby('win').wk.nunique().reindex(wins, fill_value=0)
    reads = sub.groupby('win').size().reindex(wins, fill_value=0)
    pr = sub.groupby(['win','wk']).size()
    print(f'  {name}: n_windows={len(wins)} reads/window mean={reads.mean():.3f} distinct readers/window mean={distinct.mean():.3f} '
          f'(share of windows with 0 readers={np.mean(distinct==0):.3f}, with all {r}={np.mean(distinct==r):.3f}); '
          f'reads per (reader,window) >1 share={np.mean(pr>1):.3f}, max={pr.max()}')
