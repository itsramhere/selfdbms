#!/usr/bin/env python3
"""Descriptive tables for Campaign D from verify_d.json (raw-derived) plus raw per-writer latency."""
import json, os, sys, statistics as st, csv, math
from scipy import stats

root, outdir = sys.argv[1:3]
V = json.load(open(os.path.join(outdir, 'verify_d.json')))
T = V['trials']
WS, TS, ARMS = (1, 2, 4, 8), ('second', 'inline'), ('A', 'AMIN')
mean = st.mean
sd = lambda v: st.stdev(v) if len(v) > 1 else 0.0
out = []
P = out.append

# per-trial CSV
cols = ['tid', 'entry', 't', 'arm', 'rnd', 'start', 'overlap', 'W', 'R', 'q', 'k', 'h', 'o', 'x', 'm', 'boundary', 'q_hat', 'q_sm',
        'step_err', 'sm_err', 'pw_mean', 'pw_min', 'pw_max', 'cv_samp', 'wp50', 'wp99', 'conflicts', 'flushes', 'sst']
with open(os.path.join(outdir, 'per_trial.csv'), 'w', newline='') as f:
    wr = csv.writer(f); wr.writerow(cols + ['pw_p50_max', 'pw_p99_max'])
    for tid in sorted(T, key=lambda t: T[t]['start']):
        r = T[tid]
        wr.writerow([r[c] for c in cols] + [max(r['pw_p50']), max(r['pw_p99'])])

P('## Table D-desc: descriptive outcomes per entry x treatment x arm (10 trials each, means unless noted)\n')
P('W = aggregate in-window commits/s; per-writer = W/w with min..max over all writers of all 10 trials; '
  'write p50/p99 = mean over trials of the trial-level write latency percentiles (us); pw p99 max = largest per-writer p99 (us); '
  'CV = writers\' share CV (sample SD / mean of per-writer completed commits, the artifact\'s writer_share_cv; 0 at w=1); '
  'conflicts = sum of per-writer conflict_aborts; flushes and final SSTables as min..max over trials.\n')
P('| Entry | Treat | Arm | W (sd) | per-writer mean [min..max] | R | q | write p50 | write p99 | pw p99 max | CV mean [max] | conflicts | flushes | final SST |')
P('|---|---|---|---|---|---|---|---|---|---|---|---|---|---|')
for w in WS:
    for t in TS:
        for a in ARMS:
            rs = [r for r in T.values() if r['w'] == w and r['t'] == t and r['arm'] == a]
            allpw = [x for r in rs for x in r['pw_rate']]
            P(f"| CD_w{w} | {t} | {a} | {mean(r['W'] for r in rs):.0f} ({sd([r['W'] for r in rs]):.0f}) | "
              f"{mean(r['pw_mean'] for r in rs):.0f} [{min(allpw):.0f}..{max(allpw):.0f}] | {mean(r['R'] for r in rs):.0f} | "
              f"{mean(r['q'] for r in rs):.4f} | {mean(r['wp50'] for r in rs)/1e3:.0f} | {mean(r['wp99'] for r in rs)/1e3:.0f} | "
              f"{max(max(r['pw_p99']) for r in rs)/1e3:.0f} | {mean(r['cv_samp'] for r in rs):.4f} [{max(r['cv_samp'] for r in rs):.4f}] | "
              f"{sum(r['conflicts'] for r in rs)} | {min(r['flushes'] for r in rs)}..{max(r['flushes'] for r in rs)} | "
              f"{min(r['sst'] for r in rs)}..{max(r['sst'] for r in rs)} |")
P('')
sst_ok = all(r['sst'] == 4 + r['flushes'] for r in T.values())
P(f'final_sstables == 4 + measured_flushes in every trial: {sst_ok}. Compactions: {V["checks"]["total_compactions"]}. '
  f'Conflicts: {V["checks"]["total_conflicts"]}; per-writer errors {V["checks"]["total_pw_errors"]}; engine error ops {V["checks"]["total_err_ops"]}; validation errors {V["checks"]["total_val_err"]}.\n')

# Per-trial flushes/SSTables compact listing
P('## Table D-flush: measured_flushes / final_sstables per trial, by round\n')
P('| Cell | Arm | ' + ' | '.join(f't{i:02d}' for i in range(1, 11)) + ' |')
P('|---|---|' + '---|' * 10)
for w in WS:
    for t in TS:
        for a in ARMS:
            rs = {r['rnd']: r for r in T.values() if r['w'] == w and r['t'] == t and r['arm'] == a}
            P(f'| CD_w{w}_{t} | {a} | ' + ' | '.join(f"{rs[i]['flushes']}/{rs[i]['sst']}" for i in range(1, 11)) + ' |')
P('')

