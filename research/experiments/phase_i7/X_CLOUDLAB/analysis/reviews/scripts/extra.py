import json, math, sys
from pathlib import Path
import numpy as np
from scipy import stats
root = Path(sys.argv[1]); M = math.log(1/.9)
rec = {}
for p in (root/'trials').glob('*.json'):
    t = json.loads(p.read_text()); r = t['result']; s = t['spec']
    ph = r['stall_diagnostics']['phase_histograms']; n = r['stall_diagnostics']['commit_count']
    hold = sum(ph[q]['stats']['mean'] for q in ('validate','wal_write','wal_sync','apply'))*n/r['timestamps']['measured_window_ns']
    _, w, d, sy = t['cell'].split('_')
    rec[(int(w[1:]), d, sy, t['triplet'])] = dict(R=r['throughput']['read_ops_per_sec'], free=1-hold, pos=s['runlist_position'],
        start=r['timestamps']['start_iso'])
def tost(x):
    x=np.asarray(x); n=len(x); m=x.mean(); se=x.std(ddof=1)/math.sqrt(n)
    h=stats.t.ppf(.95,n-1)*se
    return math.exp(m), [math.exp(m-h), math.exp(m+h)], max(stats.t.sf((m+M)/se,n-1), stats.t.cdf((m-M)/se,n-1))
print('Null model R_on = R_off (no hold effect): ratio R_on/R_off, 90% CI, TOST p; and free_on/free_off')
for w in (183,366,549,732):
    for d in ('same','shadow'):
        l=[math.log(rec[(w,d,'on',k)]['R']/rec[(w,d,'off',k)]['R']) for k in range(1,11)]
        f=np.mean([rec[(w,d,'on',k)]['free']/rec[(w,d,'off',k)]['free'] for k in range(1,11)])
        g,ci,p=tost(l); print(w,d,f'{g:.3f}',[round(c,3) for c in ci],f'{p:.2e}',f'free ratio {f:.4f}')
print('shadow-on slope from cell means:')
for d in ('same','shadow'):
    x=np.log([np.mean([rec[(w,d,'on',k)]['free'] for k in range(1,11)]) for w in (183,366,549,732)])
    y=np.log([np.mean([rec[(w,d,'on',k)]['R'] for k in range(1,11)]) for w in (183,366,549,732)])
    print(d, np.polyfit(x,y,1)[0], 'x range', x.max()-x.min())
# drift by round: mean log R per round relative to cell mean
print('round effect (mean over 16 cells of log R minus cell mean):')
cells=sorted({k[:3] for k in rec})
for k in range(1,11):
    v=[math.log(rec[c+(k,)]['R'])-np.mean([math.log(rec[c+(j,)]['R']) for j in range(1,11)]) for c in cells]
    print(k, f'{np.mean(v):+.4f}', min(rec[c+(k,)]['start'] for c in cells))
# Shadow sync-off trend in R with rate per round (Page-like ranks)
data=np.array([[rec[(w,'shadow','off',k)]['R'] for w in (183,366,549,732)] for k in range(1,11)])
print('shadow off Page (decreasing ranks 4..1):', stats.page_trend_test(data, predicted_ranks=[4,3,2,1]).pvalue, stats.rankdata(data,axis=1).mean(0))
# within-rate: correlation of log free and log R within sync-on cells
for d in ('same','shadow'):
    for w in (183,366,549,732):
        x=np.log([rec[(w,d,'on',k)]['free'] for k in range(1,11)]); y=np.log([rec[(w,d,'on',k)]['R'] for k in range(1,11)])
        print(d,w,'within r=%.2f'%np.corrcoef(x,y)[0,1],'sd logfree=%.4f'%x.std(ddof=1),'sd logR=%.4f'%y.std(ddof=1))
