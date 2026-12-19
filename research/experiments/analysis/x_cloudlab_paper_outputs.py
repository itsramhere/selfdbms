#!/usr/bin/env python3
"""Deterministic paper outputs for the CloudLab campaigns; never launches trials.

Reads only committed analysis outputs of CloudLab session 1 (A to E,
X_CLOUDLAB/analysis) and session 2 (H and F, X_CLOUDLAB2/analysis), plus a
committed excerpt of two campaign-H phase traces, and writes
paper/generated/cloudlab.tex and three figures. Every value is copied from a
frozen analysis output or computed from its stored per-trial values (each
computation is documented where it happens). Prose claims the manuscript makes
are asserted, so a change in the inputs stops the generator instead of leaving
stale text.

  x_cloudlab_paper_outputs.py                      # macros and figures
  x_cloudlab_paper_outputs.py --extract-timeline DIR   # (re)build the trace excerpt
      DIR is the unpacked full clident campaign (release x-cloudlab2-data).
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
S1 = ROOT / 'research/experiments/phase_i7/X_CLOUDLAB'
S2 = ROOT / 'research/experiments/phase_i7/X_CLOUDLAB2'
TIMELINE = S2 / 'analysis/timeline'
TIMELINE_TRIALS = {'go': 'CI_r04_d0020_go_t01_A_a1', 'phasefair': 'CI_r04_d0020_phasefair_t01_A_a1'}
CONFIRMATORY = ('CI_r04_d0020', 'CI_r04_d0200', 'CI_r16_d0020', 'CI_r16_d0200')
EXPLORATORY = ('CI_r04_d0000', 'CI_r16_d0000')
COLORS = {'go': '#2a78d6', 'phasefair': '#eb6834', 'same': '#2a78d6', 'shadow': '#eb6834'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    path = Path(path)
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt', encoding='utf-8') as f:
        return json.load(f)


def n3(x):
    return f'{x:.3f}'


def n2(x):
    return f'{x:.2f}'


def span(values, fmt=n3):
    lo, hi = min(values), max(values)
    return fmt(lo) if fmt(lo) == fmt(hi) else f'{fmt(lo)}--{fmt(hi)}'


def ci(pair, fmt=n3):
    return f'[{fmt(pair[0])}, {fmt(pair[1])}]'


# ---------------------------------------------------------------------------
# Session 1: A (clcoupling), B (cltrace), D (clwriters), E (clnvme), C (memtable)
# ---------------------------------------------------------------------------

def session1(d):
    a, b, dd, e = (load(d / f'{n}.json') for n in ('clcoupling', 'cltrace', 'clwriters', 'clnvme'))
    c = load(d / 'memtable/x_memtable_results.json.gz')
    out = {}
    # CoarseLock q bands (H-CA1, H-CD1, H-CE1): one band test per setting.
    bands = {**a['H_CA1']['settings'], **dd['H_CD1']['settings'], **e['H_CE1']['settings']}
    passed = [k for k, v in bands.items() if v['supported']]
    failed = [k for k, v in bands.items() if not v['supported']]
    require(len(bands) == 28 and failed == ['CA_r16_d0000_second'], f'band failures changed: {failed}')
    fail = bands['CA_r16_d0000_second']
    k2 = [v['mean'] for k, v in bands.items() if k in passed and (k.endswith('second') or '_second' in k)]
    k1 = [v['mean'] for k, v in bands.items() if k in passed and k.endswith('inline')]
    require(len(k2) + len(k1) == 27, 'band split')
    bounds = {tuple(v['bounds']) for v in bands.values()}
    require(bounds == {(1.9, 2.1), (.95, 1.05)}, f'band bounds changed: {bounds}')
    out['ClBandTwo'], out['ClBandOne'] = '[1.90, 2.10]', '[0.95, 1.05]'
    out['ClQFailPct'] = f'{100 * (fail["mean"] / 2 - 1):.1f}'
    out['ClQInlineAtFail'] = n3(bands['CA_r16_d0000_inline']['mean'])
    require(bands['CA_r16_d0000_inline']['supported'], 'k=1 at r16 d0 no longer in band')
    step_fail_cell = a['H_CA4']['settings']['CA_r16_d0000_second_A']
    require(step_fail_cell['supported'], 'r16 d0 CoarseLock model cell no longer passes')
    step_err = 100 * step_fail_cell['predictors']['step']['mean_error']
    require(step_err < 0, 'failing band setting: step error no longer negative')
    out['ClModelStepErrAtFail'] = f"$-${abs(step_err):.1f}"  # typeset minus, not a hyphen
    out.update(ClBandPassed=str(len(passed)), ClBandPlanned=str(len(bands)),
               ClQSecondRange=span(k2), ClQInlineRange=span(k1),
               ClQFail=n3(fail['mean']), ClQFailCI=ci(fail['t_ci']))
    # Largest relative distance of a passing CoarseLock band mean from k.
    dev = max(abs(v['mean'] / (1 if k.endswith('inline') else 2) - 1) for k, v in bands.items() if k in passed)
    out['ClQMaxDevPct'] = f'{100 * dev:.1f}'
    require(dev < .025, 'passing bands within 2.5% of k')
    # Inline over second read ratio of CoarseLock over Lease (H-CA2, H-CE2).
    ca2 = a['H_CA2']['settings']
    require(a['H_CA2']['supported_settings'] == 4 and a['H_CA2']['planned'] == 6, 'H-CA2 counts')
    for r in (4, 16):
        for dose, name in ((0, 'Zero'), (20, 'Twenty'), (200, 'TwoHundred')):
            v = ca2[f'CA_r{r:02d}_d{dose:04d}']
            out[f'ClGain{"Four" if r == 4 else "Sixteen"}{name}'] = n2(v['geometric_mean_ratio'])
            require(v['level'] == .95 and v['numerator'] == 'inline' and v['denominator'] == 'second', 'H-CA2 form')
            out[f'ClGain{"Four" if r == 4 else "Sixteen"}{name}CI'] = f"{n3(v['geometric_mean_ratio'])} {ci(v['t_ci'])}"
    for r, name in ((4, 'Four'), (16, 'Sixteen')):
        v = e['H_CE2']['settings'][f'CE_r{r:02d}']
        out[f'ClNvmeGain{name}'] = n3(v['geometric_mean_ratio'])
        out[f'ClNvmeGain{name}CI'] = ci(v['t_ci'])
    w = [v['geometric_mean_ratio'] for v in a['H_CA3']['settings'].values()]
    require(a['H_CA3']['verdict'] == 'supported' and len(w) == 4, 'H-CA3')
    out['ClWriteGainRange'] = span(w, n2)
    # D: writer counts.
    require(dd['H_CD1']['verdict'] == 'supported', 'H-CD1')
    dq = {k: v['mean'] for k, v in dd['H_CD1']['settings'].items()}
    out['ClWritersSecond'] = span([v for k, v in dq.items() if k.endswith('second')], lambda x: f'{x:.4f}')
    out['ClWritersInline'] = span([v for k, v in dq.items() if k.endswith('inline')], lambda x: f'{x:.4f}')
    # q model (H-CA4, H-CD2, H-CE3): failures by arm.
    model = {}
    for name, h in (('A', a['H_CA4']), ('D', dd['H_CD2']), ('E', e['H_CE3'])):
        cells = h['settings']
        cl = [k for k in cells if k.endswith('_A')]
        lease = [k for k in cells if k.endswith('_AMIN')]
        require(all(cells[k]['supported'] for k in cl), f'{name}: a CoarseLock model cell failed')
        model[name] = (sum(not cells[k]['supported'] for k in lease), len(lease), len(cl))
    out.update(ClModelLeaseFailA=str(model['A'][0]), ClModelLeaseCellsA=str(model['A'][1]),
               ClModelLeaseFailD=str(model['D'][0]), ClModelLeaseCellsD=str(model['D'][1]),
               ClModelLeaseFailE=str(model['E'][0]), ClModelLeaseCellsE=str(model['E'][1]),
               ClModelCoarseCells=str(sum(m[2] for m in model.values())))
    require((model['A'][0], model['D'][0], model['E'][0]) == (2, 4, 4), 'Lease model failures changed')
    # B: recording neutrality and distinct share.
    cb1 = b['H_CB1']['settings']
    traced = {k: v['geometric_mean_ratio'] for k, v in cb1.items() if '_traced_' in k}
    stats = [v['geometric_mean_ratio'] for k, v in cb1.items() if '_stats_' in k]
    out['ClStatsRatioRange'] = span(stats)
    out['ClTracedCoarseRange'] = span([v for k, v in traced.items() if '_A_' in k])
    out['ClTracedLeaseMax'] = n3(max(v for k, v in traced.items() if '_AMIN_' in k))
    out['ClTracedLeaseMaxPct'] = f"{100 * (max(v for k, v in traced.items() if '_AMIN_' in k) - 1):.1f}"
    # The three non-equivalent H-CB1 tests: all traced Lease at sixteen readers.
    bad = {k: v for k, v in cb1.items() if v['classification'] != 'equivalent'}
    require(sorted(bad) == ['CB_r16_d0020_traced_AMIN_R', 'CB_r16_d0020_traced_AMIN_W',
                            'CB_r16_d0200_traced_AMIN_W'], f'H-CB1 exceptions changed: {sorted(bad)}')
    w20 = bad['CB_r16_d0020_traced_AMIN_W']
    require(w20['classification'] == 'not_equivalent' and w20['level'] == 0.9, 'H-CB1 W d=20 class')
    require(all(bad[k]['classification'] == 'inconclusive' for k in
                ('CB_r16_d0020_traced_AMIN_R', 'CB_r16_d0200_traced_AMIN_W')), 'H-CB1 inconclusive set')
    require(abs(w20['geometric_mean_ratio'] - max(v for k, v in traced.items() if '_AMIN_' in k)) < 1e-12,
            'largest traced Lease ratio is not the non-equivalent test')
    out['ClTracedLeaseNotEqCI'] = f"[{n3(w20['t_ci'][0])}, {n3(w20['t_ci'][1])}]"
    out['ClTracedLeaseInconcR'] = n3(bad['CB_r16_d0020_traced_AMIN_R']['geometric_mean_ratio'])
    out['ClTracedLeaseInconcW'] = n3(bad['CB_r16_d0200_traced_AMIN_W']['geometric_mean_ratio'])
    out['ClRecordingEquivalent'] = str(b['H_CB1']['supported_settings'])
    out['ClRecordingPlanned'] = str(b['H_CB1']['planned'])
    require(all(cb1[k]['supported'] for k in cb1 if '_stats_' in k), 'stats-only recording not neutral')
    bd = {k: v['mean'] for k, v in b['H_CB2']['settings'].items()}
    out['ClBDistinct'] = ', '.join(n3(bd[k]) for k in ('CB_r04_d0020', 'CB_r04_d0200', 'CB_r16_d0020', 'CB_r16_d0200'))
    # C: across-rate shadow slope and the range of log free share it rested on.
    slope = c['H_M1']['domains']['shadow']
    require(not slope['supported'], 'H-M1 shadow')
    out['ClMemSlope'] = n3(slope['mean'])
    out['ClMemSlopeCI'] = ci(slope['t_ci'])
    # Per round: max minus min of ln(free share) over the four sync-on shadow cells.
    spans = []
    for k in range(1, 11):
        frees = [v['free_share'] for v in c['trials'].values()
                 if v['round'] == k and v['cell'].endswith('_shadow_on')]
        require(len(frees) == 4, f'C round {k}')
        spans.append(math.log(max(frees)) - math.log(min(frees)))
    out['ClMemLogFreeSpan'] = n3(sum(spans) / len(spans))
    # Measured k (phase statistics) against the configured count, CoarseLock trials.
    k2 = {t['k'] for o in (a, dd, e) for t in o['trials'].values() if t['arm'] == 'A' and t['cell'].endswith('second')}
    k1 = [t['k'] for o in (a, dd, e) for t in o['trials'].values() if t['arm'] == 'A' and t['cell'].endswith('inline')]
    require(k2 == {2} and min(k1) >= 1, 'measured k')
    out['ClKInlineMax'] = f'{max(k1):.4f}'
    out['TblLeaseModelRows'] = lease_model_rows((a, dd, e))
    out['TblLinuxOutcomeRows'] = outcome_rows(a, b, c, dd, e)
    out['ClMemShareRange'] = span([c['cells'][f'M_w{w:04d}_same_off']['metrics']['memtable_share']['mean']
                                   for w in (183, 366, 549, 732)])
    return out


def lease_model_rows(campaigns):
    """Every failing model cell (all Lease): means over the scored trials the verdict uses."""
    rows = []
    for o in campaigns:
        fam = next(o[k] for k in ('H_CA4', 'H_CD2', 'H_CE3') if k in o)
        for key, cell in fam['settings'].items():
            if cell['supported'] is not False:
                continue
            require(key.endswith('_AMIN'), f'non-Lease model failure {key}')
            name = key[:-len('_AMIN')]
            trials = [t for t in o['trials'].values() if t['cell'] == name and t['arm'] == 'AMIN'
                      and t['q'] and t['q_hat'] is not None and t['q_hat_smooth'] is not None and not t['boundary']]
            require(len(trials) == cell['n'], f'scored trials {key}')
            mean = lambda f: sum(f(t) for t in trials) / len(trials)
            step = cell['predictors']['step']['mean_error']
            smooth = cell['predictors']['smooth']['mean_error']
            require(abs(step - mean(lambda t: t['q_hat'] / t['q'] - 1)) < 1e-12, f'step error {key}')
            label = name.replace('_', r'\_')
            rows.append(f"\\texttt{{{label}}} & {len(trials)}/{cell['n_trials']} & {n2(mean(lambda t: t['x']))} & "
                        f"{n3(mean(lambda t: t['q']))} & {n2(mean(lambda t: t['q_hat']))} & {step:+.3f} & {smooth:+.3f} \\\\")
    return '\n'.join(rows)


def outcome_rows(a, b, c, dd, e):
    """One row per session-1 pre-specified family, copied from the frozen outputs."""
    rows = []
    for camp, o, keys in (('A', a, ('H_CA1', 'H_CA2', 'H_CA3', 'H_CA4')), ('B', b, ('H_CB1', 'H_CB2')),
                          ('D', dd, ('H_CD1', 'H_CD2')), ('E', e, ('H_CE1', 'H_CE2', 'H_CE3'))):
        for k in keys:
            h = o[k]
            rows.append(f"{camp} & {k.replace('_', '-')} & {h['supported_settings']}/{h['planned']} & "
                        f"{h['verdict'].replace('_', ' ')} \\\\")
    for k in ('H_M1', 'H_M2', 'H_M3', 'H_M4', 'H_X'):
        v = c[k]['supported']
        rows.append(f"C & {k.replace('_', '-')} & -- & {'supported' if v else 'not supported'} \\\\")
    return '\n'.join(rows)


# ---------------------------------------------------------------------------
# Session 2: H (clident) and F (clmemhold)
# ---------------------------------------------------------------------------

def mean_of(o, cell, metric):
    return o['cells_descriptive'][cell][metric]['mean']


def session2_h(o):
    out = {}
    for h, planned in (('H_I1', 8), ('H_I2', 4), ('H_I3', 4), ('H_I4', 4)):
        require(o[h]['verdict'] == 'supported' and o[h]['planned'] == planned, f'{h} no longer supported')
    s1, s2, s3, s4 = (o[h]['settings'] for h in ('H_I1', 'H_I2', 'H_I3', 'H_I4'))
    out['HCountRange'] = span([v['mean'] for v in s1.values()])
    out['HDistinctPfRange'] = span([v['mean'] for v in s2.values()])
    out['HDistinctGainRange'] = span([v['mean'] for v in s3.values()])
    require(all(v['level'] == .95 and v['n'] == 15 for v in s3.values()), 'H-I3 interval level or rounds')
    out['HDistinctGainCIs'] = '; '.join(f"{n3(s3[e]['mean'])} {ci(s3[e]['t_ci'])}" for e in CONFIRMATORY)
    go_distinct = [mean_of(o, f'{e}_go_A', 'a_distinct') for e in CONFIRMATORY]
    out['HDistinctGoRangeTwo'] = span(go_distinct, n2)
    out['HDistinctGo'] = ', '.join(n3(mean_of(o, f'{e}_go_A', 'a_distinct')) for e in CONFIRMATORY)
    out['HPendingRange'] = span([v['repeat_pending_share']['mean'] for v in s4.values()])
    out['HPrevShortRange'] = span([v['repeat_prev_short_share']['mean'] for v in s4.values()], lambda x: f'{x:.4f}')
    shorts = [mean_of(o, f'{e}_go_A', 'short_share') for e in CONFIRMATORY]
    out['HShortShareRange'] = span(shorts, n2)
    rep = [mean_of(o, f'{e}_go_A', 'repeat_share') for e in CONFIRMATORY]
    out['HRepeatGoRange'] = span(rep)
    rep_pf = [mean_of(o, f'{e}_phasefair_A', 'repeat_share') for e in CONFIRMATORY]
    out['HRepeatPfRange'] = span(rep_pf)
    pend_pf = [mean_of(o, f'{e}_phasefair_A', 'repeat_pending_share') for e in CONFIRMATORY]
    out['HPendingPfRange'] = span(pend_pf)
    # q = k x (reads per reader per acquisition): the throughput-counter ratio q/k and the
    # trace count form are independent measurements of the second factor. Largest gap
    # between their cell means over CoarseLock cells (all six entries, both locks).
    gaps, ks = [], set()
    for cell in {t['cell'] for t in o['trials'].values()}:
        ts = [t for t in o['trials'].values() if t['cell'] == cell and t['arm'] == 'A']
        ks.update(t['k'] for t in ts)
        gaps.append(abs(sum(t['q'] / t['k'] for t in ts) / len(ts) - sum(t['a_count'] for t in ts) / len(ts)))
    require(ks == {2}, f'measured k in H CoarseLock cells: {ks}')
    out['HDecompMaxGap'] = f'{max(gaps):.4f}'
    # Exploratory r=16, d=0, Go: repeats per reader slot (Count - Distinct, a linear
    # difference of trial means) against repeats per read (mean of per-trial shares).
    e = 'CI_r16_d0000_go_A'
    out['HZeroRepeatPerSlotGoSixteen'] = n3(mean_of(o, e, 'a_count') - mean_of(o, e, 'a_distinct'))
    out['HZeroRepeatShareGoSixteen'] = n3(mean_of(o, e, 'repeat_share'))
    # d = 0, exploratory.
    for e, name in zip(EXPLORATORY, ('Four', 'Sixteen')):
        for pol, pname in (('go', 'Go'), ('phasefair', 'Pf')):
            out[f'HZeroQ{pname}{name}'] = n3(mean_of(o, f'{e}_{pol}_A', 'q'))
            out[f'HZeroDistinct{pname}{name}'] = n3(mean_of(o, f'{e}_{pol}_A', 'a_distinct'))
            out[f'HZeroRepeatShare{pname}{name}'] = n3(mean_of(o, f'{e}_{pol}_A', 'repeat_share'))
        out[f'HZeroQPfCI{name}'] = ci(o['d0_exploratory'][e]['q_band_phasefair']['t_ci'])
    require(float(out['HZeroQPfSixteen']) > 2.10, 'phase-fair q at r16 d0 no longer above 2.10')
    # Lease, descriptive: q under both locks and repeat share under phase-fair.
    for e, name in zip(CONFIRMATORY, ('FourTwenty', 'FourTwoHundred', 'SixteenTwenty', 'SixteenTwoHundred')):
        out[f'HLeaseQGo{name}'] = n3(mean_of(o, f'{e}_go_AMIN', 'q'))
        out[f'HLeaseQPf{name}'] = n3(mean_of(o, f'{e}_phasefair_AMIN', 'q'))
    out['HLeaseRepeatPfRange'] = span([mean_of(o, f'{e}_phasefair_AMIN', 'repeat_share') for e in CONFIRMATORY])
    out['HLeaseRepeatGoRange'] = span([mean_of(o, f'{e}_go_AMIN', 'repeat_share') for e in CONFIRMATORY])
    # Phase-fair over Go throughput, CoarseLock and Lease, paired geometric ratios.
    ratios = o['phasefair_over_go']
    def rr(entries, arm, metric):
        return [ratios[f'{e}_{arm}_{metric}']['geometric_mean_ratio'] for e in entries]
    out['HCostDTwoHundred'] = span(rr(('CI_r04_d0200', 'CI_r16_d0200'), 'A', 'R') + rr(('CI_r04_d0200', 'CI_r16_d0200'), 'A', 'W'))
    out['HCostCoarseRSixteen'] = span(rr(('CI_r16_d0000', 'CI_r16_d0020'), 'A', 'R'))
    out['HCostCoarseWSixteen'] = span(rr(('CI_r16_d0000', 'CI_r16_d0020'), 'A', 'W'))
    out['HCostLeaseWSixteen'] = span(rr(('CI_r16_d0000', 'CI_r16_d0020'), 'AMIN', 'W'))
    out['HCostAllR'] = span([v['geometric_mean_ratio'] for k, v in ratios.items() if k.endswith('_R')])
    out['HCostAllW'] = span([v['geometric_mean_ratio'] for k, v in ratios.items() if k.endswith('_W')])
    # Comparison table: one row per entry, CoarseLock (A).
    rows = []
    for e in CONFIRMATORY + EXPLORATORY:
        r, d = int(e.split('_')[1][1:]), int(e.split('_d')[1])
        cells = []
        for metric in ('q', 'a_count', 'a_distinct', 'repeat_share'):
            cells += [n3(mean_of(o, f'{e}_go_A', metric)), n3(mean_of(o, f'{e}_phasefair_A', metric))]
        cells += [n3(ratios[f'{e}_A_R']['geometric_mean_ratio']), n3(ratios[f'{e}_A_W']['geometric_mean_ratio'])]
        dose = '0' if d == 0 else f'{d}\\,\\(\\mu\\)s'
        mark = '' if e in CONFIRMATORY else '$^\\dagger$'
        rows.append(f'{r} & {dose}{mark} & ' + ' & '.join(cells) + r' \\')
        if e == CONFIRMATORY[-1]:
            rows.append(r'\midrule')
    out['TblLockRows'] = '\n'.join(rows)
    out['TblIdentOutcomeRows'] = '\n'.join(
        f"H & {k.replace('_', '-')} & {o[k]['supported_settings']}/{o[k]['planned']} & {o[k]['verdict'].replace('_', ' ')} \\\\"
        for k in ('H_I1', 'H_I2', 'H_I3', 'H_I4'))
    return out


def session2_f(o):
    out = {}
    for h in ('H_F1', 'H_F2', 'H_F3', 'H_F4', 'H_X'):
        require(o[h]['supported'] is True, f'{h} no longer supported')
    sl = o['H_F1']['combinations']
    out['FSlopeRange'] = span([v['mean'] for v in sl.values()])
    out['FSlopeCILow'] = n3(min(v['t_ci'][0] for v in sl.values()))
    out['FSlopeCIHigh'] = n3(max(v['t_ci'][1] for v in sl.values()))
    f2 = o['H_F2']
    out['FRateShadow'] = n3(f2['geometric_mean_ratio'])
    out['FRateShadowCI'] = ci([math.exp(x) for x in f2['t_ci_log']])
    f3 = o['H_F3']
    out['FInteraction'] = n2(f3['ratio_of_ratios'])
    out['FInteractionCI'] = ci([math.exp(x) for x in f3['t_ci']])
    same = o['rate_effect_context']['same']
    out['FRateSame'] = n3(same['geometric_mean_ratio'])
    require(same['level'] == .9 and o['H_F2']['level'] == .9, 'F interval levels')
    out['FRateSameCI'] = ci(same['t_ci'])
    out['FRateShadowPct'] = f"{100 * (1 - f2['geometric_mean_ratio']):.1f}"
    out['FQRange'] = span([v['geometric_mean_ratio'] for v in o['H_F4']['combinations'].values()])
    out['FRivalRange'] = span([v['geometric_mean_ratio'] for v in o['sync_rival'].values()])
    # The rival has no Holm family in the protocol; its raw TOST p values are reported.
    rival_p = [v['p_tost'] for v in o['sync_rival'].values()]
    require(max(rival_p) < .05, 'rival no longer equivalent everywhere at raw p < .05')
    out['FRivalPMax'] = f'{max(rival_p):.3f}'
    out['FAddedHold'] = span([v['value'] for v in o['H_X']['added_hold_at_largest_delay'].values()])
    sync_hold = [o['cells'][f'MH_w{w:04d}_{d}_sync']['metrics']['hold_share']['mean'] for w in (183, 732) for d in ('same', 'shadow')]
    out['FSyncHoldRange'] = span(sync_hold, n2)
    mem = o['H_X']['same_memtable_share_rises']
    out['FMemShareLow'], out['FMemShareHigh'] = n3(mem['mean_183']), n3(mem['mean_732'])
    # Arithmetic bound, not a test: if a memory-served read cost nothing and every other
    # read cost the same, capacity would scale with 1/(1 - memory share).
    out['FMemBound'] = n2((1 - mem['mean_183']) / (1 - mem['mean_732']))
    # Range of ln(free share) per round across the four delay cells, averaged (cf. ClMemLogFreeSpan).
    spans = []
    for w in (183, 732):
        for d in ('same', 'shadow'):
            delays = (0, 820, 1640, 2459) if w == 183 else (0, 205, 410, 615)
            for k in range(1, 11):
                frees = [o['trials'][f'MH_w{w:04d}_{d}_d{x:04d}_t{k:02d}_B']['free_share'] for x in delays]
                spans.append(math.log(max(frees)) - math.log(min(frees)))
    out['FLogFreeSpan'] = n3(sum(spans) / len(spans))
    # Added hold shares are rate x delay, from the planned cells (both rates must agree).
    shares = {w: [round(w * x / 1e6, 2) for x in ((0, 820, 1640, 2459) if w == 183 else (0, 205, 410, 615))] for w in (183, 732)}
    require(shares[183] == shares[732], 'added shares differ between rates')
    out['FAddedShares'] = ', '.join(f'{x:.2f}' if x else '0' for x in shares[183][:-1]) + f' or {shares[183][-1]:.2f}'
    planned = sorted({o['cells'][c]['nominal'].get('commit_hold_delay_us', 0) for c in o['cells']})
    require(planned == sorted({0, 820, 1640, 2459, 205, 410, 615}), f'planned delays changed: {planned}')
    rows = [f"F & H-F1 & {sum(v['supported'] for v in sl.values())}/{len(sl)} & supported \\\\",
            "F & H-F2 & 1/1 & supported \\\\", "F & H-F3 & 1/1 & supported \\\\",
            f"F & H-F4 & {sum(v['supported'] for v in o['H_F4']['combinations'].values())}/{len(o['H_F4']['combinations'])} & supported \\\\",
            "F & H-X & -- & supported \\\\"]
    out['TblMemholdOutcomeRows'] = '\n'.join(rows)
    return out


def host_facts(s1, s2):
    """Node facts are copied from the two node logs; each must appear there verbatim."""
    logs = (s1 / 'NODE_LOG.md').read_text(encoding='utf-8') + (s2 / 'NODE_LOG.md').read_text(encoding='utf-8')
    facts = dict(ClNodeType='c6620', ClCPU='Xeon Gold 5512U', ClLogicalCPUs='56', ClCores='28',
                 ClKernel='6.8.0-149-generic', ClDisk='Dell DC NVMe ISE 7450')
    for v in facts.values():
        require(v in logs, f'node fact {v!r} not in the node logs')
    counts = dict(ClTrialsA=320, ClTrialsB=360, ClTrialsC=160, ClTrialsD=160, ClTrialsE=80, ClTrialsH=360, ClTrialsF=200)
    facts.update({k: str(v) for k, v in counts.items()})
    facts['ClTrialsTotal'] = f'{sum(counts.values()):,}'
    return facts


def trial_counts(s1d, s2d):
    """Each campaign's successful count must equal the planned count used above."""
    for name, n in (('clcoupling', 320), ('cltrace', 360), ('clwriters', 160), ('clnvme', 80)):
        c = load(s1d / f'{name}.json')['counts']
        require(c['successful'] == c['planned'] == n and c['failed'] == 0, f'{name} counts')
    c = load(s1d / 'memtable/x_memtable_results.json.gz')['counts']
    require(c['successful'] == c['planned'] == 160, 'memtable counts')
    for name, n in (('clident.json', 360), ('clmemhold.json.gz', 200)):
        c = load(s2d / name)['counts']
        require(c['successful'] == c['planned'] == n and c['failed'] == 0, f'{name} counts')


