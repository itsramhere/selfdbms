#!/usr/bin/env python3
"""Fit and score X-cyclerule-v1 from read-only artifacts; never launches trials."""
import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import sys

_spec = importlib.util.spec_from_file_location(
    'x_locks_helpers', Path(__file__).with_name('x_locks_analyze.py'))
locks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(locks)
base, paced, settled = locks.base, locks.paced, locks.settled
require, load_json = base.require, base.load_json
SEED = 20261115
DEFAULT_TEMPLATE = 'L1_r{r:02d}_d{d:04d}_go'
DEFAULT_CELLS = ('D1_r04_w1_direct', 'D1_r16_w1_direct',
                 'D2_r04_w1_buffered', 'D2_r16_w1_buffered')
READERS, DOSES, ARMS = (4, 16), (0, 20, 200, 2000), ('A', 'AMIN')
FIT_SCHEMA = 'x.cycle-rule.fit.v1'


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def reader_count(cell):
    match = re.search(r'_r(04|16)(?:_|$)', cell)
    require(match is not None, f'cell must identify r=04 or r=16: {cell}')
    return int(match[1])


def trial_values(artifact, spec):
    tid = spec['trial_id']
    require(artifact['schema'] == 'i7.trial.v1' and artifact['status'] == 'SUCCESS',
            f'invalid successful envelope {tid}')
    for key in ('trial_id', 'cell', 'triplet', 'arm', 'block'):
        require(artifact[key] == spec[key], f'envelope {key} mismatch {tid}')
    result = artifact['result']
    require(result['status'] == 'SUCCESS' and result['trial_id'] == tid, f'invalid result identity/status {tid}')
    for actual in (artifact['spec'], result['config']):
        for key, value in spec.items():
            if key != 'data_dir':
                require(actual.get(key) == value, f'spec/config {key} mismatch {tid}')
    ops = result['operations']
    require(ops.get('validation_error_count', 0) == 0, f'validation error {tid}')
    # Realism permits write-conflict aborts, but no other engine faults.
    require(ops.get('error_ops_count', 0) == ops.get('write_conflict_aborts', 0), f'engine operation error {tid}')
    diag = result.get('lsm_diagnostics', {})
    require(all(diag.get(k, 0) == 0 for k in ('compaction_errors', 'measured_compactions', 'compaction_successes')),
            f'engine fault/unplanned compaction {tid}')
    commits, window = ops['write_ops_completed_in_window'], result['timestamps']['measured_window_ns']
    require(type(commits) is int and commits >= 0, f'invalid commit count {tid}')
    require(type(window) is int and window > 0, f'invalid measured window {tid}')
    sync = result.get('sync_instrumentation') or {}
    sections = sync.get('read_critical_section_nanos') or {}
    require(isinstance(sections, dict) and len(sections) <= 1, f'invalid read hold sections {tid}')
    section = next(iter(sections.values()), {})
    count = section.get('count', 0)
    require(type(count) is int and count >= 0, f'invalid hold count {tid}')
    hold = base.number(section.get('mean_nanos'), f'hold {tid}') if count else None
    return dict(commits=commits, measured_window_ns=window,
                T_seconds=window/1e9/commits if commits else None,
                h_seconds=hold/1e9 if hold is not None else None,
                hold_count=count)


