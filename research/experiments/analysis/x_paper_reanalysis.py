#!/usr/bin/env python3
"""Re-analysis of retained records for the paper revision; never launches trials.

Read-only on every campaign folder and results JSON. Writes
  paper/generated/reanalysis.tex  (LaTeX macros, names Re<CamelCase>, letters only)
  research/experiments/phase_i7/X_READCOST/analysis_reanalysis/x_paper_reanalysis.json
Both outputs are deterministic (no timestamps, sorted keys).

Tasks covered here (numbering follows the revision brief):
  1  reads per reader per commit, q = R/(r W), by design
  2  CoarseLock/Lease read ratio by dose, peak, CI overlap, plan scan for delay mode
  3  writer-side timing recorded per Mixed cell
  4  exploratory read-cost model for the follow-up (H-F1 shortfall)
  5  equivalence results re-classified at +-5% beside +-10%
  7  trials run but not retained (counted from ledgers and folders)
Existing analysis modules are imported by path and never edited.
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import re
import statistics as st
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
X = ROOT / 'research/experiments/phase_i7/X_READCOST'


def load_sibling(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


followup = load_sibling('x_followup_analyze')
settled = followup.settled
paced = followup.paced
base = followup.base            # x_readcost_analyze: load_campaign, paired_stats, holm
np = base.np
stats = base.stats
require = base.require

ARMS3 = ('A', 'AMIN', 'B')
NAME = {'A': 'Coarse', 'AMIN': 'Lease', 'B': 'Snapshot'}
LONG = {'A': 'CoarseLock', 'AMIN': 'Lease', 'B': 'Snapshot'}
MIXED = [f'X1_r{r:02d}_{d}' for r in (4, 16) for d in ('d0000', 'd0020', 'd0200', 'd2000')]
CHURN = [f'X3_r{r:02d}' for r in (1, 4, 16)]
WORD = {'d0000': 'Zero', 'd0020': 'Twenty', 'd0200': 'TwoHundred', 'd2000': 'TwoMs'}
DOSE_US = {'d0000': 0, 'd0020': 20, 'd0200': 200, 'd2000': 2000}
RWORD = {1: 'One', 4: 'Four', 16: 'Sixteen'}
GROUP_TAG = {'H2 writes': 'HTwoWrites', 'H2 reads': 'HTwoReads', 'H2 publication waits': 'HTwoWaits',
             'H-C primary (compaction on)': 'HCPrimary', 'H-C secondary (compaction off)': 'HCSecondary',
             'H-T2 writes (free writer)': 'HTTwoWrites', 'H-T2 reads, read-only': 'HTTwoReadOnly',
             'H-T2 reads, free writer': 'HTTwoReadsFreeWriter', 'H-P2': 'HPTwo', 'H-P3': 'HPThree',
             'H-P4 reads': 'HPFourReads', 'H-P4 writes': 'HPFourWrites', 'H-M2 (predicted not equivalent)': 'HMTwo',
             'H-W (predicted not equivalent)': 'HW', 'H-R': 'HR', 'H-F3': 'HFThree'}
M10, M05 = math.log(1 / .90), math.log(1 / .95)


# ---------------------------------------------------------------- helpers
def num(x, places=3):
    return f'{x:.{places}f}'


def ratio_text(point, ci, places=3):
    return f'{num(point, places)} [{num(ci[0], places)}, {num(ci[1], places)}]'


def latest_paths(root):
    """trial_id -> path of the latest ledger attempt, which must have succeeded."""
    attempts = {}
    for line in (Path(root) / 'ledger.jsonl').read_text(encoding='utf-8').splitlines():
        e = json.loads(line)
        if e['event'] == 'FINISHED':
            attempts.setdefault(e['trial_id'], {})[e['attempt']] = e['status']
    paths = {}
    for tid, by_attempt in attempts.items():
        latest = max(by_attempt)
        if by_attempt[latest] == 'SUCCESS':
            paths[tid] = Path(root) / 'trials' / f'{tid}_a{latest}.json'
    return paths


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def mean_of(values):
    return st.fmean(values)


def span(values):
    return dict(min=min(values), max=max(values), mean=mean_of(values), n=len(values))


def tost_p(mean, sd, n, margin):
    """Same formula as x_readcost_analyze.tost, for an arbitrary margin."""
    require(sd > 0 and n >= 2, 'degenerate paired sample')
    se = sd / math.sqrt(n)
    lower = float(stats.t.sf((mean + margin) / se, n - 1))
    upper = float(stats.t.cdf((mean - margin) / se, n - 1))
    return max(lower, upper)


def ci90(mean, sd, n):
    half = float(stats.t.ppf(.95, n - 1)) * sd / math.sqrt(n)
    return mean - half, mean + half


# ------------------------------------------------------- tasks 1, 2, 3
def first_campaign():
    root = X / 'campaign'
    specs, groups, records, meta = base.load_campaign(root, False)
    require(meta['counts']['failed'] == 0 and meta['counts']['missing'] == 0, 'first campaign incomplete')
    return root, specs, groups, records, meta


def cell_trials(specs, records, cell, arm):
    return [(tid, records[tid]) for tid, s in sorted(specs.items())
            if s['cell'] == cell and s['arm'] == arm and tid in records]


def task1(specs, records, mechanism):
    cells, gap = {}, 0.
    for cell in MIXED + CHURN:
        r = base.cell_config(cell)['reader_concurrency']
        cells[cell] = {}
        for arm in ARMS3:
            q = []
            for _tid, rec in cell_trials(specs, records, cell, arm):
                require(rec['W'] > 0, 'zero write throughput in a q cell')
                q.append(rec['R'] / (r * rec['W']))
            cells[cell][arm] = span(q)
            stored = mechanism['cells'][cell]['arms'][arm]['reads_per_reader_per_commit']
            gap = max(gap, abs(cells[cell][arm]['mean'] - stored['mean']),
                      abs(cells[cell][arm]['min'] - stored['min']), abs(cells[cell][arm]['max'] - stored['max']))
    out = dict(cells=cells, max_abs_gap_to_mechanism_json=gap, by_design={})
    for scope, names in (('mixed', MIXED), ('all_eleven', MIXED + CHURN)):
        for arm in ARMS3:
            means = [cells[c][arm]['mean'] for c in names]
            out['by_design'].setdefault(scope, {})[arm] = dict(
                cell_mean_min=min(means), cell_mean_max=max(means),
                trial_min=min(cells[c][arm]['min'] for c in names),
                trial_max=max(cells[c][arm]['max'] for c in names), cells=len(names))
        every = out['by_design'][scope]
        every['all_designs'] = dict(
            cell_mean_min=min(v['cell_mean_min'] for v in every.values()),
            cell_mean_max=max(v['cell_mean_max'] for v in every.values()),
            trial_min=min(v['trial_min'] for v in every.values()),
            trial_max=max(v['trial_max'] for v in every.values()))
    return out


def log_pairs(groups, records, cell, metric, a, b):
    logs = []
    for (c, _k), g in sorted(groups.items()):
        if c == cell and all(g[x] in records for x in ARMS3):
            x, y = records[g[a]][metric], records[g[b]][metric]
            require(x > 0 and y > 0, 'nonpositive ratio input')
            logs.append(math.log(x) - math.log(y))
    return logs


def overlap(a, b):
    return a[0] <= b[1] and b[0] <= a[1]


def plan_delay_mode_scan():
    """Every plan in the seven campaigns: any key or value naming a delay mode or spin."""
    found, plans = [], []
    pattern = re.compile(r'delay_mode|read_delay_spin|delayspin|"spin"', re.I)
    for name in ('campaign', 'intervention', 'compaction', 'tablecount', 'paced', 'settled', 'followup'):
        text = (X / name / 'plan.json').read_text(encoding='utf-8')
        plans.append(name)
        if pattern.search(text):
            found.append(name)
    return dict(plans_scanned=plans, plans_naming_delay_mode_or_spin=found)


def task2(groups, records, stored):
    cells = {}
    for cell in MIXED:
        row = {}
        for metric in ('R', 'W'):
            logs = log_pairs(groups, records, cell, metric, 'A', 'AMIN')
            s = base.paired_stats(logs)
            ref = stored['cells'][cell]['ratios'][metric]['A/AMIN']
            require(abs(s['geometric_mean_ratio'] - ref['geometric_mean_ratio']) < 1e-12 and
                    max(abs(p - q) for p, q in zip(s['t_ci'], ref['t_ci'])) < 1e-12 and s['n'] == ref['n'],
                    f'ratio differs from stored results: {cell} {metric}')
            row[metric] = dict(point=s['geometric_mean_ratio'], ci95=s['t_ci'], n=s['n'], sd_log=s['sd_log'])
        cells[cell] = row
    out = dict(cells=cells, peak={}, overlap={}, level='95% paired log-t (base.paired_stats), as Table readgain')
    for r in (4, 16):
        names = [f'X1_r{r:02d}_{d}' for d in ('d0000', 'd0020', 'd0200', 'd2000')]
        points = [cells[c]['R']['point'] for c in names]
        peak = names[points.index(max(points))]
        cis = {c: cells[c]['R']['ci95'] for c in names}
        z, t, h, m = (cis[n] for n in names)
        out['peak'][str(r)] = dict(cell=peak, dose_us=DOSE_US[peak.split('_')[2]], point=max(points),
                                   points=dict(zip(names, points)))
        out['overlap'][str(r)] = dict(twenty_vs_zero=overlap(t, z), twenty_vs_two_hundred=overlap(t, h),
                                      twenty_vs_two_ms=overlap(t, m))
    out['plan_scan'] = plan_delay_mode_scan()
    return out


def task3(root, specs, groups, records):
    paths = latest_paths(root)
    cells, fields = {}, set()
    for cell in MIXED:
        cells[cell] = {}
        r = base.cell_config(cell)['reader_concurrency']
        for arm in ('A', 'AMIN'):
            vals = dict(hold_us=[], first_wait_ms=[], cycle_ms=[], commits=[], q=[])
            for tid, rec in cell_trials(specs, records, cell, arm):
                t = read_json(paths[tid])['result']
                fields.update(t['sync_instrumentation'])
                fields.update('writer_lock_wait_nanos.' + k for k in t['sync_instrumentation']['writer_lock_wait_nanos'])
                cs = next(iter(t['sync_instrumentation']['read_critical_section_nanos'].values()))
                writes = t['operations']['write_ops_completed_in_window']
                vals['hold_us'].append(cs['mean_nanos'] / 1e3)
                vals['first_wait_ms'].append(t['sync_instrumentation']['writer_lock_wait_nanos']['commit']['mean_nanos'] / 1e6)
                vals['cycle_ms'].append(t['timestamps']['measured_window_ns'] / writes / 1e6)
                vals['commits'].append(writes)
                vals['q'].append(t['operations']['read_ops_completed_in_window'] / (r * writes))
            cells[cell][arm] = {k: mean_of(v) for k, v in vals.items()}
            cells[cell][arm]['non_wait_cycle_ms'] = cells[cell][arm]['cycle_ms'] - cells[cell][arm]['first_wait_ms']
            cells[cell][arm]['n'] = len(vals['hold_us'])
    for cell in MIXED:
        zero = cells[f'X1_r{base.cell_config(cell)["reader_concurrency"]:02d}_d0000']
        for arm in ('A', 'AMIN'):
            cells[cell][arm]['cycle_increase_over_zero_ms'] = cells[cell][arm]['cycle_ms'] - zero[arm]['cycle_ms']
            cells[cell][arm]['non_wait_increase_over_zero_ms'] = (
                cells[cell][arm]['non_wait_cycle_ms'] - zero[arm]['non_wait_cycle_ms'])
    return dict(cells=cells, recorded_sync_fields=sorted(fields),
                validation_recorded_separately=False,
                supplement=task3_supplement())


def settled_phase_means(paths, cell, arm):
    out = {p: [] for p in ('lock_wait', 'validate', 'wal_write', 'wal_sync', 'apply', 'flush_check')}
    hold = []
    for tid, path in sorted(paths.items()):
        if f'{cell}_t' in tid and tid.endswith('_' + arm):
            r = read_json(path)['result']
            ph = r['stall_diagnostics']['phase_histograms']
            for p in out:
                out[p].append(ph[p]['stats']['mean'] / 1e6)
            hold.append(sum(ph[p]['stats']['mean'] for p in ('validate', 'wal_write', 'wal_sync', 'apply')) / 1e6)
    require(len(hold) == 10, f'expected ten settled trials for {cell} {arm}')
    return dict({p: mean_of(v) for p, v in out.items()}, hold_per_commit_ms=mean_of(hold), n=len(hold))


def task3_supplement():
    """Where phases are recorded (diag_trace on): settled S1 cells, below capacity, r=16."""
    paths = latest_paths(X / 'settled')
    out = {}
    for mode in ('closed', 'open'):
        for d in (0, 200, 2000):
            cell = f'S1_d{d:04d}_f20_{mode}'
            out[cell] = {arm: settled_phase_means(paths, cell, arm) for arm in ('A', 'AMIN')}
    return out


# ------------------------------------------------------------------ task 4
def free_share_of(result):
    """Follow-up definition: 1 - (sum of validate, WAL write, WAL sync, apply phase means) * commits / window."""
    d = result['stall_diagnostics']
    ph, count = d['phase_histograms'], d['commit_count']
    hold = sum(ph[p]['stats']['mean'] for p in ('validate', 'wal_write', 'wal_sync', 'apply'))
    return 1 - hold * count / result['timestamps']['measured_window_ns']


def memory_share_of(result):
    """Same definition as x_memtable_analyze/x_main_paper_outputs: memtable-resolved reads / completed reads."""
    return result['lsm_diagnostics']['measured_memtable_point_reads'] / result['operations']['read_ops_completed']


def follow_points(specs, records, paths, cells, arm):
    rows = []
    for tid, s in sorted(specs.items()):
        if s['cell'] in cells and s['arm'] == arm:
            r = read_json(paths[tid])['result']
            free = free_share_of(r)
            require(abs(free - records[tid]['free_share']) < 1e-12, 'free share differs from the follow-up loader')
            require(r['operations']['actual_memtable_hit_count'] == 0 and r['operations']['actual_sstable_hit_count'] == 0,
                    'per-source hit counts are expected to be unrecorded')
            rows.append(dict(tid=tid, cell=s['cell'], round=s['triplet'], R=records[tid]['R'], free=free,
                             m=memory_share_of(r), readers=r['config']['reader_concurrency']))
    return rows


def fit_line(points):
    """OLS of per-read cost (us per reader-slot) on memory share: cost = c_sst + (c_mem - c_sst) m."""
    xs = np.array([p['m'] for p in points])
    ys = np.array([p['readers'] * p['free'] / p['R'] * 1e6 for p in points])
    slope, intercept = np.polyfit(xs, ys, 1)
    return dict(c_sst=float(intercept), c_mem=float(intercept + slope), n=len(points),
                m_range=[float(xs.min()), float(xs.max())])


def predict(point, fit):
    cost = fit['c_sst'] + (fit['c_mem'] - fit['c_sst']) * point['m']
    require(cost > 0, 'nonpositive modelled read cost')
    return point['readers'] * point['free'] / cost * 1e6


def slope_for(groups, records, predicted):
    """Run the follow-up script's own slope test on modelled reads."""
    modelled = {tid: dict(rec, R=predicted.get(tid, rec['R'])) for tid, rec in records.items()}
    result = followup.slope_test(groups, modelled)
    return {arm: dict(mean=v['mean'], t_ci=v['t_ci'], n=v['n'], rounds=v['rounds']) for arm, v in result['arms'].items()}