def macro_text(values):
    lines = ['% Generated by x_cloudlab_paper_outputs.py; do not edit.',
             '% Sources: X_CLOUDLAB/analysis (session 1) and X_CLOUDLAB2/analysis (session 2).']
    for k in sorted(values):
        require(k.isalpha(), f'macro name {k}')
        lines.append(f'\\gdef\\{k}{{{values[k]}}}%' if not k.startswith('Tbl') else f'\\gdef\\{k}{{%\n{values[k]}\n}}%')
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------------------
# Trace excerpt and figures
# ---------------------------------------------------------------------------

FIELDS = ('op', 'worker', 'lock_enter', 'lock_acquired', 'lock_released', 'io_blocks',
          'flush_enter', 'flush_acquired', 'flush_released')


def _int(v):
    return int(v) if v != '' else None


def read_trace(path):
    rows = []
    with gzip.open(path, 'rt', newline='') as f:
        for row in csv.DictReader(f):
            rows.append({k: (row[k] if k == 'op' else _int(row[k])) for k in FIELDS})
    return rows


def writer_acquisitions(rows):
    acq = []
    for r in rows:
        if r['op'] == 'w':
            acq.append((r['lock_acquired'], r['lock_enter'], r['lock_released'], 'commit'))
            if r['flush_acquired'] is not None:
                acq.append((r['flush_acquired'], r['flush_enter'], r['flush_released'], 'flush'))
    return sorted(a for a in acq if a[0] is not None)