def load_pairs(root, cells, allow_partial=False):
    """Read needed A/AMIN pairs; only the latest ledger attempt can contribute."""
    root = Path(root)
    plan = load_json(root/'plan.json')
    require(isinstance(plan.get('campaign_id'), str), 'missing campaign identity')
    require(cells and len(set(cells)) == len(cells), 'empty/duplicate cells')
    all_specs, groups = {}, {}
    for spec in plan['trials']:
        tid = spec['trial_id']
        require(tid not in all_specs, f'duplicate planned trial {tid}')
        all_specs[tid] = spec
        if spec['cell'] not in cells or spec['arm'] not in ARMS:
            continue
        cell, k, arm = spec['cell'], spec['triplet'], spec['arm']
        require(type(k) is int and 1 <= k <= 10, f'invalid round {tid}')
        require(spec['reader_concurrency'] == reader_count(cell), f'reader count/name mismatch {tid}')
        require(spec['writer_concurrency'] == 1 and not spec.get('inline_flush_check', False),
                f'cycle rule requires one writer and the default two-acquisition path: {tid}')
        group = groups.setdefault((cell, k), {})
        require(arm not in group, f'duplicate cell-round arm {tid}')
        group[arm] = tid
    # A missing plan row is a malformed design, not an observation to impute.
    require(set(groups) == {(c, k) for c in cells for k in range(1, 11)}, 'plan missing selected cell-rounds')
    require(all(set(g) == set(ARMS) for g in groups.values()), 'plan missing needed arm')
    selected = {tid for group in groups.values() for tid in group.values()}
    rows, ledger = settled.ledger_rows(root), {}
    for row in rows:
        require(row['trial_id'] in all_specs and row['event'] in ('STARTED', 'FINISHED'), 'invalid ledger record')
        require(isinstance(row['status'], str) and type(row['exit_code']) is int, 'invalid ledger status')
        events = ledger.setdefault(row['trial_id'], {}).setdefault(row['attempt'], {})
        require(row['event'] not in events, 'duplicate ledger event')
        events[row['event']] = row
    records, missing, failures, failed, attempts_used = {}, [], [], [], {}
    for tid in sorted(selected):
        attempts = ledger.get(tid, {})
        if not attempts:
            missing.append(dict(trial_id=tid, reason='no ledger record'))
            continue
        for attempt, events in sorted(attempts.items()):
            final = events.get('FINISHED')
            if final is not None and final['status'] != 'SUCCESS':
                failures.append(dict(trial_id=tid, attempt=attempt, status=final['status'], exit_code=final['exit_code']))
        attempt = max(attempts)
        final = attempts[attempt].get('FINISHED')
        if final is None:
            missing.append(dict(trial_id=tid, reason='latest attempt unfinished'))
        elif final['status'] == 'SUCCESS':
            require(final['exit_code'] == 0, f'ledger success with nonzero exit {tid}')
            path = root/'trials'/f'{tid}_a{attempt}.json'
            require(path.exists(), f'missing SUCCESS artifact {tid} a{attempt}')
            records[tid] = trial_values(load_json(path), all_specs[tid])
            attempts_used[tid] = attempt
        elif attempt == 1:
            missing.append(dict(trial_id=tid, reason='retry not completed'))
        else:
            failed.append(tid)
    require(allow_partial or not missing, f'missing trials ({len(missing)}); use --allow-partial')
    missing_ids = {m['trial_id'] for m in missing}
    dropped = [dict(cell=c, round=k, unavailable_runs=sorted(set(g.values())-records.keys()))
               for (c, k), g in sorted(groups.items()) if not all(tid in records for tid in g.values())]
    missing_units = [dict(cell=c, round=k, missing_runs=sorted(missing_ids.intersection(g.values())))
                     for (c, k), g in sorted(groups.items()) if missing_ids.intersection(g.values())]
    meta = dict(campaign_id=plan['campaign_id'], source_plan_sha256=sha256(root/'plan.json'),
                source_ledger_sha256=sha256(root/'ledger.jsonl'), partial=bool(missing),
                missing_trials=missing, missing_units=missing_units, dropped_units=dropped,
                failed_trials=failed, failed_attempts=failures, latest_successful_attempts=attempts_used)
    return plan, groups, records, meta


def model_pairs(groups, records, cell):
    values, exclusions = [], []
    for (c, k), group in sorted(groups.items()):
        if c != cell or not all(tid in records for tid in group.values()):
            continue
        a, lease = records[group['A']], records[group['AMIN']]
        reasons = []
        if not a['commits'] or not lease['commits']:
            reasons.append('zero commits in '+','.join(arm for arm in ARMS if not records[group[arm]]['commits']))
        if a['h_seconds'] is None:
            reasons.append('undefined CoarseLock read hold')
        if reasons:
            exclusions.append(dict(cell=cell, round=k, trial_ids=group, reasons=reasons))
        else:
            values.append(dict(round=k, T_A_seconds=a['T_seconds'], T_L_seconds=lease['T_seconds'],
                               h_A_seconds=a['h_seconds']))
    return values, exclusions


