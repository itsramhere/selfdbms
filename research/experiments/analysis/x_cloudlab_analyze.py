#!/usr/bin/env python3
"""CloudLab campaigns A, B, D and E: preregistered analysis; reads artifacts, never launches trials.

Status: FROZEN with X_CLOUDLAB_PREREGISTRATION.md (2026-12-12). Criteria do not change;
any departure is a logged deviation.

Each campaign is a complete-entry design (X-lowdose-v1 layout): entries x
treatments x arms A (CoarseLock) and AMIN (Lease), paired by entry-round. The
artifact, ledger, provenance and TOST machinery is x_entry_analyze's. Campaign C
is X-memtable-v1 and keeps its own frozen analysis.

Directional and band tests are Holm-adjusted within each named family, and the
verdict uses the Holm-adjusted p (< .05). Holm has no exactly matching interval,
so each such test also reports the Bonferroni interval at level 1 - .05/m, which
is never narrower than a Holm-compatible one. Equivalence uses the existing
Holm-adjusted TOST. Model criteria are point criteria on cell means and are not
in a Holm family.
"""
import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def _sibling(name):
    spec = importlib.util.spec_from_file_location(name, HERE/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


common, qm = _sibling('x_entry_analyze'), _sibling('x_q_model')
base, locks = common.base, common.locks
require, load_json, ARMS = common.require, common.load_json, common.ARMS
ALPHA = .05
# q model (preregistration section 7). Decided by the author before any CloudLab data:
# step is the primary confirmatory predictor, smooth the prespecified secondary; both are
# scored on the same trials. The primary never switches on results.
MODEL_PRIMARY, MODEL_SECONDARY = 'step', 'smooth'
PREDICTORS = {'step': 'q_hat', 'smooth': 'q_hat_smooth'}
MODEL_TOLERANCE = .15             # primary, per cell, on the mean relative error
MODEL_SENSITIVITY = (.10, .20)    # prespecified sensitivity tolerances; never a verdict
Q_BANDS = {'second': (1.90, 2.10), 'inline': (.95, 1.05)}
TRACE_RING = 1 << 18  # traced B cells: per-worker ring for a 5 s window


def treatment(cell):
    """Mirror of harness2.cloudlabCells, written independently of the Go table."""
    parts = cell.split('_')
    out = dict(readers=4, writers=1, reader_delay_us=None, writer_validation_delay_us=None, inline=False,
               read_path='block', write_key_domain='', phase_stats=True, trace_phases=False,
               trace_ring=0)
    if parts[0] == 'CA':
        out.update(readers=int(parts[1][1:]), reader_delay_us=int(parts[2][1:]), writer_validation_delay_us=0,
                   inline=parts[3] == 'inline')
    elif parts[0] == 'CB':
        out.update(readers=int(parts[1][1:]), reader_delay_us=int(parts[2][1:]), writer_validation_delay_us=0,
                   phase_stats=parts[3] == 'stats', trace_phases=parts[3] == 'traced',
                   trace_ring=TRACE_RING if parts[3] == 'traced' else 0)
    elif parts[0] == 'CD':
        out.update(writers=int(parts[1][1:]), reader_delay_us=20, writer_validation_delay_us=0,
                   inline=parts[2] == 'inline', write_key_domain='disjoint')
    elif parts[0] == 'CE':
        out.update(readers=int(parts[1][1:]), inline=parts[2] == 'inline', read_path='direct')
    else:
        raise ValueError(f'unknown CloudLab cell {cell}')
    return out


# Absent JSON fields and their meaning; anything not listed must match exactly.
DEFAULTS = dict(inline_flush_check=False, phase_stats=False, trace_phases=False, trace_ring=0,
                write_key_domain='', reader_delay_us=None, writer_validation_delay_us=None,
                diag_trace=False, lock_policy='', read_delay_mode='', persist_read_histogram=False,
                compaction_open_outside_lock=False, compaction_trigger_interval_ms=0,
                flush_trigger_interval_ms=0, publication_mode='', publication_events=0,
                paced_write_rate_per_sec=0, open_loop_rate_per_sec=0, read_io_delay_us=0)


# Set by the driver per attempt, not by the plan (as in x_settled_analyze.check_spec).
RUNTIME_FIELDS = ('data_dir',)


class CloudlabDesign(common.EntryDesign):
    def __init__(self, name, seed, entries, treatments, rounds, window_ms=10000, warmup_ms=2000):
        super().__init__(name, seed, entries, treatments, rounds)
        self.window_ms, self.warmup_ms = window_ms, warmup_ms

    def nominal(self, cell):
        require(cell in self.cells, f'unknown cell {cell}')
        t = treatment(cell)
        out = dict(DEFAULTS, block='X1', workload_id='X-cloudlab', reader_concurrency=t['readers'],
                   writer_concurrency=t['writers'], read_path=t['read_path'], memtable_threshold_bytes=1 << 20,
                   measurement_duration_ms=self.window_ms, warmup_duration_ms=self.warmup_ms,
                   cooldown_duration_ms=200, keyspace_cardinality=10000, initial_sstable_count=4,
                   initial_keys_per_sstable=2500, expected_reader_set_size=4, target_read_hit_ratio=.95,
                   read_distribution='uniform', wal_sync=True, instrument_sync=True,
                   inline_flush_check=t['inline'], write_key_domain=t['write_key_domain'],
                   reader_delay_us=t['reader_delay_us'], writer_validation_delay_us=t['writer_validation_delay_us'],
                   phase_stats=t['phase_stats'], trace_phases=t['trace_phases'], trace_ring=t['trace_ring'])
        return out

    def check_spec(self, actual, expected, context):
        require(isinstance(actual, dict), f'invalid spec {context}')
        for key, value in expected.items():
            if key in RUNTIME_FIELDS:
                continue
            got = actual.get(key, DEFAULTS.get(key))
            require(got == value and type(got) is type(value), f'{context}: {key} is {got!r}, plan says {value!r}')

    def validate_plan(self, plan):
        # The pause is configurable (execution rule 3) and recorded in the plan.
        # Go omits a zero settle_ms (omitempty), so absence means a pause of 0.
        settle = plan.setdefault('settle_ms', 0)
        require(type(settle) is int and settle >= 0, 'invalid settle_ms')
        return super().validate_plan(dict(plan, settle_ms=20000))

    def load(self, root, allow_partial=False):
        specs, groups, records, meta = super().load(root, allow_partial)
        attempts = {}
        for row in common.settled.ledger_rows(Path(root)):
            attempts[row['trial_id']] = max(attempts.get(row['trial_id'], 0), row['attempt'])
        for tid, value in records.items():
            path = Path(root)/'trials'/f'{tid}_a{attempts[tid]}.json'
            value.update(phase_outcomes(load_json(path), path, specs[tid]))
        return specs, groups, records, meta


DESIGNS = {
    'clcoupling': CloudlabDesign('clcoupling', 20261212, [f'CA_r{r:02d}_d{d:04d}' for r in (4, 16) for d in (0, 20, 200, 2000)],
                                 ('second', 'inline'), 10),
    'cltrace': CloudlabDesign('cltrace', 20261213, [f'CB_r{r:02d}_d{d:04d}' for r in (4, 16) for d in (20, 200)],
                              ('plain', 'stats', 'traced'), 15, window_ms=5000, warmup_ms=1000),
    'clwriters': CloudlabDesign('clwriters', 20261214, [f'CD_w{w}' for w in (1, 2, 4, 8)], ('second', 'inline'), 10),
    'clnvme': CloudlabDesign('clnvme', 20261215, ['CE_r04', 'CE_r16'], ('second', 'inline'), 10),
}


def phase_outcomes(artifact, path, spec):
    """Model inputs and trace measures from one authoritative artifact."""
    res = artifact['result']
    out = dict(k=None, h_ns=None, o_ns=None, x=None, m=None, q_hat=None, q_hat_smooth=None,
               model_error=None, boundary=None, a_trace=None, repeat_share=None, repeat_flag=None,
               per_writer=None)
    ps, cpl = res.get('phase_stats'), res.get('coupling')
    lsm = res.get('lsm_diagnostics') or {}
    out.update(measured_flushes=lsm.get('measured_flushes'), final_sstables=lsm.get('final_sstables'))
    if not spec.get('phase_stats') and not spec.get('trace_phases'):
        require(ps is None, f'unplanned phase stats {spec["trial_id"]}')
        return out
    require(isinstance(ps, dict) and isinstance(cpl, dict), f'missing phase stats {spec["trial_id"]}')
    require(cpl['readers'] == spec['reader_concurrency'] and cpl['writers'] == spec['writer_concurrency'],
            f'coupling identity {spec["trial_id"]}')
    per_writer = res.get('per_writer') or []
    require(len(per_writer) == spec['writer_concurrency'], f'per-writer rows {spec["trial_id"]}')
    out['per_writer'] = [dict(worker=w['worker'], completed_in_window=w['completed_in_window'],
                              write_ops_per_sec=w['write_ops_per_sec'],
                              write_p50=(w.get('latency_write_nanos') or {}).get('p50_nanos'),
                              write_p99=(w.get('latency_write_nanos') or {}).get('p99_nanos')) for w in per_writer]
    k, h, o = cpl.get('k'), ps['read_lock_hold']['mean_ns'], ps['reader_outside_lock']['mean_ns']
    out.update(k=k, h_ns=h, o_ns=o)
    if k and cpl['write_ops_per_sec'] > 0 and cpl['q'] > 0:
        _, x, m, q_hat, _ = qm.renewal(k, cpl['write_ops_per_sec'], h, o)
        smooth = qm.smooth(k, x)
        scored = dict(step=q_hat, smooth=smooth)[MODEL_PRIMARY]
        out.update(x=x, m=m, q_hat=q_hat, q_hat_smooth=smooth, boundary=qm.on_boundary(x),
                   model_error=scored/cpl['q']-1)
    trace = res.get('phase_trace')
    if spec.get('trace_phases'):
        require(isinstance(trace, dict) and trace.get('file'), f'missing phase trace {spec["trial_id"]}')
        tpath = path.with_name(trace['file'])
        require(tpath.exists() and hashlib.sha256(tpath.read_bytes()).hexdigest() == trace['sha256'],
                f'phase trace missing or hash mismatch {spec["trial_id"]}')
        out['a_trace'], out['repeat_share'] = qm.trace_admission(tpath, spec['reader_concurrency'], bool(trace['overwritten']))
        if out['repeat_share'] is not None:
            out['repeat_flag'] = out['repeat_share'] > qm.REPEAT_LIMIT
        out['trace_overwritten'] = trace['overwritten']
    return out


# ---- statistics -----------------------------------------------------------

def holm_family(family, name):
    """Holm-adjust directional or band tests; verdict on adjusted p."""
    m = len(family)
    for key, p in base.holm({k: v.get('p_raw') for k, v in family.items()}).items():
        v = family[key]
        v.update(holm_p=p, family=name, family_size=m,
                 supported=None if p is None else bool(p < ALPHA))
        if v.get('mean_log') is not None and v.get('sd_log') is not None and v.get('n', 0) >= 2:
            half = float(base.stats.t.ppf(1-ALPHA/(2*m), v['n']-1))*v['sd_log']/math.sqrt(v['n'])
            v['bonferroni_ci'] = [math.exp(v['mean_log']-half), math.exp(v['mean_log']+half)]
        elif v.get('values') is not None and v.get('n', 0) >= 2 and not v.get('undefined_n'):
            vals = [x for x in v['values'] if x is not None]
            half = float(base.stats.t.ppf(1-ALPHA/(2*m), len(vals)-1))*float(base.np.std(vals, ddof=1))/math.sqrt(len(vals))
            v['bonferroni_ci'] = [v['mean']-half, v['mean']+half]
        v['verdict'] = 'supported' if v['supported'] is True else 'not_supported' if v['supported'] is False else 'inconclusive'
    return family


def q_band(complete, records, treatment_name, arm, low, high, seed):
    stat = common.arithmetic([records[g[treatment_name, arm]]['q'] for g in complete.values()], seed)
    return common.band(dict(stat, rounds=list(complete)), low, high)


def _scored(rows):
    """Trials scored for the model: both predictions defined, q > 0, not on a step boundary.

    The same set is used for both predictors, so their errors are paired.
    """
    return [r for r in rows if r['q'] and r['q_hat'] is not None and r['q_hat_smooth'] is not None
            and not r['boundary']]


def _error_summary(errors, tolerance):
    """Mean relative error with its 95% t CI and the point and CI classifications."""
    n = len(errors)
    mean = sum(errors)/n if n else None
    ci = None
    if n >= 2:
        half = float(base.stats.t.ppf(.975, n-1))*float(base.np.std(errors, ddof=1))/math.sqrt(n)
        ci = [mean-half, mean+half]
    if ci is None:
        ci_class = None
    elif -tolerance <= ci[0] and ci[1] <= tolerance:
        ci_class = 'inside'
    elif ci[0] > tolerance or ci[1] < -tolerance:
        ci_class = 'outside'
    else:
        ci_class = 'indeterminate'
    return dict(n=n, mean_error=mean, t_ci=ci, errors=errors,
                passes=None if mean is None else abs(mean) <= tolerance, ci_class=ci_class,
                sensitivity={f'{t:.2f}': None if mean is None else abs(mean) <= t for t in MODEL_SENSITIVITY})


def model_cell(complete, records, treatment_name, arm):
    """Per-cell criterion: |mean(q_hat/q - 1)| <= MODEL_TOLERANCE over the cell's scored trials.

    The verdict uses the point estimate for the primary predictor; the 95% t CI is
    reported with a classification (inside, outside or indeterminate) and decides nothing.
    """
    tids = [g[treatment_name, arm] for g in complete.values()]
    rows = [records[t] for t in tids]
    scored = _scored(rows)
    cell = dict(n_trials=len(rows), n=len(scored), boundary_n=sum(bool(r['boundary']) for r in rows),
                undefined_n=sum(1 for r in rows if not r['q'] or r['q_hat'] is None),
                boundary_trials=[t for t, r in zip(tids, rows) if r['boundary']],
                x=[r.get('x') for r in rows], m=[r.get('m') for r in rows], predictors={})
    for name, key in PREDICTORS.items():
        summary = _error_summary([r[key]/r['q']-1 for r in scored], MODEL_TOLERANCE)
        summary['all_trials'] = qm.fit_metrics([(r['q'], r[key]) for r in rows])
        cell['predictors'][name] = summary
    primary = cell['predictors'][MODEL_PRIMARY]
    cell.update(predictor=MODEL_PRIMARY, mean_error=primary['mean_error'], supported=primary['passes'],
                criterion=f'|mean(q_hat/q - 1)| <= {MODEL_TOLERANCE} over scored trials; '
                          'boundary trials excluded for both predictors; no scored trial: inconclusive')
    return cell


def model_fit(fam, records, name):
    """Across-cell agreement for both predictors on identical observations, plus sensitivity."""
    rows = [(tid, records[tid]) for tid in sorted(records) if records[tid]['q_hat'] is not None]
    scored_ids = {tid for tid, r in rows if _scored([r])}
    fit = dict(family=name, primary=MODEL_PRIMARY, secondary=MODEL_SECONDARY, tolerance=MODEL_TOLERANCE,
               scored_n=len(scored_ids), predictors={}, residuals=[], residuals_by_distance={}, sensitivity={})
    for pname, key in PREDICTORS.items():
        fit['predictors'][pname] = dict(
            scored=qm.fit_metrics([(r['q'], r[key]) for tid, r in rows if tid in scored_ids]),
            all_trials=qm.fit_metrics([(r['q'], r[key]) for tid, r in rows]))
    for tid, r in rows:
        if r['q']:
            fit['residuals'].append(dict(trial=tid, x=r['x'], distance=qm.boundary_distance(r['x']),
                                         bin=qm.distance_bin(r['x']), boundary=bool(r['boundary']), q=r['q'],
                                         **{f'{p}_error': r[k]/r['q']-1 for p, k in PREDICTORS.items()}))
    bins = fit['residuals_by_distance']
    for res in fit['residuals']:
        b = bins.setdefault(res['bin'], {p: [] for p in PREDICTORS})
        for p in PREDICTORS:
            b[p].append(res[f'{p}_error'])
    for b in bins.values():
        for p, errs in list(b.items()):
            b[p] = dict(n=len(errs), mean_error=sum(errs)/len(errs),
                        mean_abs_error=sum(map(abs, errs))/len(errs), max_abs_error=max(map(abs, errs)))
    for pname in PREDICTORS:
        for t in (MODEL_TOLERANCE,)+MODEL_SENSITIVITY:
            means = [c['predictors'][pname]['mean_error'] for c in fam.values()]
            passes = [None if m is None else abs(m) <= t for m in means]
            fit['sensitivity'][f'{pname}@{t:.2f}'] = dict(
                cells=len(passes), cells_scored=sum(v is not None for v in passes),
                cells_passing=sum(v is True for v in passes), verdict=locks.verdict(passes, False))
    return fit


def _mean(values):
    values = [v for v in values if v is not None]
    return sum(values)/len(values) if values else None


def model_family(design, groups, records, out=None, name=None):
    fam = {}
    for entry in design.entries:
        complete = locks.complete_units(groups, records, entry)
        for t in design.treatments:
            if design.nominal(entry+'_'+t)['phase_stats']:
                for arm in ARMS:
                    fam[f'{entry}_{t}_{arm}'] = model_cell(complete, records, t, arm)
    for v in fam.values():
        v['verdict'] = 'supported' if v['supported'] is True else 'not_supported' if v['supported'] is False else 'inconclusive'
    if out is not None:
        out[f'{name}_fit'] = model_fit(fam, records, name)
    return fam


def coupling_predictions(design, groups, records, out, entries_for_read_gain, entries_for_writes):
    """Shared by A, D and E: q bands, read-gain reduction, writer improvement, model."""
    bands, gain, writes = {}, {}, {}
    for entry in design.entries:
        complete = locks.complete_units(groups, records, entry)
        for t, (low, high) in Q_BANDS.items():
            bands[f'{entry}_{t}'] = q_band(complete, records, t, 'A', low, high, design.seed)
        if entry in entries_for_read_gain:
            gain[entry] = common.directional(common.ratio_of_ratios(complete, records, 'inline', 'second', design.seed), False)
        if entry in entries_for_writes:
            writes[entry] = common.directional(common.ratio(complete, records, ('inline', 'A'), ('second', 'A'), 'W', design.seed), True)
    return bands, gain, writes


def analyze_clcoupling(design, specs, groups, records, out):
    bands, gain, writes = coupling_predictions(
        design, groups, records, out,
        [e for e in design.entries if not e.endswith('d2000')], [e for e in design.entries if e.endswith(('d0200', 'd2000'))])
    return dict(H_CA1=(bands, 'band'), H_CA2=(gain, 'holm'), H_CA3=(writes, 'holm'),
                H_CA4=(model_family(design, groups, records, out, 'H_CA4'), 'model'))


def analyze_clwriters(design, specs, groups, records, out):
    bands, _, _ = coupling_predictions(design, groups, records, out, [], [])
    model = model_family(design, groups, records, out, 'H_CD2')
    # Boundary, descriptive: the smallest writer count whose band fails at either k.
    failing = [w for w in (1, 2, 4, 8) if any(bands[f'CD_w{w}_{t}'].get('supported') is False for t in Q_BANDS)]
    out['coupling_boundary_writers'] = min(failing) if failing else None
    out['per_writer'] = {tid: r['per_writer'] for tid, r in records.items()}
    return dict(H_CD1=(bands, 'band'), H_CD2=(model, 'model'))


def analyze_clnvme(design, specs, groups, records, out):
    bands, gain, _ = coupling_predictions(design, groups, records, out, design.entries, [])
    return dict(H_CE1=(bands, 'band'), H_CE2=(gain, 'holm'), H_CE3=(model_family(design, groups, records, out, 'H_CE3'), 'model'))


def analyze_cltrace(design, specs, groups, records, out):
    neutral, admission, admission_unflagged, repeats = {}, {}, {}, {}
    for entry in design.entries:
        complete = locks.complete_units(groups, records, entry)
        for t in ('stats', 'traced'):
            for arm in ARMS:
                for metric in ('R', 'W'):
                    neutral[f'{entry}_{t}_{arm}_{metric}'] = common.ratio(complete, records, (t, arm), ('plain', arm), metric, design.seed, test=True)
        stat = common.arithmetic([records[g['traced', 'A']]['a_trace'] for g in complete.values()], design.seed)
        admission[entry] = common.band(dict(stat, rounds=list(complete)), .90, 1.10)
        unflagged = {k: g for k, g in complete.items() if records[g['traced', 'A']]['repeat_flag'] is False}
        stat = common.arithmetic([records[g['traced', 'A']]['a_trace'] for g in unflagged.values()], design.seed)
        admission_unflagged[entry] = common.band(dict(stat, rounds=list(unflagged)), .90, 1.10)
        for arm in ARMS:
            tids = [g['traced', arm] for g in complete.values()]
            shares = [records[t]['repeat_share'] for t in tids]
            flagged = [t for t in tids if records[t]['repeat_flag']]
            repeats[f'{entry}_{arm}'] = dict(
                trials=tids, repeat_share=shares, mean=_mean(shares),
                max=max((v for v in shares if v is not None), default=None), flagged=flagged,
                a_trace_unflagged=[records[t]['a_trace'] for t in tids if records[t]['repeat_flag'] is False],
                a_trace_flagged=[records[t]['a_trace'] for t in flagged])
    holm_family(admission_unflagged, 'H_CB2_unflagged')
    out['repeat_diagnostic'] = dict(
        limit=qm.REPEAT_LIMIT, rule='per traced trial: flagged if repeat_share > limit; diagnostic only, '
        'no trial is excluded; H_CB2 uses every trial', cells=repeats,
        H_CB2_unflagged_sensitivity=common.prediction(admission_unflagged, out['partial']))
    out['trace_descriptive'] = {tid: dict(a_trace=r['a_trace'], repeat_share=r['repeat_share'],
                                          repeat_flag=r['repeat_flag'], q=r['q'], k=r['k'])
                                for tid, r in records.items() if r['a_trace'] is not None}
    return dict(H_CB1=(neutral, 'equivalence'), H_CB2=(admission, 'band'))


ANALYZERS = dict(clcoupling=analyze_clcoupling, cltrace=analyze_cltrace, clwriters=analyze_clwriters, clnvme=analyze_clnvme)


def analyze(root, design_name, allow_partial=False):
    design = DESIGNS[design_name]
    specs, groups, records, out = design.load(root, allow_partial)
    families = ANALYZERS[design_name](design, specs, groups, records, out)
    for name, (family, kind) in families.items():
        if kind == 'equivalence':
            common.adjust(family, name, equivalence=True)
        elif kind in ('band', 'holm'):
            holm_family(family, name)
        out[name] = common.prediction(family, out['partial'])
        out[name]['kind'] = kind
    out.update(campaign=design.campaign, model_primary=MODEL_PRIMARY, model_secondary=MODEL_SECONDARY,
               model_tolerance=MODEL_TOLERANCE, model_sensitivity=list(MODEL_SENSITIVITY), repeat_limit=qm.REPEAT_LIMIT,
               trials={tid: dict(cell=specs[tid]['cell'], round=specs[tid]['triplet'], arm=specs[tid]['arm'],
                                 **{k: v for k, v in r.items() if k != 'per_writer'})
                       for tid, r in sorted(records.items())})
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('design', choices=sorted(DESIGNS))
    p.add_argument('root', help='campaign output directory (plan.json, ledger.jsonl, trials/)')
    p.add_argument('--out', help='JSON output (default stdout)')
    p.add_argument('--allow-partial', action='store_true')
    args = p.parse_args(argv)
    out = analyze(args.root, args.design, args.allow_partial)
    text = json.dumps(out, indent=2, default=str)
    if args.out:
        Path(args.out).write_text(text, encoding='utf-8')
    else:
        print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