# Failures: residuals vs x
P('## Table D-res: H-CD2 Lease inline trials (and CD_w1_second AMIN), residuals vs x\n')
P('| Trial | round | overlap | x | dist to int | boundary | q | step q-hat | step err | smooth q-hat | smooth err |')
P('|---|---|---|---|---|---|---|---|---|---|---|')
for w in WS:
    rs = sorted([r for r in T.values() if r['w'] == w and r['t'] == 'inline' and r['arm'] == 'AMIN'], key=lambda r: r['rnd'])
    for r in rs:
        P(f"| {r['tid']} | {r['rnd']} | {'Y' if r['overlap'] else ''} | {r['x']:.3f} | {abs(r['x']-round(r['x'])):.3f} | {'Y' if r['boundary'] else ''} | {r['q']:.4f} | {r['q_hat']:.4f} | {r['step_err']:+.4f} | {r['q_sm']:.4f} | {r['sm_err']:+.4f} |")
rs = sorted([r for r in T.values() if r['w'] == 1 and r['t'] == 'second' and r['arm'] == 'AMIN'], key=lambda r: r['rnd'])
for r in rs:
    P(f"| {r['tid']} | {r['rnd']} | {'Y' if r['overlap'] else ''} | {r['x']:.3f} | {abs(r['x']-round(r['x'])):.3f} | {'Y' if r['boundary'] else ''} | {r['q']:.4f} | {r['q_hat']:.4f} | {r['step_err']:+.4f} | {r['q_sm']:.4f} | {r['sm_err']:+.4f} |")
P('')

# implied windows per read measured: k/q vs x
P('## Table D-m: measured windows per read (k/q) vs x, Lease cells\n')
P('| Cell | x mean | x+1/2 | measured k/q mean | m (step) | k/q - x |')
P('|---|---|---|---|---|---|')
for w in WS:
    for t in TS:
        rs = [r for r in T.values() if r['w'] == w and r['t'] == t and r['arm'] == 'AMIN']
        P(f"| CD_w{w}_{t} | {mean(r['x'] for r in rs):.3f} | {mean(r['x'] for r in rs)+.5:.3f} | {mean(r['k']/r['q'] for r in rs):.3f} | {sorted({r['m'] for r in rs})} | {mean(r['k']/r['q']-r['x'] for r in rs):+.3f} |")
P('')

# overlap vs later
P('## Table D-ov: trials overlapping the D3 window vs the other trials of the same cell (descriptive)\n')
P('Difference = mean(overlap) / mean(non-overlap) - 1. Welch p is descriptive only (unplanned, unadjusted, confounded with round order).\n')
P('| Cell | Arm | n ov/non | W diff | R diff | q diff | o diff | x diff | step err ov / non | write p99 diff | Welch p (q) |')
P('|---|---|---|---|---|---|---|---|---|---|---|')
for w in WS:
    for t in TS:
        for a in ARMS:
            rs = [r for r in T.values() if r['w'] == w and r['t'] == t and r['arm'] == a]
            ov = [r for r in rs if r['overlap']]; no = [r for r in rs if not r['overlap']]
            if not ov or not no:
                continue
            d = lambda key: mean(r[key] for r in ov) / mean(r[key] for r in no) - 1
            p = stats.ttest_ind([r['q'] for r in ov], [r['q'] for r in no], equal_var=False).pvalue if len(ov) > 1 and len(no) > 1 else float('nan')
            P(f"| CD_w{w}_{t} | {a} | {len(ov)}/{len(no)} | {d('W'):+.2%} | {d('R'):+.2%} | {d('q'):+.3%} | {d('o'):+.2%} | {d('x'):+.2%} | "
              f"{mean(r['step_err'] for r in ov):+.3f} / {mean(r['step_err'] for r in no):+.3f} | {d('wp99'):+.2%} | {p:.2g} |")
P('')

# round trend: Spearman of W and q with start time, per cell
P('## Table D-trend: Spearman rank correlation with round (all 10 trials), selected measures\n')
P('| Cell | Arm | rho(W, round) | rho(q, round) | rho(x, round) |')
P('|---|---|---|---|---|')
for w in WS:
    for t in TS:
        for a in ARMS:
            rs = sorted([r for r in T.values() if r['w'] == w and r['t'] == t and r['arm'] == a], key=lambda r: r['rnd'])
            rd = [r['rnd'] for r in rs]
            P(f"| CD_w{w}_{t} | {a} | {stats.spearmanr(rd, [r['W'] for r in rs])[0]:+.2f} | {stats.spearmanr(rd, [r['q'] for r in rs])[0]:+.2f} | {stats.spearmanr(rd, [r['x'] for r in rs])[0]:+.2f} |")
open(os.path.join(outdir, 'descriptive.md'), 'w').write('\n'.join(out) + '\n')
print('\n'.join(out))