def cell_means(values):
    return {key: sum(v[key] for v in values)/len(values) if values else None
            for key in ('T_A_seconds', 'T_L_seconds', 'h_A_seconds')}


def refit(inputs, r):
    selected = [v for v in inputs.values() if v['reader_concurrency'] == r and v['means']['T_A_seconds'] is not None]
    denominator = sum(2*v['means']['h_A_seconds'] for v in selected)
    if denominator <= 0:
        return dict(c=None, cells=[v['cell'] for v in selected], reason='no positive summed mean hold')
    return dict(c=sum(v['means']['T_A_seconds']-v['means']['T_L_seconds'] for v in selected)/denominator,
                cells=[v['cell'] for v in selected])


def fit(root, cell_template=DEFAULT_TEMPLATE, allow_partial=False):
    cells = [cell_template.format(r=r, d=d) for r in READERS for d in DOSES]
    plan, groups, records, meta = load_pairs(root, cells, allow_partial)
    if cell_template == DEFAULT_TEMPLATE:
        require(plan['campaign_id'] == 'X-locks-v1', 'default fit requires X-locks-v1')
    inputs, exclusions = {}, []
    for cell in cells:
        values, excluded = model_pairs(groups, records, cell)
        exclusions.extend(excluded)
        inputs[cell] = dict(cell=cell, reader_concurrency=reader_count(cell), means=cell_means(values),
                            rounds_used=[v['round'] for v in values], paired_inputs=values)
    require(allow_partial or not exclusions, 'undefined fit inputs; use --allow-partial')
    constants = {str(r): refit(inputs, r)['c'] for r in READERS}
    require(all(v is not None and math.isfinite(v) for v in constants.values()), 'cannot fit both reader constants')
    for value in inputs.values():
        means = value['means']
        ta, tl, h = (means[k] for k in ('T_A_seconds', 'T_L_seconds', 'h_A_seconds'))
        s = tl/ta if ta is not None else None
        denominator = tl+2*constants[str(value['reader_concurrency'])]*h if tl is not None else None
        pred = tl/denominator if denominator is not None and denominator > 0 else None
        value['in_sample'] = dict(S=s, S_pred=pred, relative_error=s/pred-1 if pred is not None else None,
                                  S_minus_S_pred=s-pred if pred is not None else None)
    return dict(meta, schema=FIT_SCHEMA, c=constants, cell_template=cell_template, cells=inputs,
                partial=meta['partial'] or bool(exclusions), excluded_rounds=exclusions,
                exploratory=cell_template != DEFAULT_TEMPLATE or plan['campaign_id'] != 'X-locks-v1',
                label='IN-SAMPLE FIT: descriptive calibration, not evidence for the rule',
                cycle_units='seconds', hold_units='seconds', k_exclusive_acquisitions=2,
                formula='sum_d(mean(T_A,d)-mean(T_L,d)) / sum_d(2*mean(h_A,d))')


def validate_fit(fitted):
    require(fitted['schema'] == FIT_SCHEMA, 'unknown fit schema')
    require(type(fitted['partial']) is bool and type(fitted['exploratory']) is bool, 'invalid fit labels')
    require(fitted['k_exclusive_acquisitions'] == 2 and fitted['hold_units'] == fitted['cycle_units'] == 'seconds',
            'invalid fit model/units')
    for name in ('source_plan_sha256', 'source_ledger_sha256'):
        require(isinstance(fitted[name], str) and re.fullmatch('[0-9a-f]{64}', fitted[name]), 'invalid fit provenance hash')
    for r in READERS:
        c = fitted['c'][str(r)]
        require(type(c) in (float, int) and math.isfinite(c), 'invalid fitted constant')
    cells = [fitted['cell_template'].format(r=r, d=d) for r in READERS for d in DOSES]
    require(set(fitted['cells']) == set(cells), 'invalid fitted cells')
    for cell, value in fitted['cells'].items():
        require(value['cell'] == cell and value['reader_concurrency'] == reader_count(cell), 'invalid fit cell identity')
        base.number(value['means']['h_A_seconds'], 'fit hold')