def task4(specs, groups, records):
    root = X / 'followup'
    paths = latest_paths(root)
    measured = followup.slope_test(groups, records)
    out = dict(
        measured={arm: dict(mean=v['mean'], t_ci=v['t_ci'], n=v['n']) for arm, v in measured['arms'].items()},
        definition='R_hat = r * free / (m c_mem + (1 - m) c_sst); cost units are microseconds per reader slot',
        constant_cost_slope=1.0, variants={})
    settled_paths = latest_paths(X / 'settled')
    follow = {arm: follow_points(specs, records, paths, followup.F1, arm) for arm in followup.ARMS}
    mixes = {arm: follow_points(specs, records, paths, (followup.F3,), arm) for arm in followup.ARMS}
    variants = {name: dict(note=note, fits={}, per_cell={}, slope=None)
                for name, note in (
        ('out_of_sample', 'costs fitted on the settled campaign (S1_d0000_f20_closed, S3_d0000_f80_closed); no follow-up trial used'),
        ('in_sample', 'costs fitted on the same 40 F1 trials per design (in-sample)'),
        ('leave_one_rate_out', 'costs fitted on three F1 rates per design, predicting the fourth (partly in-sample)'),
    )}
    pred = {name: {} for name in variants}
    for arm in followup.ARMS:
        # out of sample: settled campaign, same hardware, d=0, closed readers, r=16, 1 MiB memtable
        calib = []
        for tid, path in sorted(settled_paths.items()):
            m = re.fullmatch(r'(S1_d0000_f20_closed|S3_d0000_f80_closed)_t(\d\d)_(\w+)', tid)
            if m and m.group(3) == arm:
                r = read_json(path)['result']
                calib.append(dict(R=r['throughput']['read_ops_per_sec'], free=free_share_of(r), m=memory_share_of(r),
                                  readers=r['config']['reader_concurrency'], flushes=r['lsm_diagnostics']['measured_flushes']))
        out_fit = fit_line(calib)
        out_fit['mean_flushes'] = mean_of([p['flushes'] for p in calib])
        in_fit = fit_line(follow[arm])
        variants['out_of_sample']['fits'][arm] = out_fit
        variants['in_sample']['fits'][arm] = in_fit
        for p in follow[arm]:
            pred['out_of_sample'][p['tid']] = predict(p, out_fit)
            pred['in_sample'][p['tid']] = predict(p, in_fit)
            rest = [q for q in follow[arm] if q['cell'] != p['cell']]
            cv = fit_line(rest)
            pred['leave_one_rate_out'][p['tid']] = predict(p, cv)
        variants['leave_one_rate_out']['fits'][arm] = 'one fit per held-out rate; see per_cell'
        for cell in followup.F1:
            rows = [p for p in follow[arm] if p['cell'] == cell]
            for name in variants:
                variants[name]['per_cell'].setdefault(arm, {})[cell] = dict(
                    measured_mean_R=mean_of([p['R'] for p in rows]),
                    predicted_mean_R=mean_of([pred[name][p['tid']] for p in rows]),
                    mean_m=mean_of([p['m'] for p in rows]), mean_free=mean_of([p['free'] for p in rows]))
                c = variants[name]['per_cell'][arm][cell]
                c['predicted_over_measured'] = c['predicted_mean_R'] / c['measured_mean_R']
    for name in variants:
        variants[name]['slope'] = slope_for(groups, records, pred[name])
    # cells outside F1 (F2: 1 MiB memtable; F3: fsync off) predicted with the same fits, as a further check
    for name in ('out_of_sample', 'in_sample'):
        variants[name]['other_follow_up_cells'] = {}
        for arm in followup.ARMS:
            variants[name]['other_follow_up_cells'][arm] = {}
            for cell in (followup.F2, followup.F3):
                rows = follow_points(specs, records, paths, (cell,), arm)
                fit = variants[name]['fits'][arm]
                variants[name]['other_follow_up_cells'][arm][cell] = dict(
                    measured_mean_R=mean_of([p['R'] for p in rows]),
                    predicted_mean_R=mean_of([predict(p, fit) for p in rows]),
                    mean_m=mean_of([p['m'] for p in rows]), mean_free=mean_of([p['free'] for p in rows]))
                c = variants[name]['other_follow_up_cells'][arm][cell]
                c['predicted_over_measured'] = c['predicted_mean_R'] / c['measured_mean_R']
    # read-only cost for SSTable reads, and the memory-hit cost implied by F3, as a consistency check
    tc = X / 'tablecount'
    tc_paths = latest_paths(tc)
    check = {}
    for arm in followup.ARMS:
        ro = []
        for tid, path in sorted(tc_paths.items()):
            if tid.startswith('T1_n004_r16_w0_') and tid.endswith('_' + arm):
                r = read_json(path)['result']
                require(r['lsm_diagnostics']['measured_memtable_point_reads'] == 0, 'read-only cell resolved reads in memory')
                ro.append(16 / r['throughput']['read_ops_per_sec'] * 1e6)
        c_sst = mean_of(ro)
        f3 = mean_of([p['readers'] * p['free'] / p['R'] * 1e6 for p in mixes[arm]])
        m3 = mean_of([p['m'] for p in mixes[arm]])
        check[arm] = dict(readonly_cost_us=c_sst, readonly_trials=len(ro), f3_cost_us=f3, f3_mean_m=m3,
                          implied_c_mem_us=(f3 - (1 - m3) * c_sst) / m3)
    out['readonly_plus_f3_check'] = check
    out['variants'] = variants
    out['source_split_recorded'] = False
    return out


