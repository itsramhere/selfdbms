"""Shared complete-entry analysis helpers for X-lowdose and X-delaymode.

Artifact checks, attempt authority, provenance, numeric intervals, TOST and
Holm come from the existing X analyses. This module never executes trials.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import re
from pathlib import Path
import sys

_spec = importlib.util.spec_from_file_location(
    'x_locks_helpers', Path(__file__).with_name('x_locks_analyze.py'))
locks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(locks)
base, paced, settled = locks.base, locks.paced, locks.settled
require, load_json = base.require, base.load_json
ABOVE = locks.ABOVE
ARMS = ('A', 'AMIN')
METRICS = locks.METRICS + ('read_lock_hold_mean_ns',)


class EntryDesign:
    def __init__(self, name, seed, entries, treatments, rounds):
        self.name, self.seed = name, seed
        self.campaign = f'X-{name}-v1'
        self.entries, self.treatments, self.rounds = entries, treatments, rounds
        self.runs = [(t, a) for t in treatments for a in ARMS]
        self.cells = [e+'_'+t for e in entries for t in treatments]

    def split(self, cell):
        require(cell in self.cells, f'unknown cell {cell}')
        return next((e, cell[len(e)+1:]) for e in self.entries if cell.startswith(e+'_'))

    def nominal(self, cell):
        entry, treatment = self.split(cell)
        source = ('I1'+entry[2:] if self.name == 'lowdose' else
                  'I1'+entry[2:]+'_'+treatment.split('_')[0])
        out = dict(settled.intervention.nominal(source),
                   diag_trace=False, inline_flush_check=treatment == 'inline',
                   compaction_trigger_interval_ms=0)
        # Optional fields are normalized only for validation, never in plan bytes.
        out.update(lock_policy='', write_key_domain='', persist_read_histogram=False,
                   compaction_open_outside_lock=False,
                   read_delay_mode='spin' if treatment == 'd2000_spin' else '')
        return out

    def check_spec(self, actual, expected, context):
        defaults = dict(lock_policy='', write_key_domain='', read_delay_mode='',
                        persist_read_histogram=False, compaction_open_outside_lock=False)
        require(isinstance(actual, dict), f'invalid spec {context}')
        settled.check_spec(dict(defaults, **actual), expected, context)
        require(actual.get('schema') == 'i7.trial-spec.v1', f'invalid spec schema {context}')
        for key in ('diag_trace', 'inline_flush_check', 'persist_read_histogram', 'compaction_open_outside_lock'):
            require(type(actual.get(key, False)) is bool, f'invalid boolean {context}: {key}')
            require(actual.get(key, False) == expected.get(key, False), f'unplanned treatment {context}: {key}')
        for key in ('lock_policy', 'write_key_domain', 'read_delay_mode'):
            require(actual.get(key, '') == expected.get(key, ''), f'unplanned treatment {context}: {key}')

    def validate_plan(self, plan):
        require(plan['campaign_id'] == self.campaign, 'wrong campaign_id')
        require(type(plan['master_seed']) is int and 0 <= plan['master_seed'] < 2**64, 'invalid master seed')
        require(type(plan['settle_ms']) is int and plan['settle_ms'] == 20000, 'invalid settle_ms')
        require([c['id'] for c in plan['cells']] == self.cells, 'invalid cells/order')
        for c in plan['cells']:
            require(c['spec']['cell'] == c['id'], 'cell spec identity mismatch')
            self.check_spec(c['spec'], self.nominal(c['id']), c['id'])
        width = len(self.runs)
        require(len(plan['trials']) == self.rounds*len(self.entries)*width, 'invalid trial count')
        units, seen = {}, set()
        for index, s in enumerate(plan['trials']):
            cell, k, arm, tid = s['cell'], s['triplet'], s['arm'], s['trial_id']
            entry, treatment = self.split(cell)
            require(type(k) is int and 1 <= k <= self.rounds and arm in ARMS, 'invalid run')
            require(tid == f'{cell}_t{k:02d}_{arm}' and tid not in seen, 'invalid/duplicate run')
            seen.add(tid)
            self.check_spec(s, self.nominal(cell), tid)
            h = hashlib.sha256(f"{plan['master_seed']}|{entry}|{k}".encode()).digest()
            require(type(s['seed']) is int and s['seed'] == int.from_bytes(h[:8], 'big', signed=True), 'incorrect paired seed')
            require(s['runlist_position'] == index+1 and k == index//(width*len(self.entries))+1,
                    'invalid round/runlist position')
            units.setdefault((entry, k), []).append((index, s, treatment))
        require(len(units) == len(self.entries)*self.rounds, 'missing entry-round units')
        for rows in units.values():
            require(len(rows) == width and {(t, s['arm']) for _, s, t in rows} == set(self.runs), 'incomplete unit')
            require([i for i, _, _ in rows] == list(range(rows[0][0], rows[0][0]+width)), 'noncontiguous unit')
            require([s['order_position'] for _, s, _ in rows] == list(range(1, width+1)), 'invalid order positions')
        # Exact Go PRNG permutations are independently checked in driver tests.
        return {s['trial_id']: s for s in plan['trials']}, {
            key: {(t, s['arm']): s['trial_id'] for _, s, t in rows} for key, rows in units.items()}

    def load(self, root, allow_partial=False):
        specs, groups, records, meta = load_campaign(root, allow_partial, design=self)
        for tid, value in records.items():
            # X-paced defines no q when W=0. Keep the outcome, never substitute
            # a finite q or silently drop it to establish a band prediction.
            if value['zero_commits']:
                value['q'] = None
            if not value['commit_wait_count']:
                for metric in ('commit_wait_mean_ns', 'commit_wait_p50', 'commit_wait_p99'):
                    value[metric] = None
        # Lock hold is read from the latest authoritative successful artifact.
        attempts = {}
        for row in settled.ledger_rows(Path(root)):
            attempts[row['trial_id']] = max(attempts.get(row['trial_id'], 0), row['attempt'])
        for tid, value in records.items():
            artifact = base.load_json(Path(root)/'trials'/f'{tid}_a{attempts[tid]}.json')
            cs = artifact['result']['sync_instrumentation']['read_critical_section_nanos']
            require(isinstance(cs, dict) and len(cs) <= 1, 'invalid read critical section')
            cs = next(iter(cs.values()), {})
            value['read_lock_hold_mean_ns'] = cs.get('mean_nanos') if cs.get('count', 0) else None
            base.number(value['read_lock_hold_mean_ns'], 'read lock hold')
        missing = {v['trial_id'] for v in meta['missing_trials']}
        meta['missing_units'] = [dict(entry=e, round=k, missing_runs=sorted(missing.intersection(g.values())))
                                 for (e, k), g in sorted(groups.items()) if missing.intersection(g.values())]
        return specs, groups, records, meta


def trial_outcomes(t, *, design):
    r, s = t['result'], t['spec']
    require(r['status'] == 'SUCCESS' and r['trial_id'] == s['trial_id'], 'invalid result status/identity')
    # Keep complete-entry campaign checks local to the new analyses.
    # Zero counts are outcomes, not trial failures.
    require(s['cell'] in design.cells, 'unknown outcome cell')
    design.check_spec(s, design.nominal(s['cell']), s['trial_id'])
    ops, diag, window = r['operations'], r['lsm_diagnostics'], r['timestamps']['measured_window_ns']
    require(ops['validation_error_count'] == 0 and ops['error_ops_count'] == 0 and window > 0,
            'invalid successful window')
    require(diag.get('compaction_errors', 0) == 0 and diag['measured_compactions'] == 0
            and diag.get('compaction_successes', 0) == 0, 'unplanned compaction or engine fault')
    require(diag['initial_sstables'] == 4 and diag['final_sstables'] >= 4, 'invalid table counts')
    for cls, prefix in (('reads', 'read'), ('writes', 'write')):
        l = r['transaction_ledger'][cls]
        fields = ('offered', 'attempted', 'completed_in_window', 'completed_late', 'failed',
                  'abandoned', 'queued', 'outstanding_at_window_close')
        require(all(type(l[k]) is int and l[k] >= 0 for k in fields), 'invalid lifecycle count')
        require(l['offered'] == l['attempted'] == l['completed_in_window']+l['completed_late']+l['failed']
                and l['abandoned'] == l['queued'] == l['failed'] == 0
                and l['outstanding_at_window_close'] == l['completed_late'], 'ledger violation')
        for suffix in ('in_window', 'late'):
            require(l['completed_'+suffix] == ops[prefix+'_ops_completed_'+suffix], 'completion mismatch')
        require(ops[prefix+'_ops_completed'] == l['completed_in_window']+l['completed_late'], 'total completion mismatch')
    reads, commits = ops['read_ops_completed_in_window'], ops['write_ops_completed_in_window']
    read50, read99 = locks.latency(r['latency_read_nanos'], reads, 'read')
    write50, write99 = locks.latency(r['latency_write_nanos'], commits, 'write')
    locks.latency(r['latency_write_late_nanos'], ops['write_ops_completed_late'], 'late write')
    wait = r['sync_instrumentation']['writer_lock_wait_nanos'].get('commit', {})
    for key in ('count', 'mean_nanos', 'p50_nanos', 'p99_nanos'):
        base.number(wait.get(key), 'first-acquisition wait.'+key)
    out = dict(reads=reads, commits=commits, q=reads/(s['reader_concurrency']*commits) if commits else ABOVE,
               zero_commits=commits == 0, R=r['throughput']['read_ops_per_sec'],
               W=r['throughput']['write_ops_per_sec'], read_p50=read50, read_p99=read99,
               write_p50=write50, write_p99=write99, flushes=diag['measured_flushes'],
               commit_wait_mean_ns=wait.get('mean_nanos'), commit_wait_p50=wait.get('p50_nanos'),
               commit_wait_p99=wait.get('p99_nanos'), commit_wait_count=wait.get('count', 0),
               measured_window_ns=window, write_latency_late=r['latency_write_late_nanos'])
    for metric in locks.METRICS:
        if metric != 'q':
            base.number(out[metric], metric)
    require(out['R'] is not None and out['W'] is not None
            and math.isclose(out['R'], reads/(window/1e9), rel_tol=1e-9, abs_tol=1e-9)
            and math.isclose(out['W'], commits/(window/1e9), rel_tol=1e-9, abs_tol=1e-9), 'throughput/count mismatch')
    return out



def load_campaign(root, allow_partial=False, *, design):
    # Adapted from the frozen locks loader for complete-entry designs.
    # Keep ledger authority, envelope checks and provenance rules unchanged.
    validate, check = design.validate_plan, design.check_spec
    root = Path(root)
    plan = load_json(root / 'plan.json')
    specs, groups = validate(plan)
    rows, ledger = settled.ledger_rows(root), {}
    for e in rows:
        require(e['trial_id'] in specs and e['event'] in ('STARTED', 'FINISHED')
                and isinstance(e['status'], str) and type(e['exit_code']) is int, 'invalid ledger record')
        events = ledger.setdefault(e['trial_id'], {}).setdefault(e['attempt'], {})
        require(e['event'] not in events, 'duplicate ledger event')
        events[e['event']] = e
    records, missing, failed, failures, pending = {}, [], [], [], []
    hashes, revisions = set(), set()
    for tid, s in sorted(specs.items()):
        attempts = ledger.get(tid, {})
        if not attempts:
            missing.append(dict(trial_id=tid, reason='no ledger record'))
            continue
        for attempt, events in sorted(attempts.items()):
            final = events.get('FINISHED')
            success = final is not None and final['status'] == 'SUCCESS'
            path = root / 'trials' / f'{tid}_a{attempt}.json'
            require(not success or path.exists(), f'missing SUCCESS artifact {tid} a{attempt}')
            t = load_json(path) if path.exists() else None
            values = None
            if success:
                require(t['schema'] == 'i7.trial.v1' and t['status'] == 'SUCCESS' and final['exit_code'] == 0,
                        f'ledger/envelope mismatch {tid}')
                for key in ('trial_id', 'block', 'cell', 'triplet', 'arm'):
                    require(t[key] == s[key], f'envelope {key} mismatch {tid}')
                check(t['spec'], s, tid)
                check(t['result']['config'], s, tid)
                runner, rev = t['runtime']['exe_sha256'], t['result']['git_revision']
                require(isinstance(runner, str) and re.fullmatch('[0-9a-fA-F]{64}', runner), 'invalid runner hash')
                require(isinstance(rev, str) and rev, 'invalid revision')
                hashes.add(runner.lower()); revisions.add(rev)
                values = trial_outcomes(t, design=design)
            elif final is not None:
                failures.append(dict(trial_id=tid, attempt=attempt, status=final['status'], artifact_present=t is not None,
                                     error=(t.get('result') or {}).get('error') if t else None))
            if attempt == max(attempts):
                if final is None:
                    missing.append(dict(trial_id=tid, reason='latest attempt unfinished'))
                elif success:
                    records[tid] = values
                elif attempt == 1:
                    pending.append(tid)
                    missing.append(dict(trial_id=tid, reason='retry not completed'))
                else:
                    failed.append(tid)
    require(len(hashes) <= 1 and len(revisions) <= 1, 'mixed runners/revisions')
    require(allow_partial or not missing, f'missing trials ({len(missing)}); use --allow-partial')
    dropped = [dict(entry=c, round=k, unavailable_runs=[tid for tid in g.values() if tid not in records])
               for (c, k), g in sorted(groups.items()) if any(tid not in records for tid in g.values())]
    plan_hash = hashlib.sha256((root / 'plan.json').read_bytes()).hexdigest()
    platform_path = root / 'platform.json'
    platform = load_json(platform_path) if platform_path.exists() else None
    runner, rev = next(iter(hashes), None), next(iter(revisions), None)
    if platform is not None:
        require(platform['campaign_id'] == plan['campaign_id'] and platform['plan_sha256'] == plan_hash,
                'platform campaign/plan mismatch')
        require(not runner or platform['runner_sha256'].lower() == runner, 'platform runner mismatch')
        require(not rev or platform['git_head'] == rev, 'platform revision mismatch')
        runner = runner or platform['runner_sha256'].lower()
        rev = rev or platform['git_head']
    meta = dict(campaign_id=plan['campaign_id'], master_seed=plan['master_seed'], settle_ms=plan['settle_ms'],
                plan_sha256=plan_hash, ledger_sha256=hashlib.sha256((root / 'ledger.jsonl').read_bytes()).hexdigest(),
                runner_sha256=runner, git_revision=rev, platform=platform, partial=bool(missing),
                bootstrap_seed=design.seed, bootstrap_resamples=10000,
                counts=dict(planned=len(specs), attempted=len(ledger), attempts=sum(map(len, ledger.values())),
                            successful=len(records), failed=len(failed), failed_attempts=len(failures),
                            missing=len(missing), dropped_units=len(dropped)),
                missing_trials=missing, failed_trials=failed, failed_attempts_detail=failures,
                pending_retry=pending, dropped_units=dropped, gaps=settled.gap_summary(rows, plan['settle_ms']))
    return specs, groups, records, meta



def arithmetic(values, seed):
    defined = [v for v in values if v is not None]
    out = dict(n=len(defined), undefined_n=len(values)-len(defined), values=values,
               mean=None, t_ci=None, bootstrap_ci=None, level=.95)
    if ABOVE in defined:
        out.update(mean=ABOVE, above_all_bounds_n=defined.count(ABOVE),
                   reason='Student t CI undefined with infinite q; no finite substitution or exclusion')
        return out
    if defined:
        out['mean'] = sum(defined)/len(defined)
    if len(defined) >= 2:
        n = len(defined)
        half = float(base.stats.t.ppf(.975, n-1))*float(base.np.std(defined, ddof=1))/math.sqrt(n)
        rng = base.np.random.default_rng(seed)
        draws = base.np.asarray(defined)[rng.integers(0, n, size=(10000, n))].mean(axis=1)
        out.update(t_ci=[out['mean']-half, out['mean']+half],
                   bootstrap_ci=base.np.percentile(draws, [2.5, 97.5]).tolist())
    return out



def log_stat(logs, rounds, excluded, seed, test=False):
    stat = base.tost(logs, seed=seed) if test else base.paired_stats(logs, seed=seed)
    return dict(stat, rounds=rounds, excluded_rounds=excluded, undefined_n=len(excluded), log_values=logs)


def ratio(complete, records, numerator, denominator, metric, seed, test=False):
    logs, rounds, excluded, adjusted = [], [], [], []
    for k, g in complete.items():
        x, y = records[g[numerator]][metric], records[g[denominator]][metric]
        if metric == 'W' and any(records[tid]['W'] == 0 for tid in g.values()):
            # X-paced section 5: add .1 to EVERY arm/run in the complete unit.
            x, y = x+.1, y+.1
            adjusted.append(k)
        if x is not None and y is not None and x > 0 and y > 0:
            logs.append(math.log(x)-math.log(y)); rounds.append(k)
        else:
            excluded.append(k)
    return dict(log_stat(logs, rounds, excluded, seed, test), zero_adjusted_rounds=adjusted,
                numerator=list(numerator), denominator=list(denominator))


def ratio_of_ratios(complete, records, top, bottom, seed, test=False):
    a = ratio(complete, records, (top, 'A'), (top, 'AMIN'), 'R', seed)
    b = ratio(complete, records, (bottom, 'A'), (bottom, 'AMIN'), 'R', seed)
    x, y = dict(zip(a['rounds'], a['log_values'])), dict(zip(b['rounds'], b['log_values']))
    rounds = sorted(x.keys() & y.keys())
    return dict(log_stat([x[k]-y[k] for k in rounds], rounds, sorted(set(complete)-set(rounds)), seed, test),
                numerator=top, denominator=bottom)


def tail_p(mean, sd, n, bound, above):
    if n < 2 or mean is None:
        return None
    if sd == 0:
        return float(mean <= bound if above else mean >= bound)
    t = (mean-bound)/(sd/math.sqrt(n))
    return float(base.stats.t.sf(t, n-1) if above else base.stats.t.cdf(t, n-1))


def directional(stat, above):
    ci = stat['t_ci_log']
    stat.update(p_raw=tail_p(stat['mean_log'], stat['sd_log'], stat['n'], 0, above),
                supported=bool(ci[0] > 0 if above else ci[1] < 0) if ci else None,
                criterion='95% paired log-t CI wholly '+('above' if above else 'below')+' 1')
    return stat


def band(stat, low, high):
    values = [v for v in stat['values'] if v is not None]
    sd = float(base.np.std(values, ddof=1)) if len(values) >= 2 else None
    lower = tail_p(stat['mean'], sd, stat['n'], low, True) if not stat['undefined_n'] else None
    upper = tail_p(stat['mean'], sd, stat['n'], high, False) if not stat['undefined_n'] else None
    ci = stat['t_ci']
    stat.update(p_lower=lower, p_upper=upper,
                p_raw=max(lower, upper) if lower is not None and upper is not None else None,
                supported=bool(low <= ci[0] and ci[1] <= high) if ci and not stat['undefined_n'] else None,
                bounds=[low, high], criterion='95% arithmetic t CI wholly inside band; every q defined')
    return stat


def adjust(family, name, equivalence=False):
    if equivalence:
        paced.adjust_family(family, name)
        for v in family.values():
            v.update(p_raw=v['p_tost'], supported=v['classification'] == 'equivalent')
    else:
        for key, p in base.holm({k: v['p_raw'] for k, v in family.items()}).items():
            family[key].update(holm_p=p, family=name,
                               holm_role='descriptive; protocol verdict uses the unadjusted 95% CI')
    for v in family.values():
        v['verdict'] = 'supported' if v['supported'] is True else 'not_supported' if v['supported'] is False else 'inconclusive'
    return family


def prediction(settings, partial):
    return locks.prediction(settings, partial)


def summaries(design, groups, records):
    cells, contrasts, exclusions, trends = {}, {}, [], {}
    for entry in design.entries:
        complete = locks.complete_units(groups, records, entry)
        for treatment in design.treatments:
            cell = entry+'_'+treatment
            arms = {}
            for arm in ARMS:
                arms[arm] = {m: arithmetic([records[g[treatment, arm]][m] for g in complete.values()], design.seed)
                             for m in METRICS}
                for metric in METRICS:
                    undefined = [k for k, g in complete.items() if records[g[treatment, arm]][metric] is None]
                    if undefined:
                        exclusions.append(dict(cell=cell, arm=arm, metric=metric, rounds=undefined, reason='undefined metric'))
                rows = [(k, records[g[treatment, arm]]['R']) for k, g in complete.items()]
                positive = [(k, math.log(v)) for k, v in rows if v > 0]
                trends[cell, arm] = dict(round_R=rows, log_R_slope_per_round=float(base.np.polyfit(*zip(*positive), 1)[0])
                                         if len(positive) >= 2 else None)
            s = ratio(complete, records, (treatment, 'A'), (treatment, 'AMIN'), 'W', design.seed)
            rr = ratio(complete, records, (treatment, 'A'), (treatment, 'AMIN'), 'R', design.seed)
            for metric, stat in (('S', s), ('read_ratio', rr)):
                if stat['excluded_rounds']:
                    exclusions.append(dict(cell=cell, metric=metric, rounds=stat['excluded_rounds'], reason='missing/nonpositive log pair'))
            cells[cell] = dict(nominal=design.nominal(cell), complete_rounds=list(complete), arms=arms,
                               S=s, read_ratio_A_AMIN=rr,
                               zero_commit_rounds={a: [k for k, g in complete.items() if records[g[treatment, a]]['zero_commits']] for a in ARMS})
        top, bottom = ('inline', 'second') if design.name == 'lowdose' else ('d2000_spin', 'd2000_sleep')
        contrasts[entry] = {a: {m: ratio(complete, records, (top, a), (bottom, a), m, design.seed)
                                  for m in (('W',) if design.name == 'lowdose' else ('R', 'W'))} for a in ARMS}
    for entry, arms in contrasts.items():
        for arm, metrics in arms.items():
            for metric, stat in metrics.items():
                if stat['excluded_rounds']:
                    exclusions.append(dict(entry=entry, arm=arm, metric=metric, contrast=True,
                                           rounds=stat['excluded_rounds'], reason='missing/nonpositive log pair'))
    return cells, contrasts, exclusions, {c: {a: trends[c, a] for a in ARMS} for c in design.cells}


def finish(out, specs, records, cells, contrasts, exclusions, trends):
    for name, pred in out.items():
        if name.startswith('H_'):
            for setting, stat in pred['settings'].items():
                if stat.get('excluded_rounds'):
                    exclusions.append(dict(prediction=name, setting=setting, rounds=stat['excluded_rounds'], reason='missing/nonpositive log contrast'))
    out.update(cells=cells, path_or_method_ratios=contrasts, outcome_exclusions=exclusions, round_trend_R=trends,
               trials={tid: dict(cell=specs[tid]['cell'], round=specs[tid]['triplet'], arm=specs[tid]['arm'], **v)
                       for tid, v in sorted(records.items())},
               margin_log=base.MARGIN, notes=[
                   'Complete entry-round units only; latest ledger attempt is authoritative. Successful observations in dropped units remain in trials.',
                   'X-paced zero rule: +0.1 writes/s to every run in a zero-containing unit for W log ratios only. Raw zeros stay unchanged; q at W=0 is undefined. No latency pseudocounts.',
                   'Equivalence: Holm-adjusted TOST p < .05; not_equivalent: 90% paired log-t CI wholly outside +/-ln(1/.90); otherwise inconclusive. Untestable planned hypotheses count as p=1 in Holm.',
                   'Only the specified TOST families affect equivalence verdicts. Other raw/Holm p values are descriptive; directional and q predictions use their specified unadjusted 95% CIs.',
                   'Read/write tails and R/W are in-window; first-acquisition commit wait and read-lock hold include drain. Latencies are nanoseconds.',
                   'Earlier-campaign comparisons are descriptive across campaigns (different pauses and manager-lock interface calls); earlier observations are never pooled.',
                   'Bootstrap sensitivity: 10000 paired resamples at the reported campaign seed. One host, one writer, injected delay only.'])
    return out


def tables(out):
    lines = [f"# {out['campaign_id']}", '', 'PARTIAL DATA' if out['partial'] else 'Complete planned data', '']
    def fmt(value):
        if value is None:
            return 'NA'
        if isinstance(value, float):
            return f'{value:.8g}'
        return json.dumps(value, sort_keys=True, ensure_ascii=True).replace('|', '\\|')
    def table(title, headers, rows):
        lines.extend([f'## {title}', '', '| '+' | '.join(headers)+' |', '| '+' | '.join(['---']*len(headers))+' |'])
        lines.extend('| '+' | '.join(fmt(v) for v in row)+' |' for row in rows)
        lines.append('')
    for name, value in out.items():
        if name.startswith('H_'):
            table(name+' — '+value['verdict'],
                  ['Setting', 'Verdict', 'Class', 'n', 'Estimate', 't CI', 'Level', 'Bootstrap CI', 'Raw p', 'Holm p', 'Components'],
                  [(setting, stat['verdict'], stat.get('classification'), stat['n'],
                    stat.get('geometric_mean_ratio', stat.get('mean')), stat['t_ci'], stat['level'], stat['bootstrap_ci'],
                    stat['p_raw'], stat['holm_p'], {k: v for k, v in stat.items() if k in (
                        'p_lower', 'p_upper', 'bounds', 'criterion', 'rounds', 'excluded_rounds', 'undefined_rounds', 'holm_role')})
                   for setting, stat in value['settings'].items()])
    table('Per-arm arithmetic summaries (latencies in ns)',
          ['Cell', 'Arm', 'Metric', 'n', 'Undefined', 'Mean', '95% t CI', 'Bootstrap CI'],
          [(cell, arm, metric, s['n'], s['undefined_n'], s['mean'], s['t_ci'], s['bootstrap_ci'])
           for cell, cs in out['cells'].items() for arm, ms in cs['arms'].items() for metric, s in ms.items()])
    table('CoarseLock/Lease ratios (95% paired log-t CI)', ['Cell', 'Metric', 'Ratio', 't CI', 'Bootstrap CI', 'Rounds', 'Excluded', 'Zero adjusted'],
          [(cell, metric, s['geometric_mean_ratio'], s['t_ci'], s['bootstrap_ci'], s['rounds'], s['excluded_rounds'], s['zero_adjusted_rounds'])
           for cell, cs in out['cells'].items() for metric, s in (('S', cs['S']), ('Read ratio', cs['read_ratio_A_AMIN']))])
    table('Inline/second or spin/sleep ratios (95% paired log-t CI)',
          ['Setting', 'Arm', 'Metric', 'Ratio', 't CI', 'Bootstrap CI', 'Rounds', 'Excluded'],
          [(entry, arm, metric, s['geometric_mean_ratio'], s['t_ci'], s['bootstrap_ci'], s['rounds'], s['excluded_rounds'])
           for entry, arms in out['path_or_method_ratios'].items() for arm, ms in arms.items() for metric, s in ms.items()])
    table('Read throughput drift (descriptive)', ['Cell', 'Arm', 'Round R and log slope'],
          [(cell, arm, v) for cell, arms in out['round_trend_R'].items() for arm, v in arms.items()])
    table('Failures, missing units and metric exclusions', ['Kind', 'Details'],
          [(name, row) for name in ('outcome_exclusions', 'missing_units', 'dropped_units', 'missing_trials',
                                   'failed_trials', 'failed_attempts_detail', 'pending_retry') for row in out[name]])
    table('Provenance and protocol notes', ['Field', 'Value'],
          [(k, v) for k, v in out.items() if k not in ('cells', 'trials', 'path_or_method_ratios', 'round_trend_R')
           and not k.startswith('H_')])
    return '\n'.join(lines)+'\n'


def main(analyze, name):
    parser = argparse.ArgumentParser(description=f'X-{name}-v1 analysis; never launches trials')
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--allow-partial', action='store_true')
    args = parser.parse_args()
    try:
        out = analyze(args.data_dir, args.allow_partial)
        encoded = json.dumps(out, sort_keys=True, indent=2, allow_nan=False)+'\n'
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for suffix, value in (('results.json', encoded), ('tables.md', tables(out))):
            (args.output_dir/f'x_{name}_{suffix}').write_text(value, encoding='utf-8', newline='\n')
    except (ValueError, OSError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        print(f'FAIL-CLOSED ERROR: {exc}', file=sys.stderr)
        return 1
    return 0