def score(root, fit_path, cells=DEFAULT_CELLS, allow_partial=False):
    fitted = load_json(Path(fit_path))
    validate_fit(fitted)
    require(allow_partial or not fitted['partial'], 'partial fit; use --allow-partial to score')
    cells = tuple(cells)
    plan, groups, records, meta = load_pairs(root, cells, allow_partial)
    if cells == DEFAULT_CELLS:
        require(plan['campaign_id'] == 'X-realism-v1', 'default scoring requires X-realism-v1')
    in_sample = meta['source_plan_sha256'] == fitted['source_plan_sha256'] and bool(set(cells).intersection(fitted['cells']))
    exploratory = cells != DEFAULT_CELLS or fitted['exploratory'] or in_sample
    partial = meta['partial'] or fitted['partial']
    results, inputs, family, exclusions = {}, {}, {}, []
    for cell in cells:
        r = reader_count(cell)
        values, excluded = model_pairs(groups, records, cell)
        exclusions.extend(excluded)
        valid, ss, predicted, qs = [], [], [], []
        for value in values:
            ta, tl, h = (value[k] for k in ('T_A_seconds', 'T_L_seconds', 'h_A_seconds'))
            denominator = tl+2*fitted['c'][str(r)]*h
            if denominator <= 0:
                exclusions.append(dict(cell=cell, round=value['round'], reasons=['nonpositive predicted cycle']))
                continue
            s, pred = tl/ta, tl/denominator
            valid.append(dict(value, S=s, S_pred=pred, Q=s/pred))
            ss.append(math.log(s)); predicted.append(math.log(pred)); qs.append(math.log(s/pred))
        means = cell_means(valid)
        inputs[cell] = dict(cell=cell, reader_concurrency=r, means=means)
        hold_range = [v['means']['h_A_seconds'] for v in fitted['cells'].values()
                      if v['reader_concurrency'] == r and v['means']['h_A_seconds'] is not None]
        require(hold_range, f'fit has no defined hold range for r={r}')
        hold = means['h_A_seconds']
        q = base.tost(qs, seed=SEED)
        family[cell] = q
        results[cell] = dict(reader_concurrency=r, rounds_used=[v['round'] for v in valid], paired_inputs=valid,
                             S=base.paired_stats(ss, level=.90, seed=SEED),
                             S_pred=base.paired_stats(predicted, level=.90, seed=SEED), Q=q,
                             measured_hold_mean_seconds=hold, measured_hold_mean_nanos=hold*1e9 if hold is not None else None,
                             fitted_hold_range_seconds=[min(hold_range), max(hold_range)],
                             hold_inside_fitted_range=min(hold_range) <= hold <= max(hold_range) if hold is not None else None)
    paced.adjust_family(family, 'H-CR four-cell family' if not exploratory else 'exploratory scored-cell family')
    equivalent = [cell for cell in cells if family[cell]['classification'] == 'equivalent']
    verdict = ('supported' if len(equivalent) == len(cells) and not partial else
               'not_supported' if len(equivalent) < len(cells) else 'inconclusive')
    if exploratory or partial:
        sentence = 'Exploratory or partial scoring does not establish H-CR; report the observed cells without a general claim.'
    elif verdict == 'supported':
        sentence = ('The rule was tested for one writer on the default path at r=4 and r=16 and the range of measured holds tested, '
                    f"with c_4={fitted['c']['4']:.8g} and c_16={fitted['c']['16']:.8g}. No cause is claimed for c_r.")
    elif equivalent:
        sentence = ('The rule held in '+', '.join(equivalent)+
                    ' only; name those cells and make no general claim. The overall prediction failed; keep the cycle check descriptive. No cause is claimed for c_r.')
    else:
        sentence = 'Report the failed prediction and keep the cycle check descriptive. No cause is claimed for c_r.'
    outside = [cell for cell, value in results.items() if value['hold_inside_fitted_range'] is False]
    if outside:
        sentence += ' Measured holds were outside the fitted range in '+', '.join(outside)+'; these cells were still scored.'
    prediction = dict(verdict=verdict, supported=verdict == 'supported', equivalent_cells=equivalent,
                      planned_cells=list(cells), family_size=len(cells))
    out = dict(meta, schema='x.cycle-rule.results.v1', fit_sha256=sha256(fit_path),
               fit_source_plan_sha256=fitted['source_plan_sha256'], fit_source_ledger_sha256=fitted['source_ledger_sha256'],
               partial=partial, fit_partial=fitted['partial'], exploratory=exploratory, in_sample=in_sample,
               label='EXPLORATORY'+(' IN-SAMPLE' if in_sample else '') if exploratory else 'H-CR',
               margin_log=base.MARGIN, bootstrap_seed=SEED, bootstrap_resamples=10000,
               cells=results, excluded_rounds=exclusions, paper_use_sentence=sentence,
               c_frozen=fitted['c'], c_refitted={str(r): refit(inputs, r) for r in READERS},
               freeze_requirement='Confirmatory use requires the protocol and fitted constants frozen before any X-realism-v1 trial; otherwise scoring is exploratory. Freeze chronology is not inferred from artifacts.')
    out['exploratory_rule_check' if exploratory else 'H_CR'] = prediction
    return out