# ------------------------------------------------------------------ task 5
def holm_adjust(items, margin):
    """items: name -> dict(n, mean_log, sd_log); returns Holm-adjusted TOST p per name."""
    raw = {k: tost_p(v['mean_log'], v['sd_log'], v['n'], margin) for k, v in items.items()}
    return raw, base.holm(raw)


def classify(v, adjusted, margin):
    lo, hi = ci90(v['mean_log'], v['sd_log'], v['n'])
    if adjusted < .05:
        return 'equivalent'
    return 'not_equivalent' if (hi < -margin or lo > margin) else 'inconclusive'


def collect_equivalence():
    """family key -> list of dict(name, group, n, mean_log, sd_log, stored_class, stored_holm)."""
    load = lambda p: read_json(X / p)
    fams = {}

    def add(key, group, name, v):
        fams.setdefault(key, []).append(dict(
            name=name, group=group, n=v['n'], mean_log=v['mean_log'], sd_log=v['sd_log'],
            stored_class=v['classification'], stored_holm=v.get('p_holm', v.get('holm_p'))))
    h2 = load('analysis/x_readcost_results.json')['H2']
    for m, key, group in (('W', 'H2-W', 'H2 writes'), ('R', 'H2-R', 'H2 reads'),
                          ('publication_lock_wait_p99', 'H2-wait', 'H2 publication waits')):
        for c, v in sorted(h2[m].items()):
            add(key, group, c, v)
    for c, cs in sorted(load('analysis_compaction/x_compaction_results.json')['cells'].items()):
        for m in ('W', 'R'):
            v = cs['equivalence'][m]
            add(v['family'], 'H-C primary (compaction on)' if v['primary'] else 'H-C secondary (compaction off)', f'{c}/{m}', v)
    for m, key in (('W', 'H-T2-W'), ('R', 'H-T2-R')):
        for c, v in sorted(load('analysis_tablecount/x_tablecount_results.json')['H_T2'][m].items()):
            free_writer = c.endswith('_w1')
            group = ('H-T2 writes (free writer)' if m == 'W' else
                     'H-T2 reads, free writer' if free_writer else 'H-T2 reads, read-only')
            add(key, group, c, v)
    paced_res = load('analysis_paced/x_paced_results.json')
    for hyp, key in (('H_P2', 'H-P2'), ('H_P3', 'H-P3')):
        for c, v in sorted(paced_res[hyp].items()):
            add(key, key, c, v)
    for m in ('R', 'W'):
        for c, v in sorted(paced_res['H_P4'][m].items()):
            add('H-P4_' + m, 'H-P4 ' + ('reads' if m == 'R' else 'writes'), c, v)
    sres = load('analysis_settled/x_settled_results.json')
    for c, v in sorted(sres['H_M2'].items()):
        add('H-M2', 'H-M2 (predicted not equivalent)', c, v)
    for c, v in sorted(sres['H_W'].items()):
        add('H-W', 'H-W (predicted not equivalent)', c, v)
    for m in ('W', 'R'):
        add('H-R', 'H-R', m, sres['H_R'][m])
    for c, v in sorted(load('analysis_followup/x_followup_results.json')['H_F3'].items()):
        add('H-F3', 'H-F3', c, v)
    return fams, sres


