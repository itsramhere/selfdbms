import json, statistics as st, sys
V = json.load(open(sys.argv[1])); T = V['T']
units = {(u['entry'], u['round']) for u in json.load(open(sys.argv[2]))['missing_units']}
rows = []
cells = sorted({(t['entry'], t['trt'], t['arm']) for t in T.values()})
for e, trt, arm in cells:
    tr = [T[f'{e}_{trt}_t{k:02d}_{arm}'] for k in range(1, 11)]
    early = [t for t in tr if (e, t['rnd']) not in units]; late = [t for t in tr if (e, t['rnd']) in units]
    if not late: continue
    out = dict(cell=f'{e}_{trt}_{arm}', n_early=len(early), n_late=len(late))
    for f in ('q', 'R', 'W'):
        ev = [t[f] for t in early]; lv = [t[f] for t in late]
        mu, sd = st.mean(ev), st.stdev(ev)
        out[f + '_pct'] = 100 * (st.mean(lv) / mu - 1)
        out[f + '_z'] = (st.mean(lv) - mu) / sd if sd else float('nan')
        out[f + '_outside_range'] = sum(v < min(ev) or v > max(ev) for v in lv)
    rows.append(out)
for r in rows:
    print(f"{r['cell']:28s} late {r['n_late']} | q {r['q_pct']:+6.2f}% z {r['q_z']:+5.2f} out {r['q_outside_range']} | R {r['R_pct']:+6.2f}% z {r['R_z']:+5.2f} out {r['R_outside_range']} | W {r['W_pct']:+6.2f}% z {r['W_z']:+5.2f} out {r['W_outside_range']}")
for f in 'qRW':
    p = [r[f + '_pct'] for r in rows]; z = [r[f + '_z'] for r in rows]
    print(f, 'pct mean', round(st.mean(p), 3), 'min', round(min(p), 2), 'max', round(max(p), 2), '| z mean', round(st.mean(z), 2), 'n z>0', sum(v > 0 for v in z), 'of', len(z), '| |z|>2:', sum(abs(v) > 2 for v in z), '| late trials outside early range:', sum(r[f + '_outside_range'] for r in rows), 'of', sum(r['n_late'] for r in rows))