def tables(out):
    lines = ['# X-cyclerule-v1', '', out['label']+(' — PARTIAL DATA' if out['partial'] else ''), '',
             out['paper_use_sentence'], '',
             '| Cell | n | S (geo) | S_pred (geo) | Q (geo) | Q 90% CI | Raw TOST p | Holm p | Class | Mean hold (ns) | Hold inside fitted range |',
             '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for cell, value in out['cells'].items():
        q = value['Q']
        row = (cell, q['n'], value['S']['geometric_mean_ratio'], value['S_pred']['geometric_mean_ratio'],
               q['geometric_mean_ratio'], q['t_ci'], q['p_tost'], q['holm_p'], q['classification'],
               value['measured_hold_mean_nanos'], value['hold_inside_fitted_range'])
        lines.append('| '+' | '.join('NA' if v is None else str(v) for v in row)+' |')
    lines += ['', '| Readers | Frozen c | Refit c (score data only) | Refit cells |', '| --- | --- | --- | --- |']
    for r in READERS:
        refitted = out['c_refitted'][str(r)]
        lines.append(f"| {r} | {out['c_frozen'][str(r)]} | {refitted['c']} | {', '.join(refitted['cells'])} |")
    lines += ['', '## Provenance, exclusions and prediction', '', '```json',
              json.dumps({k: v for k, v in out.items() if k != 'cells'}, sort_keys=True, indent=2, allow_nan=False),
              '```', '', '## Paired observations and bootstrap sensitivity', '', '```json',
              json.dumps(out['cells'], sort_keys=True, indent=2, allow_nan=False), '```', '']
    return '\n'.join(lines)+'\n'


def write_json(path, value):
    Path(path).write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False)+'\n', encoding='utf-8', newline='\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for command in ('fit', 'score'):
        child = commands.add_parser(command)
        child.add_argument('--data-dir', type=Path, required=True)
        child.add_argument('--output-dir', type=Path, required=True)
        child.add_argument('--allow-partial', action='store_true')
        if command == 'fit':
            child.add_argument('--cell-template', default=DEFAULT_TEMPLATE)
        else:
            child.add_argument('--fit', type=Path, required=True)
            child.add_argument('--cells', help='comma-separated exploratory cells; defaults to the four H-CR cells')
    args = parser.parse_args()
    try:
        if args.command == 'fit':
            out = fit(args.data_dir, args.cell_template, args.allow_partial)
            filename = 'x_cycle_rule_fit.json'
        else:
            cells = tuple(args.cells.split(',')) if args.cells is not None else DEFAULT_CELLS
            out = score(args.data_dir, args.fit, cells, args.allow_partial)
            filename = 'x_cycle_rule_results.json'
        args.output_dir.mkdir(parents=True, exist_ok=True)
        path = args.output_dir/filename
        write_json(path, out)
        if args.command == 'score':
            (args.output_dir/'x_cycle_rule_tables.md').write_text(tables(out), encoding='utf-8', newline='\n')
        print(f'{filename} SHA-256: {sha256(path)}')
    except (ValueError, OSError, KeyError, TypeError, AttributeError, OverflowError, IndexError) as exc:
        print(f'FAIL-CLOSED ERROR: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