def task5():
    fams, sres = collect_equivalence()
    rows, family_check = [], {}
    for key, tests in sorted(fams.items()):
        items = {t['name']: t for t in tests}
        res = {}
        for label, margin in (('ten', M10), ('five', M05)):
            raw, adj = holm_adjust(items, margin)
            res[label] = {t['name']: dict(p_raw=raw[t['name']], p_holm=adj[t['name']],
                                          cls=classify(t, adj[t['name']], margin)) for t in tests}
        # the stored +-10% results must be reproduced exactly
        for t in tests:
            got = res['ten'][t['name']]
            require(got['cls'] == t['stored_class'] and abs(got['p_holm'] - t['stored_holm']) < 1e-9,
                    f'stored result not reproduced: {key} {t["name"]}')
        family_check[key] = len(tests)
        for t in tests:
            rows.append(dict(family=key, group=t['group'], name=t['name'], n=t['n'], mean_log=t['mean_log'],
                             sd_log=t['sd_log'], cls_ten=res['ten'][t['name']]['cls'],
                             cls_five=res['five'][t['name']]['cls'],
                             holm_ten=res['ten'][t['name']]['p_holm'], holm_five=res['five'][t['name']]['p_holm']))
    groups = {}
    for r in rows:
        g = groups.setdefault(r['group'], dict(ten={}, five={}, tests=0, changed=[], ci_inside_ten=0, ci_inside_five=0))
        g['tests'] += 1
        lo, hi = ci90(r['mean_log'], r['sd_log'], r['n'])
        g['ci_inside_ten'] += -M10 < lo and hi < M10
        g['ci_inside_five'] += -M05 < lo and hi < M05
        for label in ('ten', 'five'):
            c = r['cls_' + label]
            g[label][c] = g[label].get(c, 0) + 1
        if r['cls_ten'] != r['cls_five']:
            g['changed'].append(f"{r['name']}: {r['cls_ten']} -> {r['cls_five']}")
    # zero-delay median-response check: unadjusted 90% CI inside the margin
    zero = {}
    for mode in ('closed', 'open'):
        s = sres['cells'][f'S1_d0000_f20_{mode}']['ratios']['write_response_p50']['A/AMIN']
        lo, hi = ci90(s['mean_log'], s['sd_log'], s['n'])
        zero[mode] = dict(ratio=math.exp(s['mean_log']), ci90=[math.exp(lo), math.exp(hi)],
                          inside_ten=-M10 < lo and hi < M10, inside_five=-M05 < lo and hi < M05)
    # R-check sentinels (settled JSON key H_C): W and R use the equivalence margin; tails use ln 1.5 and are unchanged
    sentinel = dict(ten={}, five={}, items=[])
    for v in sres['H_C']:
        c = v['comparison']
        lo, hi = c['t_ci_log']
        recomputed = float(stats.t.ppf(.95, c['df']))
        require(abs((hi - lo) / 2 - recomputed * c['standard_error']) < 1e-9, 'sentinel CI not reproduced')
        for label, wr_margin in (('ten', M10), ('five', M05)):
            margin = wr_margin if v['metric'] in ('W', 'R') else math.log(1.5)
            cls = settled.ci_class([lo, hi], margin)
            name = {'equivalent': 'unchanged', 'not_equivalent': 'changed', 'inconclusive': 'inconclusive'}[cls]
            sentinel[label][name] = sentinel[label].get(name, 0) + 1
            if label == 'ten':
                require(name == c['classification'], 'sentinel class not reproduced')
        sentinel['items'].append(dict(cell=v['cell'], metric=v['metric'], pair=v['pair'], ten=c['classification'],
                                      five=settled.ci_class([lo, hi], M05 if v['metric'] in ('W', 'R') else math.log(1.5))))
    # unadjusted 90% CI containment for H2, the paper's existing tighter-margin check
    sens = {}
    for key in ('H2-W', 'H2-R'):
        inside = 0
        for t in fams[key]:
            lo, hi = ci90(t['mean_log'], t['sd_log'], t['n'])
            inside += math.exp(lo) >= .95 and math.exp(hi) <= 1 / .95
        sens[key] = dict(inside=inside, of=len(fams[key]))
    facts = (ROOT / 'paper/generated/facts.tex').read_text(encoding='utf-8')
    for key, macro in (('H2-W', 'SensitivityW'), ('H2-R', 'SensitivityR')):
        stored = int(re.search(r'\\newcommand\{\\' + macro + r'\}\{(\d+)\}', facts).group(1))
        sens[key]['paper_macro'] = stored
        sens[key]['agrees'] = stored == sens[key]['inside']
    return dict(rows=rows, groups=groups, zero_delay_median=zero, sentinel=sentinel,
                h2_unadjusted_ci_containment=sens, family_sizes=family_check,
                margins=dict(ten=M10, five=M05),
                method='Holm-adjusted TOST (paired log-t, 90% CI), alpha .05, family = the stored family; not_equivalent when the 90% CI lies wholly beyond the margin')