def extract_timeline(campaign_dir, out_dir=TIMELINE, offset_ns=1_000_000_000, before=1, after=4):
    """Cut a few writer acquisitions from each of two traced trials.

    Go: the window opened by a commit that holds the first repeat after offset_ns.
    Phase-fair: the first commit acquisition after the same offset. Both keep
    `before` acquisitions before and `after` after that window's opening one.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {}
    for policy, trial in TIMELINE_TRIALS.items():
        src = Path(campaign_dir) / 'trials' / f'{trial}_phases.csv.gz'
        rows = read_trace(src)
        acq = writer_acquisitions(rows)
        times = [a[0] for a in acq]
        if policy == 'go':
            reads = sorted((r['worker'], r['lock_acquired']) for r in rows if r['op'] == 'r' and r['lock_acquired'] is not None)
            opening = None
            for (w0, t0), (w1, t1) in zip(reads, reads[1:]):
                if w0 != w1 or t1 < offset_ns:
                    continue
                import bisect
                i0, i1 = bisect.bisect_left(times, t0), bisect.bisect_left(times, t1)
                if i0 == i1 and acq[i0 - 1][3] == 'commit' and acq[i0 - 1][0] > offset_ns:
                    cand = i0 - 1
                    opening = cand if opening is None else min(opening, cand)
            require(opening is not None, 'no repeat after the offset')
        else:
            opening = next(i for i, a in enumerate(acq) if a[0] >= offset_ns and a[3] == 'commit')
        lo_i, hi_i = opening - before, opening + after
        start, end = acq[lo_i][1], acq[hi_i][2]
        keep = []
        for r in rows:
            stamps = [r[k] for k in ('lock_enter', 'lock_acquired', 'lock_released', 'flush_enter',
                                     'flush_acquired', 'flush_released') if r[k] is not None]
            if stamps and max(stamps) >= start and min(stamps) <= end:
                keep.append(r)
        buf = io.StringIO()
        writer = csv.DictWriter(buf, FIELDS, lineterminator='\n')
        writer.writeheader()
        for r in sorted(keep, key=lambda r: (r['op'], r['worker'], r['lock_acquired'] or 0)):
            writer.writerow({k: '' if r[k] is None else r[k] for k in FIELDS})
        data = buf.getvalue().encode()
        name = f'{trial}_excerpt.csv.gz'
        (out_dir / name).write_bytes(gzip.compress(data, mtime=0))
        meta[policy] = dict(source=f'trials/{trial}_phases.csv.gz', source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                            excerpt=name, start_ns=start, end_ns=end, opening_acquisition_ns=acq[opening][0],
                            rule='go: window opened by the first commit acquisition after offset_ns that holds a repeat; '
                                 'phasefair: first commit acquisition after offset_ns; '
                                 f'{before} acquisition(s) before and {after} after; rows overlapping the span',
                            offset_ns=offset_ns)
    (out_dir / 'timeline_meta.json').write_text(json.dumps(meta, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    return meta


def figures(o_h, o_f, out_dir, timeline_dir=TIMELINE):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import x_readcost_figures as base_fig
    base_fig.setup()
    plt.rcParams['font.family'] = 'DejaVu Sans'  # Inter (CFF) triggered Poppler font-type warnings
    out_dir.mkdir(parents=True, exist_ok=True)

    # Measured timeline: writer and four readers, Go above, phase-fair below.
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D
    import bisect
    meta = json.loads((timeline_dir / 'timeline_meta.json').read_text(encoding='utf-8'))
    fig, axes = plt.subplots(2, 1, figsize=(7.0, 3.9))
    repeats_shown = 0
    for ax, policy, title in zip(axes, ('go', 'phasefair'), ("Go's sync.RWMutex", 'Phase-fair lock')):
        m = meta[policy]
        with gzip.open(timeline_dir / m['excerpt'], 'rt', newline='') as f:
            rows = [{k: (r[k] if k == 'op' else _int(r[k])) for k in FIELDS} for r in csv.DictReader(f)]
        t0 = m['start_ns']
        us = lambda t: (t - t0) / 1000
        acq = writer_acquisitions(rows)
        times = [a[0] for a in acq]
        color = COLORS[policy]
        for a_t, e_t, r_t, kind in acq:
            if us(e_t) >= 0:
                ax.plot([us(e_t), us(a_t)], [4.6, 4.6], color='#888888', linestyle=(0, (1, 1)), linewidth=1)
            ax.add_patch(plt.Rectangle((us(a_t), 4.6 - .22), max(us(r_t) - us(a_t), 2.0), .44,
                                       color='#333333' if kind == 'commit' else '#999999', linewidth=0))
            ax.axvline(us(a_t), color='#cccccc', linewidth=.6, zorder=0)
        reads = sorted(((r['worker'], r['lock_acquired'], r['lock_enter'], r['lock_released'], r['io_blocks'])
                        for r in rows if r['op'] == 'r' and r['lock_acquired'] is not None), key=lambda x: (x[0], x[1]))
        prev, per_window, last = {}, {}, {}
        for w, a_t, e_t, r_t, io_b in reads:
            y = 3 - w
            win = bisect.bisect_left(times, a_t)
            inside = 0 < win < len(times)
            repeat = inside and prev.get(w) == win
            prev[w] = win
            if inside:
                per_window.setdefault(win, {}).setdefault(w, 0)
                per_window[win][w] += 1
            if e_t is not None and e_t < a_t and us(e_t) >= 0:
                ax.plot([us(e_t), us(a_t)], [y, y], color='#888888', linestyle=(0, (1, 1)), linewidth=1)
            width = max(us(r_t) - us(a_t), 2.0)
            if io_b:
                ax.add_patch(plt.Rectangle((us(a_t), y - .2), width, .4, color=color, linewidth=0))
            else:
                ax.add_patch(plt.Rectangle((us(a_t), y - .2), width, .4, facecolor='white', edgecolor=color, linewidth=1))
            if repeat:
                repeats_shown += policy == 'go'
                ax.annotate('repeat', (us(a_t) + width / 2, y + .24), fontsize=6, ha='center', va='bottom', color='#222222')
                pa, pr, pio = last[w]
                if not pio:
                    ax.annotate(f'block-free read ({(pr - pa) / 1000:.1f} µs)', xy=(us(pa), y + .2), xytext=(us(pa) - 6, y + .62),
                                fontsize=6, ha='right', va='center', color='#222222',
                                arrowprops=dict(arrowstyle='->', lw=.6, color='#222222'))
            last[w] = (a_t, r_t, io_b)
        # Name a reader with no read in a window where another reader repeated.
        for win, counts in per_window.items():
            if any(c > 1 for c in counts.values()):
                ax.axvspan(us(times[win - 1]), us(times[win]), color='#f2f2f2', zorder=-1)
                for w in range(4):
                    if counts.get(w, 0) == 0:
                        mid = (us(times[win - 1]) + us(times[win])) / 2
                        ax.text(mid, 3 - w, 'no read', fontsize=6, ha='center', va='center', color='#222222',
                                bbox=dict(facecolor='white', edgecolor='none', pad=.5))
        ax.set_yticks([4.6, 3, 2, 1, 0], ['writer', 'reader 0', 'reader 1', 'reader 2', 'reader 3'])
        ax.set_ylim(-.6, 5.2)
        ax.set_xlim(0, us(m['end_ns']))
        ax.set_title(title, fontsize=8, loc='left')
        ax.spines[['top', 'right']].set_visible(False)
    axes[1].set_xlabel('time from excerpt start (µs); vertical lines are writer acquisitions')
    handles = [Patch(color='#333333', label='commit hold'), Patch(color='#999999', label='flush-check hold'),
               Patch(color=COLORS['go'], label='read (≥1 SSTable block)'),
               Patch(facecolor='white', edgecolor='#555555', label='read (no SSTable block)'),
               Line2D([], [], color='#888888', linestyle=(0, (1, 1)), label='waiting for the lock')]
    fig.legend(handles=handles, loc='lower center', ncol=5, frameon=False, fontsize=6.5)
    fig.tight_layout(rect=(0, .06, 1, 1))
    require(repeats_shown >= 1, 'timeline excerpt shows no repeat under Go')
    fig.savefig(out_dir / 'fig_cl_timeline.pdf', metadata={'CreationDate': None, 'ModDate': None})
    fig.savefig(out_dir / 'fig_cl_timeline.png', dpi=300)
    plt.close(fig)

    # Count and distinct share, Go vs phase-fair, CoarseLock.
    entries = CONFIRMATORY + EXPLORATORY
    labels = [f'r={int(e.split("_")[1][1:])}\n{int(e.split("_d")[1])} µs' + ('\n(expl.)' if e in EXPLORATORY else '') for e in entries]
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.2), sharey=True)
    for ax, metric, title in zip(axes, ('a_count', 'a_distinct'),
                                 ('reads per reader per window', 'distinct readers per reader slot')):
        for j, (policy, marker, name) in enumerate((('go', 'o', "Go RWMutex"), ('phasefair', 's', 'phase-fair'))):
            xs = [i + (j - .5) * .25 for i in range(len(entries))]
            ys = [mean_of(o_h, f'{e}_{policy}_A', metric) for e in entries]
            ax.plot(xs, ys, linestyle='none', marker=marker, markersize=5, color=COLORS[policy], label=name)
        ax.axhspan(.90, 1.10, color='#eeeeee', zorder=0)
        ax.axvline(len(CONFIRMATORY) - .5, color='#bbbbbb', linewidth=.6)
        ax.set_xticks(range(len(entries)), labels, fontsize=6)
        ax.set_title(title, fontsize=8, loc='left')
        base_fig.decorate(ax)
    axes[0].set_ylim(0, 1.15)
    axes[0].legend(loc='lower left', frameon=False)
    base_fig.save(fig, out_dir, 'fig_cl_identity')

    # F: log reads against log free share at fixed write rate.
    fig, axes = plt.subplots(1, 2, figsize=(3.5, 2.1), sharey=True)
    for ax, w in zip(axes, (183, 732)):
        for d, marker in (('same', 'o'), ('shadow', 's')):
            pts = [(v['free_share'], v['R']) for v in o_f['trials'].values()
                   if v['cell'].startswith(f'MH_w{w:04d}_{d}_d')]
            ax.loglog([p[0] for p in pts], [p[1] for p in pts], linestyle='none', marker=marker, markersize=3,
                      color=COLORS[d], alpha=.8, label=f'{d} keys')
            # Reference: slope 1 through the geometric mean capacity of these trials.
            cap = math.exp(sum(math.log(r / f) for f, r in pts) / len(pts))
            xs = [min(p[0] for p in pts), 1.0]
            ax.plot(xs, [cap * x for x in xs], color=COLORS[d], linestyle='--', linewidth=1)
        ax.set_title(f'{w} writes/s', fontsize=8, loc='left')
        ax.set_xlabel('free share (log)')
        from matplotlib.ticker import FixedLocator, NullFormatter, FuncFormatter
        ax.xaxis.set_major_locator(FixedLocator([.6, .8, 1.0]))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v:.1f}'))
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.yaxis.set_major_locator(FixedLocator([6e5, 8e5, 1e6, 1.2e6, 1.4e6]))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v / 1e6:.1f}M'))
        ax.yaxis.set_minor_formatter(NullFormatter())
        base_fig.decorate(ax)
    axes[0].set_ylabel('reads/s (log)')
    axes[1].legend(loc='lower right', frameon=False, fontsize=6, handletextpad=.2)
    for ax in axes:
        ax.tick_params(labelsize=6.5)
    base_fig.save(fig, out_dir, 'fig_cl_memhold')


def run(s1d, s2d, macros_out, figures_dir, with_figures=True):
    trial_counts(s1d / 'analysis', s2d / 'analysis')
    o_h = load(s2d / 'analysis/clident.json')
    o_f = load(s2d / 'analysis/clmemhold.json.gz')
    values = {**session1(s1d / 'analysis'), **session2_h(o_h), **session2_f(o_f), **host_facts(s1d, s2d)}
    macros_out.write_text(macro_text(values), encoding='utf-8', newline='\n')
    if with_figures:
        figures(o_h, o_f, figures_dir)
    return values


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--session1', type=Path, default=S1)
    p.add_argument('--session2', type=Path, default=S2)
    p.add_argument('--macros-out', type=Path, default=ROOT / 'paper/generated/cloudlab.tex')
    p.add_argument('--figures-dir', type=Path, default=ROOT / 'paper/figures/x_readcost')
    p.add_argument('--no-figures', action='store_true')
    p.add_argument('--extract-timeline', type=Path, help='unpacked full clident campaign directory')
    args = p.parse_args()
    if args.extract_timeline:
        print(json.dumps(extract_timeline(args.extract_timeline), indent=2))
        return 0
    run(args.session1, args.session2, args.macros_out, args.figures_dir, not args.no_figures)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
