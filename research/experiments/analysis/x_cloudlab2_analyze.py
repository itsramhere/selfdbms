#!/usr/bin/env python3
"""Second CloudLab session, campaigns F and H: preregistered analysis; reads artifacts, never launches trials.

Status: written with X_CLOUDLAB2_PREREGISTRATION.md, frozen with it before any
campaign F or H data exists. Criteria do not change; any departure is a logged
deviation.

F, X-clmemhold-v1: X-memtable-v1's Snapshot cell at 183 and 732 writes/s, on read
keys (same) and never-read keys (shadow), with WAL sync off and a commit hold
delay adding 0, .15, .30 and .45 of the write period to the writer's hold, plus
WAL-sync-on cells. Artifact, ledger and provenance checks are X-memtable-v1's,
run on a private copy of that module with this campaign's plan validator.

H, X-clident-v1: traced CoarseLock (A) and Lease (AMIN) under Go's RWMutex and
the experimental phase-fair lock. Artifact, ledger, provenance and trace hash
checks are the frozen CloudLab analysis's (x_cloudlab_analyze); this module adds
the identity measures of Section 6 of the preregistration.
"""
import argparse
import bisect
import csv
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def _sibling(name):
    spec = importlib.util.spec_from_file_location(name+'_cl2', HERE/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cl = _sibling('x_cloudlab_analyze')
mt = _sibling('x_memtable_analyze')   # private copy: its plan validator is replaced below
common, qm, base, locks = cl.common, cl.qm, cl.base, cl.locks
require, load_json, ARMS = cl.require, cl.load_json, cl.ARMS

# ---------------------------------------------------------------------------
# F: X-clmemhold-v1
# ---------------------------------------------------------------------------

F_SEED, F_SETTLE_MS, F_ROUNDS = 20261216, 20000, 10
F_RATES, F_DOMAINS = (183, 732), ('same', 'shadow')
# Mirror of harness2.memholdDelays: delay = added hold share / rate.
F_DELAYS = {183: (0, 820, 1640, 2459), 732: (0, 205, 410, 615)}
F_ADDED_SHARE = (0, .15, .30, .45)
F_SLOPE_BAND = (.80, 1.25)
F_MIN_ADDED_HOLD = .35   # H-X(b): measured hold at the largest delay minus at d=0, cell means
F_CELLS = [c for w in F_RATES for d in F_DOMAINS
           for c in [f'MH_w{w:04d}_{d}_d{x:04d}' for x in F_DELAYS[w]]+[f'MH_w{w:04d}_{d}_sync']]


def f_cell(rate, domain, delay=None):
    return f'MH_w{rate:04d}_{domain}_sync' if delay is None else f'MH_w{rate:04d}_{domain}_d{delay:04d}'


def f_factors(cell):
    require(cell in F_CELLS, f'unknown cell {cell}')
    _, rate, domain, tail = cell.split('_')
    return int(rate[1:]), domain, None if tail == 'sync' else int(tail[1:])


def f_nominal(cell):
    rate, domain, delay = f_factors(cell)
    out = dict(mt.nominal(mt.cell(rate, domain, 'on' if delay is None else 'off')))
    if delay:
        out['commit_hold_delay_us'] = delay
    return out


def f_check_spec(actual, expected, context):
    mt_check_spec(actual, expected, context)
    require(actual.get('commit_hold_delay_us', 0) == expected.get('commit_hold_delay_us', 0),
            f'unplanned treatment {context}: commit_hold_delay_us')


mt_check_spec = mt.check_spec


def f_validate_plan(plan):
    require(plan['campaign_id'] == 'X-clmemhold-v1', 'wrong campaign_id')
    require(type(plan['master_seed']) is int and 0 <= plan['master_seed'] < 2**64, 'invalid master seed')
    require(type(plan['settle_ms']) is int and plan['settle_ms'] == F_SETTLE_MS, 'invalid settle_ms')
    require([c['id'] for c in plan['cells']] == F_CELLS, 'invalid cells/order')
    for c in plan['cells']:
        require(c['spec']['cell'] == c['id'] and c['spec'].get('arm') == 'B', 'cell spec identity mismatch')
        f_check_spec(c['spec'], f_nominal(c['id']), c['id'])
    n = len(F_CELLS)
    require(len(plan['trials']) == n*F_ROUNDS, f'plan must contain {n*F_ROUNDS} trials')
    specs, groups = {}, {}
    for index, s in enumerate(plan['trials']):
        c, k, tid = s['cell'], s['triplet'], s['trial_id']
        require(c in F_CELLS and type(k) is int and 1 <= k <= F_ROUNDS and s['arm'] == 'B', 'invalid run')
        require(tid == f'{c}_t{k:02d}_B' and tid not in specs, 'invalid/duplicate run')
        f_check_spec(s, f_nominal(c), tid)
        h = hashlib.sha256(f"{plan['master_seed']}|{c}|{k}".encode()).digest()
        require(type(s['seed']) is int and s['seed'] == int.from_bytes(h[:8], 'big', signed=True), 'incorrect paired seed')
        require(s['runlist_position'] == index+1 and s['order_position'] == 1 and k == index//n+1,
                'invalid round/runlist/order position')
        specs[tid], groups[c, k] = s, {'B': tid}
    require(len(groups) == n*F_ROUNDS, 'missing cell-round units')
    # Go's PRNG permutation is checked directly in the driver unit test.
    return specs, groups


# The private module's loader calls these names at run time.
mt.validate_plan, mt.check_spec, mt.SEED = f_validate_plan, f_check_spec, F_SEED


def _rec(records, cell, k):
    return records.get(f'{cell}_t{k:02d}_B')


def _log_capacity(v):
    if v is None or v['R'] is None or v['R'] <= 0 or v['free_share'] <= 0:
        return None
    return math.log(v['R']/v['free_share'])


def f_capacity_log(records, rate, domain, k):
    """Round k's log capacity: mean over the four delay cells of log(R/free)."""
    logs = [_log_capacity(_rec(records, f_cell(rate, domain, d), k)) for d in F_DELAYS[rate]]
    return None if None in logs else sum(logs)/len(logs)


def _unit(values_by_round):
    rounds = [k for k in range(1, F_ROUNDS+1) if values_by_round.get(k) is not None]
    return dict(values=[values_by_round[k] for k in rounds], rounds=rounds,
                excluded_rounds=[k for k in range(1, F_ROUNDS+1) if values_by_round.get(k) is None])


def f_slopes(records):
    """H-F1: per round, OLS slope of log R on log free share over the four delay cells."""
    out = {}
    for w in F_RATES:
        for d in F_DOMAINS:
            by_round = {}
            for k in range(1, F_ROUNDS+1):
                rows = [_rec(records, f_cell(w, d, x), k) for x in F_DELAYS[w]]
                by_round[k] = mt.ols(rows) if None not in rows else None
            unit = _unit(by_round)
            stat = mt.arithmetic(unit['values'], .90)
            ci = stat['t_ci']
            out[f'w{w:04d}_{d}'] = dict(stat, rounds=unit['rounds'], excluded_rounds=unit['excluded_rounds'],
                                        band=list(F_SLOPE_BAND),
                                        supported=None if ci is None else F_SLOPE_BAND[0] <= ci[0] and ci[1] <= F_SLOPE_BAND[1])
    return dict(combinations=out, supported=mt.supported_all(v['supported'] for v in out.values()),
                criterion='90% t CI of the mean per-round slope inside [0.80, 1.25] in all four rate-domain combinations')


def f_rate_effects(records):
    """Per round log(C732/C183) for each domain; C from the four delay cells."""
    effects = {}
    for d in F_DOMAINS:
        by_round = {}
        for k in range(1, F_ROUNDS+1):
            hi, lo = f_capacity_log(records, 732, d, k), f_capacity_log(records, 183, d, k)
            by_round[k] = None if hi is None or lo is None else hi-lo
        effects[d] = by_round
    return effects


def f_rate_tests(records):
    effects = f_rate_effects(records)
    # H-F2: no rate effect on capacity on never-read keys (equivalence).
    hf2 = mt.ratio(_unit(effects['shadow']), True)
    common.paced.adjust_family({'shadow': hf2}, 'H-F2 (1)')
    hf2['supported'] = None if hf2['p_tost'] is None else hf2['classification'] == 'equivalent'
    hf2['definition'] = 'log(C732/C183), shadow; C = exp(mean over the four delay cells of log(R/free))'
    # H-F3: the rate effect on read keys exceeds that on never-read keys.
    inter = {k: effects['same'][k]-effects['shadow'][k] for k in range(1, F_ROUNDS+1)
             if effects['same'].get(k) is not None and effects['shadow'].get(k) is not None}
    unit = _unit(inter)
    stat = mt.arithmetic(unit['values'], .90)
    ci = stat['t_ci']
    hf3 = dict(stat, rounds=unit['rounds'], excluded_rounds=unit['excluded_rounds'],
               ratio_of_ratios=None if stat['mean'] is None else math.exp(stat['mean']),
               supported=None if ci is None else ci[0] > 0,
               criterion='90% t CI of mean per-round log((C732/C183)same / (C732/C183)shadow) wholly above 0')
    same = mt.ratio(_unit(effects['same']))
    return hf2, hf3, dict(same=same, shadow_values=effects['shadow'])


def f_sync_tests(records):
    """H-F4: sync-on reads equal capacity times free share, capacity from the delay cells."""
    fam, alt = {}, {}
    for w in F_RATES:
        for d in F_DOMAINS:
            q, nothing = {}, {}
            for k in range(1, F_ROUNDS+1):
                cap, on, d0 = f_capacity_log(records, w, d, k), _rec(records, f_cell(w, d), k), _rec(records, f_cell(w, d, 0), k)
                ok = on is not None and on['R'] is not None and on['R'] > 0 and on['free_share'] > 0
                q[k] = math.log(on['R'])-cap-math.log(on['free_share']) if ok and cap is not None else None
                nothing[k] = (math.log(on['R'])-math.log(d0['R']) if ok and d0 is not None and d0['R'] is not None
                              and d0['R'] > 0 else None)
            key = f'w{w:04d}_{d}'
            fam[key] = mt.ratio(_unit(q), True)
            alt[key] = dict(mt.ratio(_unit(nothing), True),
                            role='rival "sync costs reads nothing": R_sync/R_d0000; descriptive, no verdict')
    common.paced.adjust_family(fam, 'H-F4 (4)')
    for v in fam.values():
        v['supported'] = None if v['p_tost'] is None else v['classification'] == 'equivalent'
    return dict(combinations=fam, supported=mt.supported_all(v['supported'] for v in fam.values())), alt


def f_manipulation(cells, records):
    violations = [dict(trial_id=tid, flushes=v['flushes']) for tid, v in sorted(records.items()) if v['flushes'] > 0]
    rising, added = {}, {}
    for w in F_RATES:
        for d in F_DOMAINS:
            means = [cells[f_cell(w, d, x)]['metrics']['hold_share']['mean'] for x in F_DELAYS[w]]
            key = f'w{w:04d}_{d}'
            rising[key] = dict(means=means, supported=None if None in means else all(a < b for a, b in zip(means, means[1:])))
            added[key] = dict(value=None if None in means else means[-1]-means[0], minimum=F_MIN_ADDED_HOLD,
                              supported=None if None in means else means[-1]-means[0] >= F_MIN_ADDED_HOLD)
    shadow = {c: dict(mean=cells[c]['metrics']['memtable_share']['mean']) for c in F_CELLS if f_factors(c)[1] == 'shadow'}
    for v in shadow.values():
        v['supported'] = None if v['mean'] is None else v['mean'] < .001
    lo, hi = (cells[f_cell(w, 'same', 0)]['metrics']['memtable_share']['mean'] for w in F_RATES)
    same = dict(mean_183=lo, mean_732=hi, supported=None if None in (lo, hi) else hi > lo)
    manipulation = mt.supported_all([v['supported'] for v in rising.values()]+[v['supported'] for v in added.values()]
                                    + [v['supported'] for v in shadow.values()]+[same['supported']])
    no_flush = not violations if records else None
    return dict(no_measured_flushes=no_flush, flush_violations=violations, hold_rises_with_delay=rising,
                added_hold_at_largest_delay=added, shadow_memtable_share=shadow, same_memtable_share_rises=same,
                manipulation_supported=manipulation, supported=mt.supported_all((no_flush, manipulation)))


def analyze_memhold(root, allow_partial=False):
    specs, groups, records, out = mt.load_campaign(root, allow_partial)
    cells = {}
    metrics = ('R', 'W', 'hold_share', 'free_share', 'memtable_share', 'flushes', 'hold_per_commit_ns',
               'largest_fsync_ns')
    for c in F_CELLS:
        rounds = [k for k in range(1, F_ROUNDS+1) if _rec(records, c, k) is not None]
        values = [_rec(records, c, k) for k in rounds]
        cells[c] = dict(nominal=f_nominal(c), rounds=rounds,
                        metrics={m: mt.arithmetic([v[m] for v in values]) for m in metrics},
                        capacity=mt.arithmetic([None if _log_capacity(v) is None else math.exp(_log_capacity(v)) for v in values]),
                        hold_phases_ns={p: mt.arithmetic([v['hold_phases_ns'][p] if v['commit_count'] else None for v in values])
                                        for p in ('validate', 'wal_write', 'wal_sync', 'apply')})
    hx = f_manipulation(cells, records)
    hf1 = f_slopes(records)
    hf2, hf3, rate_context = f_rate_tests(records)
    hf4, rival = f_sync_tests(records)
    for v in (hf1, hf2, hf3, hf4):
        v['interpretable'] = hx['manipulation_supported']
    out.update(campaign='X-clmemhold-v1', cells=cells, H_F1=hf1, H_F2=hf2, H_F3=hf3, H_F4=hf4, H_X=hx,
               rate_effect_context=rate_context, sync_rival=rival,
               paper_claims=dict(
                   reads_scale_with_free_share_at_fixed_rate=mt.supported_all((hf1['supported'], hx['supported'])),
                   memtable_explanation=mt.supported_all((hf2['supported'], hf3['supported'], hx['supported'])),
                   sync_costs_reads_only_through_its_hold=mt.supported_all((hf4['supported'], hx['supported']))),
               trials={tid: dict(cell=specs[tid]['cell'], round=specs[tid]['triplet'], arm='B',
                                 **{k: v for k, v in r.items() if k != 'hold_phase_means_ns'})
                       for tid, r in sorted(records.items())},
               notes=[
                   'Artifact, ledger, attempt and provenance rules are X-memtable-v1\'s (private module copy, plan validator replaced).',
                   'Hold and free share as in X-memtable-v1; the commit hold delay lies in the apply phase.',
                   'C per rate, domain and round = exp(mean of log(R/free) over the four delay cells); a missing delay cell drops that round from every test using C.',
                   'H-F1 per-round OLS slopes, 90% t CI in [0.80, 1.25], all four combinations.',
                   'H-F2 X-paced TOST (margin and classes of x_readcost_analyze) on log(C732/C183), shadow.',
                   'H-F3 90% t CI of the paired interaction wholly above 0.',
                   'H-F4 X-paced TOST on log Q, Q = R_sync/(C*free_sync), one Holm family of four.',
                   'H-X failure suspends interpretation of H-F1 to H-F4; raw decisions remain visible.',
                   'The rival R_sync/R_d0000 is reported only; it can be told apart from H-F4 only where free_sync and free_d0000 differ by more than the margin.'])
    return out


# ---------------------------------------------------------------------------
# H: X-clident-v1
# ---------------------------------------------------------------------------

H_BAND = (.90, 1.10)
# H-I4 point criteria on cell means (go, arm A). Under the rival that repeats are
# unrelated to the previous read, repeat_prev_short_share would sit near short_share
# (about 0.3 in campaign B).
H_SIGNATURE_MIN = dict(repeat_pending_share=.90, repeat_prev_short_share=.80)
H_CONFIRMATORY_DELAYS = (20, 200)


class IdentDesign(cl.CloudlabDesign):
    def nominal(self, cell):
        require(cell in self.cells, f'unknown cell {cell}')
        _, r, d, policy = cell.split('_')
        out = dict(cl.DEFAULTS, block='X1', workload_id='X-cloudlab', reader_concurrency=int(r[1:]),
                   writer_concurrency=1, read_path='block', memtable_threshold_bytes=1 << 20,
                   measurement_duration_ms=self.window_ms, warmup_duration_ms=self.warmup_ms,
                   cooldown_duration_ms=200, keyspace_cardinality=10000, initial_sstable_count=4,
                   initial_keys_per_sstable=2500, expected_reader_set_size=4, target_read_hit_ratio=.95,
                   read_distribution='uniform', wal_sync=True, instrument_sync=True, inline_flush_check=False,
                   write_key_domain='', reader_delay_us=int(d[1:]), writer_validation_delay_us=0,
                   phase_stats=False, trace_phases=True, trace_ring=cl.TRACE_RING,
                   lock_policy='' if policy == 'go' else policy)
        return out

    def load(self, root, allow_partial=False):
        specs, groups, records, meta = super().load(root, allow_partial)
        attempts = {}
        for row in common.settled.ledger_rows(Path(root)):
            attempts[row['trial_id']] = max(attempts.get(row['trial_id'], 0), row['attempt'])
        for tid, value in records.items():
            path = Path(root)/'trials'/f'{tid}_a{attempts[tid]}.json'
            trace = load_json(path)['result']['phase_trace']
            m = ident_measures(path.with_name(trace['file']), specs[tid]['reader_concurrency'], bool(trace['overwritten']))
            # The frozen distinct measure and this module's must agree exactly.
            require(m['a_distinct'] == value['a_trace'], f'a_distinct disagrees with frozen a_trace {tid}')
            value.update(m)
        return specs, groups, records, meta


IDENT = IdentDesign('clident', 20261217, [f'CI_r{r:02d}_d{d:04d}' for r in (4, 16) for d in (0, 20, 200)],
                    ('go', 'phasefair'), 15, window_ms=5000, warmup_ms=1000)


def _ns(row, name):
    v = row[name]
    return int(v) if v != '' else None


def ident_measures(path, readers, wrapped=False):
    """Count, identity and repeat-signature measures from one phase trace.

    Windows and the wrapped-ring rule are x_q_model.trace_admission's. A read is in
    window i when acquisitions[i-1] < lock_acquired < acquisitions[i]. A repeat is a
    read whose same reader's previous in-span read lies in the same window; repeats
    number N - P. A read is short when it read no block (io_blocks empty or 0).
    A repeat is writer-pending when its lock_enter is at or after the lock_enter of
    the writer acquisition that closes its window.
    """
    acquisitions, reads, first = [], [], {}
    with gzip.open(path, 'rt', newline='') as f:
        for row in csv.DictReader(f):
            worker = (row['op'], int(row['worker']))
            stamps = [t for t in (_ns(row, 'lock_enter'), _ns(row, 'lock_acquired')) if t is not None]
            if stamps:
                first[worker] = min(first.get(worker, stamps[0]), *stamps)
            if row['op'] == 'w':
                for enter, name in (('lock_enter', 'lock_acquired'), ('flush_enter', 'flush_acquired')):
                    t = _ns(row, name)
                    if t is not None:
                        acquisitions.append((t, _ns(row, enter), name))
            else:
                t = _ns(row, 'lock_acquired')
                if t is not None:
                    reads.append((int(row['worker']), t, _ns(row, 'lock_enter'), (_ns(row, 'io_blocks') or 0) == 0))
    acquisitions.sort()
    if wrapped and first:
        start = max(first.values())
        acquisitions = [a for a in acquisitions if a[0] >= start]
    empty = dict(a_count=None, a_distinct=None, repeat_share=None, short_share=None, repeats=0,
                 repeat_prev_short_share=None, repeat_pending_share=None, windows=0, reads_in_span=0,
                 repeat_share_after_commit=None, repeat_share_after_flush=None)
    if len(acquisitions) < 2 or not reads:
        return empty
    times = [a[0] for a in acquisitions]
    lo, hi = times[0], times[-1]
    inside = sorted((w, t, e, short, bisect.bisect_left(times, t)) for w, t, e, short in reads if lo < t < hi)
    windows = len(acquisitions)-1
    if not inside:
        return dict(empty, a_count=0., a_distinct=0., windows=windows)
    distinct = {(w, i) for w, _, _, _, i in inside}
    repeats = prev_short = pending = 0
    by_kind = {'after_commit': [0, 0], 'after_flush': [0, 0]}   # [reads, repeats] by the acquisition opening the window
    for j, (w, t, e, short, i) in enumerate(inside):
        kind = 'after_commit' if acquisitions[i-1][2] == 'lock_acquired' else 'after_flush'
        by_kind[kind][0] += 1
        if j and inside[j-1][0] == w and inside[j-1][4] == i:
            repeats += 1
            by_kind[kind][1] += 1
            prev_short += inside[j-1][3]
            pending += e is not None and acquisitions[i][1] is not None and e >= acquisitions[i][1]
    n = len(inside)
    require(repeats == n-len(distinct), 'repeat count disagrees with N - P')
    return dict(a_count=n/(readers*windows), a_distinct=len(distinct)/(readers*windows), repeat_share=1-len(distinct)/n,
                short_share=sum(r[3] for r in inside)/n, repeats=repeats, windows=windows, reads_in_span=n,
                repeat_prev_short_share=prev_short/repeats if repeats else None,
                repeat_pending_share=pending/repeats if repeats else None,
                repeat_share_after_commit=by_kind['after_commit'][1]/by_kind['after_commit'][0] if by_kind['after_commit'][0] else None,
                repeat_share_after_flush=by_kind['after_flush'][1]/by_kind['after_flush'][0] if by_kind['after_flush'][0] else None)


def _band(complete, records, policy, arm, metric, low, high, seed):
    stat = common.arithmetic([records[g[policy, arm]][metric] for g in complete.values()], seed)
    return common.band(dict(stat, rounds=list(complete)), low, high)


def _increase(complete, records, metric, seed):
    """Paired per-round phasefair minus go, arm A; one-sided t test above 0."""
    rounds = [k for k, g in complete.items() if records[g['phasefair', 'A']][metric] is not None
              and records[g['go', 'A']][metric] is not None]
    values = [records[complete[k]['phasefair', 'A']][metric]-records[complete[k]['go', 'A']][metric] for k in rounds]
    stat = common.arithmetic(values, seed)
    sd = float(base.np.std(values, ddof=1)) if len(values) >= 2 else None
    stat.update(rounds=rounds, excluded_rounds=sorted(set(complete)-set(rounds)),
                p_raw=common.tail_p(stat['mean'], sd, stat['n'], 0, True),
                criterion='Holm-adjusted one-sided paired t p < .05 for phasefair minus go above 0')
    return stat


def _signature(complete, records, seed):
    out = {}
    for metric, minimum in H_SIGNATURE_MIN.items():
        stat = common.arithmetic([records[g['go', 'A']][metric] for g in complete.values()], seed)
        stat.update(minimum=minimum, supported=None if stat['mean'] is None or stat['undefined_n']
                    else stat['mean'] >= minimum)
        out[metric] = stat
    out['supported'] = mt.supported_all(v['supported'] for k, v in out.items() if k != 'supported')
    return out


def analyze_ident(root, allow_partial=False):
    design = IDENT
    specs, groups, records, out = design.load(root, allow_partial)
    hi1, hi2, hi3, hi4, d0, lease = {}, {}, {}, {}, {}, {}
    for entry in design.entries:
        complete = locks.complete_units(groups, records, entry)
        delay = int(entry.split('_d')[1])
        if delay in H_CONFIRMATORY_DELAYS:
            for policy in design.treatments:
                hi1[f'{entry}_{policy}'] = _band(complete, records, policy, 'A', 'a_count', *H_BAND, design.seed)
            hi2[entry] = _band(complete, records, 'phasefair', 'A', 'a_distinct', *H_BAND, design.seed)
            hi3[entry] = _increase(complete, records, 'a_distinct', design.seed)
            hi4[entry] = _signature(complete, records, design.seed)
        else:
            d0[entry] = {policy: dict(q=common.arithmetic([records[g[policy, 'A']]['q'] for g in complete.values()], design.seed),
                                      a_count=common.arithmetic([records[g[policy, 'A']]['a_count'] for g in complete.values()], design.seed),
                                      a_distinct=common.arithmetic([records[g[policy, 'A']]['a_distinct'] for g in complete.values()], design.seed))
                         for policy in design.treatments}
            d0[entry]['q_band_phasefair'] = cl.q_band(complete, records, 'phasefair', 'A', *cl.Q_BANDS['second'], design.seed)
        for policy in design.treatments:
            for arm in ARMS:
                rows = [records[g[policy, arm]] for g in complete.values()]
                lease[f'{entry}_{policy}_{arm}'] = {m: common.arithmetic([r[m] for r in rows], design.seed) for m in
                                                    ('q', 'R', 'W', 'a_count', 'a_distinct', 'repeat_share', 'short_share',
                                                     'repeat_prev_short_share', 'repeat_pending_share',
                                                     'repeat_share_after_commit', 'repeat_share_after_flush')}
    families = dict(H_I1=(hi1, 'band'), H_I2=(hi2, 'band'), H_I3=(hi3, 'holm'))
    for name, (family, kind) in families.items():
        cl.holm_family(family, name)
        out[name] = common.prediction(family, out['partial'])
        out[name]['kind'] = kind
    for v in hi4.values():
        v['verdict'] = 'supported' if v['supported'] is True else 'not_supported' if v['supported'] is False else 'inconclusive'
    out['H_I4'] = common.prediction(hi4, out['partial'])
    out['H_I4']['kind'] = 'point'
    policy_ratios = {}
    for entry in design.entries:
        complete = locks.complete_units(groups, records, entry)
        for arm in ARMS:
            for metric in ('R', 'W'):
                policy_ratios[f'{entry}_{arm}_{metric}'] = common.ratio(complete, records, ('phasefair', arm), ('go', arm), metric, design.seed)
    out.update(campaign=design.campaign, d0_exploratory=d0, cells_descriptive=lease, phasefair_over_go=policy_ratios,
               paper_claims=dict(
                   count_form_holds=out['H_I1']['verdict'] == 'supported',
                   identity_restored_by_phasefair=out['H_I2']['verdict'] == 'supported' and out['H_I3']['verdict'] == 'supported',
                   repeats_are_permit_stealing_after_short_reads=out['H_I4']['verdict'] == 'supported'),
               trials={tid: dict(cell=specs[tid]['cell'], round=specs[tid]['triplet'], arm=specs[tid]['arm'],
                                 **{k: v for k, v in r.items() if k != 'per_writer'})
                       for tid, r in sorted(records.items())})
    return out


DESIGNS = dict(clmemhold=analyze_memhold, clident=analyze_ident)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('design', choices=sorted(DESIGNS))
    p.add_argument('root', help='campaign output directory (plan.json, ledger.jsonl, trials/)')
    p.add_argument('--out', help='JSON output (default stdout)')
    p.add_argument('--allow-partial', action='store_true')
    args = p.parse_args(argv)
    try:
        out = DESIGNS[args.design](args.root, args.allow_partial)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f'FAIL-CLOSED ERROR: {exc}', file=sys.stderr)
        return 1
    text = json.dumps(out, indent=2, sort_keys=True, default=str, allow_nan=False)+'\n'
    if args.out:
        Path(args.out).write_text(text, encoding='utf-8', newline='\n')
    else:
        sys.stdout.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