# ------------------------------------------------------------------ task 7
def ledger_counts(folder):
    path = folder / 'ledger.jsonl'
    out = dict(started=0, finished_success=0, finished_other=0)
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            e = json.loads(line)
            if e['event'] == 'STARTED':
                out['started'] += 1
            elif e['status'] == 'SUCCESS':
                out['finished_success'] += 1
            else:
                out['finished_other'] += 1
    return out


def trial_files(folder):
    return len([p for p in (folder / 'trials').glob('*.json')]) if (folder / 'trials').exists() else 0


def task7():
    retained = {name: len(latest_paths(X / name)) for name in
                ('campaign', 'intervention', 'compaction', 'tablecount', 'paced', 'settled', 'followup')}
    for name in retained:
        led = ledger_counts(X / name)
        require(led['started'] == led['finished_success'] == retained[name] == trial_files(X / name),
                f'{name}: retained trials are not one clean attempt each')
    smoke_dirs = {'campaign': ['smoke_20261030'], 'intervention': ['intervention_smoke'],
                  'compaction': ['compaction_smoke', 'compaction_smoke_on'], 'tablecount': ['tablecount_smoke'],
                  'paced': ['paced_smoke'], 'settled': ['settled_smoke'], 'followup': ['followup_smoke']}
    smoke = {}
    for name, dirs in smoke_dirs.items():
        smoke[name] = sum(trial_files(X / d) for d in dirs)
        for d in dirs:
            led = ledger_counts(X / d)
            if (X / d / 'ledger.jsonl').exists():
                require(led['started'] == trial_files(X / d) == led['finished_success'], f'{d}: smoke ledger mismatch')
    aborted_follow = ledger_counts(X / 'followup_aborted1')
    memtable = dict(smoke=trial_files(X / 'memtable_smoke'), smoke_ledger=ledger_counts(X / 'memtable_smoke'),
                    aborted=ledger_counts(X / 'memtable_aborted1'), aborted_trial_files=trial_files(X / 'memtable_aborted1'))
    calibration = len(list((X / 'stall_diag/pause').glob('C_*.json')))
    diagnostics = dict(
        stall_runs=len(list((X / 'stall_diag/runs').glob('D_*.json'))),
        stall_long_bare=len(list((X / 'stall_diag/long').glob('L_bare_*.json'))),
        stall_long_engine=len([p for p in (X / 'stall_diag/long').glob('L_engine_*.json') if '.spec.' not in p.name]),
        settle_pairs=len(list((X / 'stall_diag/settle').glob('S_*.json'))),
        settle_bare_delete_probe=len(list((X / 'stall_diag/settle').glob('B_*.json'))),
        fsync_checks_engine=len([json.loads(l) for l in (X / 'fsync_checks/progress.jsonl').read_text(encoding='utf-8').splitlines()
                                 if json.loads(l)['part'] == 'engine']),
        fsync_checks_bare=len([json.loads(l) for l in (X / 'fsync_checks/progress.jsonl').read_text(encoding='utf-8').splitlines()
                               if json.loads(l)['part'] == 'bare']),
        fsync_probe_runs=len(re.findall(r'^rate \d+ run \d+:', (X / 'fsync_probe.txt').read_text(encoding='utf-8'), re.M)))
    counted = dict(
        retained=retained, retained_total=sum(retained.values()),
        smoke=smoke, smoke_total=sum(smoke.values()),
        aborted_followup=dict(started=aborted_follow['started'], finished_success=aborted_follow['finished_success'],
                              finished_other=aborted_follow['finished_other']),
        calibration_pause=calibration, memtable_not_paper=memtable, diagnostics_not_campaign=diagnostics)
    counted['verified_from_records_total'] = (counted['smoke_total'] + aborted_follow['started'] + calibration)
    # statements that no record in the repository can confirm
    counted['appendix_only'] = dict(
        first_campaign_aborted_start_finished=38, first_campaign_aborted_start_started=39,
        source='research/experiments/phase_i7/X_READCOST/README.md says 38 of 519 finished SUCCESS and trial 39 was interrupted; partial output was deleted')
    counted['total_discarded_started'] = counted['verified_from_records_total'] + 39
    counted['total_discarded_finished'] = (counted['smoke_total'] + aborted_follow['finished_success'] + calibration + 38)
    return counted


# ------------------------------------------------------------------ macros
def macros_for(t1, t2, t3, t4, t5, t7):
    m = {}
    for scope, tag in (('mixed', 'Mixed'), ('all_eleven', 'All')):
        for arm in ARMS3:
            v = t1['by_design'][scope][arm]
            for key, word in (('cell_mean_min', 'CellMeanMin'), ('cell_mean_max', 'CellMeanMax'),
                              ('trial_min', 'TrialMin'), ('trial_max', 'TrialMax')):
                m[f'ReQ{tag}{NAME[arm]}{word}'] = num(v[key])
        v = t1['by_design'][scope]['all_designs']
        for key, word in (('cell_mean_min', 'CellMeanMin'), ('cell_mean_max', 'CellMeanMax'),
                          ('trial_min', 'TrialMin'), ('trial_max', 'TrialMax')):
            m[f'ReQ{tag}Every{word}'] = num(v[key])
    for cell in MIXED:
        r, d = int(cell[4:6]), cell.split('_')[2]
        row = t2['cells'][cell]
        m[f'ReReadRatio{RWORD[r]}{WORD[d]}'] = ratio_text(row['R']['point'], row['R']['ci95'])
        m[f'ReWriteRatio{RWORD[r]}{WORD[d]}'] = ratio_text(row['W']['point'], row['W']['ci95'])
    for r in (4, 16):
        peak = t2['peak'][str(r)]
        m[f'ReReadPeakDose{RWORD[r]}'] = str(peak['dose_us'])
        m[f'ReReadPeakPoint{RWORD[r]}'] = num(peak['point'])
        ov = t2['overlap'][str(r)]
        m[f'ReOverlapTwentyZero{RWORD[r]}'] = 'yes' if ov['twenty_vs_zero'] else 'no'
        m[f'ReOverlapTwentyTwoHundred{RWORD[r]}'] = 'yes' if ov['twenty_vs_two_hundred'] else 'no'
    rows = []
    for cell in MIXED:
        r, d = int(cell[4:6]), cell.split('_')[2]
        a, lz = t3['cells'][cell]['A'], t3['cells'][cell]['AMIN']
        rows.append(' & '.join([str(r), str(DOSE_US[d]),
                                num(a['hold_us'], 1), num(lz['hold_us'], 1),
                                num(a['first_wait_ms'], 3), num(lz['first_wait_ms'], 3),
                                num(a['cycle_ms'], 3), num(lz['cycle_ms'], 3)]) + r' \\')
    m['TblReWriterSideRows'] = '%\n' + '\n'.join(rows) + '\n'
    rows = []
    for mode in ('closed', 'open'):
        for d in (0, 200, 2000):
            c = t3['supplement'][f'S1_d{d:04d}_f20_{mode}']
            rows.append(' & '.join([mode, str(d), num(c['A']['validate'], 3), num(c['AMIN']['validate'], 3),
                                    num(c['A']['hold_per_commit_ms'], 3),
                                    num(c['AMIN']['hold_per_commit_ms'], 3)]) + r' \\')
    m['TblReValidateRows'] = '%\n' + '\n'.join(rows) + '\n'
    for variant, tag in (('out_of_sample', 'Out'), ('in_sample', 'In'), ('leave_one_rate_out', 'Cv')):
        for arm in followup.ARMS:
            s = t4['variants'][variant]['slope'][arm]
            m[f'ReModel{tag}Slope{NAME[arm]}'] = ratio_text(s['mean'], s['t_ci'])
            if variant != 'leave_one_rate_out':
                fit = t4['variants'][variant]['fits'][arm]
                m[f'ReModel{tag}CSst{NAME[arm]}'] = num(fit['c_sst'], 1)
                m[f'ReModel{tag}CMem{NAME[arm]}'] = num(fit['c_mem'], 1)
    for arm in followup.ARMS:
        s = t4['measured'][arm]
        m[f'ReModelMeasuredSlope{NAME[arm]}'] = ratio_text(s['mean'], s['t_ci'])
    for group, g in sorted(t5['groups'].items()):
        tag = GROUP_TAG[group]
        for label, word in (('ten', 'Ten'), ('five', 'Five')):
            for cls, cword in (('equivalent', 'Equiv'), ('inconclusive', 'Incon'), ('not_equivalent', 'NotEq')):
                m[f'ReEq{tag}{word}{cword}'] = str(g[label].get(cls, 0))
            m[f'ReEq{tag}{word}CiInside'] = str(g['ci_inside_' + label])
    for key, tag in (('H2-W', 'W'), ('H2-R', 'R')):
        s = t5['h2_unadjusted_ci_containment'][key]
        m[f'ReSensitivity{tag}'] = str(s['inside'])
    m['ReDiscardSmokeTotal'] = str(t7['smoke_total'])
    m['ReDiscardFollowAbortedStarted'] = str(t7['aborted_followup']['started'])
    m['ReDiscardCalibration'] = str(t7['calibration_pause'])
    m['ReDiscardTotalStarted'] = str(t7['total_discarded_started'])
    m['ReDiscardTotalFinished'] = str(t7['total_discarded_finished'])
    m['ReRetainedTotal'] = str(t7['retained_total'])
    return m


def write_outputs(macros, results, tex_path, json_path):
    lines = ['% Generated by x_paper_reanalysis.py; do not edit.']
    for name in sorted(macros):
        require(re.fullmatch(r'(Tbl)?Re[A-Za-z]+', name), 'macro name must be letters only: ' + name)
        value = macros[name]
        if name.startswith('Tbl'):
            lines.append('\\gdef\\' + name + '{' + value + '}%')
        else:
            lines.append('\\newcommand{\\' + name + '}{' + value + '}')
    tex_path.parent.mkdir(parents=True, exist_ok=True)
    tex_path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(results, sort_keys=True, indent=2, allow_nan=False) + '\n',
                         encoding='utf-8', newline='\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tex-out', type=Path, default=ROOT / 'paper/generated/reanalysis.tex')
    parser.add_argument('--json-out', type=Path, default=X / 'analysis_reanalysis/x_paper_reanalysis.json')
    args = parser.parse_args()
    root, specs, groups, records, _meta = first_campaign()
    stored = read_json(X / 'analysis/x_readcost_results.json')
    mechanism = read_json(X / 'analysis/mechanism.json')
    t1 = task1(specs, records, mechanism)
    t2 = task2(groups, records, stored)
    t3 = task3(root, specs, groups, records)
    f_specs, f_groups, f_records, _ = followup.load_campaign(X / 'followup')
    t4 = task4(f_specs, f_groups, f_records)
    t5 = task5()
    t7 = task7()
    results = dict(task1=t1, task2=t2, task3=t3, task4=t4, task5=t5, task7=t7)
    write_outputs(macros_for(t1, t2, t3, t4, t5, t7), results, args.tex_out, args.json_out)


if __name__ == '__main__':
    main()
