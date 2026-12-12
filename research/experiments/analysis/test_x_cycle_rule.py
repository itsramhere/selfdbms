"""Synthetic cycle-rule artifacts only; no engine or campaign is executed."""
import copy
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location('x_cycle_rule', HERE/'x_cycle_rule.py')
a = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(a)
CONSTANTS = {'4': 1.25, '16': 1.75}


def write_json(path, value):
    a.write_json(path, value)


def write_ledger(root, rows):
    (root/'ledger.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in rows), encoding='utf-8')


def fixture(root, fitting, log_q=None):
    root.mkdir()
    (root/'trials').mkdir()
    cells = ([a.DEFAULT_TEMPLATE.format(r=r, d=d) for r in a.READERS for d in a.DOSES]
             if fitting else list(a.DEFAULT_CELLS))
    plan = dict(campaign_id='X-locks-v1' if fitting else 'X-realism-v1', cells=[], trials=[])
    rows = []
    for index, cell in enumerate(cells):
        r = a.reader_count(cell)
        hold = ((index % 4)+1)/1024 if fitting else 2/1024
        tl = 1/64
        predicted_ta = tl+2*CONSTANTS[str(r)]*hold
        cell_spec = dict(block='X1', cell=cell, reader_concurrency=r, writer_concurrency=1,
                         inline_flush_check=False, instrument_sync=True, read_path='block')
        plan['cells'].append(dict(id=cell, spec=cell_spec))
        for k in range(1, 11):
            q = math.exp(log_q[k-1]) if log_q is not None else 1
            for arm in a.ARMS:
                tid = f'{cell}_t{k:02d}_{arm}'
                spec = dict(cell_spec, trial_id=tid, arm=arm, triplet=k)
                plan['trials'].append(spec)
                cycle = predicted_ta/q if arm == 'A' else tl
                result = dict(status='SUCCESS', trial_id=tid, config=copy.deepcopy(spec),
                              operations=dict(write_ops_completed_in_window=1024, validation_error_count=0, error_ops_count=0),
                              timestamps=dict(measured_window_ns=round(cycle*1024*1e9)),
                              sync_instrumentation=dict(read_critical_section_nanos={arm: dict(mean_nanos=hold*1e9, count=100)}))
                artifact = dict(schema='i7.trial.v1', status='SUCCESS', spec=copy.deepcopy(spec), result=result,
                                **{key: spec[key] for key in ('trial_id', 'block', 'cell', 'triplet', 'arm')})
                write_json(root/'trials'/f'{tid}_a1.json', artifact)
                rows.extend([dict(event='STARTED', trial_id=tid, attempt=1, status='STARTED', exit_code=-1),
                             dict(event='FINISHED', trial_id=tid, attempt=1, status='SUCCESS', exit_code=0)])
    write_json(root/'plan.json', plan)
    write_ledger(root, rows)
    return plan, rows


class CycleRuleTests(unittest.TestCase):
    def setUp(self):
        # mkdir's default mode retains inherited Windows ACLs; Python 3.13's
        # private TemporaryDirectory mode is inaccessible in some sandboxes.
        self.root = Path(tempfile.gettempdir())/('x-cycle-rule-test-'+uuid.uuid4().hex)
        self.root.mkdir()
        self.addCleanup(self.cleanup)
        self.fit_root, self.score_root = self.root/'fit_data', self.root/'score_data'
        self.fit_plan, self.fit_rows = fixture(self.fit_root, True)
        self.score_plan, self.score_rows = fixture(self.score_root, False, [.002, -.002]*5)
        self.fit_file = self.root/'fit.json'
        write_json(self.fit_file, a.fit(self.fit_root))

    def cleanup(self):
        self.root.resolve().relative_to(Path(tempfile.gettempdir()).resolve())
        shutil.rmtree(self.root)

    def change_result(self, root, spec, edit):
        path = root/'trials'/f"{spec['trial_id']}_a1.json"
        value = a.load_json(path)
        edit(value['result'])
        write_json(path, value)

    def set_log_q(self, logs):
        for spec in self.score_plan['trials']:
            if spec['arm'] != 'A':
                continue
            r = a.reader_count(spec['cell'])
            cycle = (1/64+2*CONSTANTS[str(r)]*2/1024)/math.exp(logs[spec['triplet']-1])
            window = round(cycle*1024*1e9)
            self.change_result(self.score_root, spec, lambda result: result['timestamps'].update(measured_window_ns=window))

    def test_fit_recovers_constants_exactly_and_cell_means(self):
        fitted = a.fit(self.fit_root)
        self.assertEqual(fitted['c'], CONSTANTS)
        self.assertFalse(fitted['partial'])
        self.assertFalse(fitted['exploratory'])
        self.assertIn('IN-SAMPLE', fitted['label'])
        for value in fitted['cells'].values():
            self.assertEqual(value['rounds_used'], list(range(1, 11)))
            self.assertEqual(value['in_sample']['relative_error'], 0)
            self.assertEqual(value['means']['T_L_seconds'], 1/64)
        self.assertEqual(fitted['source_plan_sha256'], a.sha256(self.fit_root/'plan.json'))
        self.assertEqual(fitted['source_ledger_sha256'], a.sha256(self.fit_root/'ledger.jsonl'))

    def test_score_three_classes_and_verdicts(self):
        for spread, expected, verdict in (([.002, -.002]*5, 'equivalent', 'supported'),
                                          ([math.log(.5)]*10, 'not_equivalent', 'not_supported'),
                                          ([.7, -.7]*5, 'inconclusive', 'not_supported')):
            self.set_log_q(spread)
            out = a.score(self.score_root, self.fit_file)
            self.assertEqual(out['H_CR']['verdict'], verdict)
            self.assertTrue(all(v['Q']['classification'] == expected for v in out['cells'].values()))
            self.assertEqual(out['bootstrap_seed'], 20261115)
            self.assertEqual(out['bootstrap_resamples'], 10000)
            self.assertEqual(out['margin_log'], a.base.MARGIN)
            for value in out['cells'].values():
                self.assertEqual(value['Q']['n'], 10)
                self.assertEqual(value['Q']['level'], .9)
                self.assertEqual(value['measured_hold_mean_seconds'], 2/1024)
                self.assertTrue(value['hold_inside_fitted_range'])
        json.dumps(out, allow_nan=False)

    def test_holm_four_cell_family_changes_raw_significance(self):
        # Symmetric logs have SE=spread/3 at n=10, so raw TOST p=.02.
        spread = a.base.MARGIN*3/float(a.base.stats.t.isf(.02, 9))
        self.set_log_q([spread, -spread]*5)
        out = a.score(self.score_root, self.fit_file)
        self.assertEqual(out['H_CR']['family_size'], 4)
        for value in out['cells'].values():
            self.assertAlmostEqual(value['Q']['p_tost'], .02, places=7)
            self.assertAlmostEqual(value['Q']['holm_p'], .08, places=7)
            self.assertEqual(value['Q']['classification'], 'inconclusive')

    def test_missing_round_and_partial_fit_require_explicit_opt_in(self):
        tid = self.score_plan['trials'][0]['trial_id']
        write_ledger(self.score_root, [row for row in self.score_rows if row['trial_id'] != tid])
        with self.assertRaisesRegex(ValueError, 'missing trials'):
            a.score(self.score_root, self.fit_file)
        out = a.score(self.score_root, self.fit_file, allow_partial=True)
        self.assertTrue(out['partial'])
        self.assertEqual(len(out['missing_units']), 1)
        self.assertEqual(out['cells'][a.DEFAULT_CELLS[0]]['rounds_used'], list(range(2, 11)))
        self.assertNotEqual(out['H_CR']['verdict'], 'supported')
        self.assertIn('PARTIAL DATA', a.tables(out))
        tid = self.fit_plan['trials'][0]['trial_id']
        write_ledger(self.fit_root, [row for row in self.fit_rows if row['trial_id'] != tid])
        with self.assertRaisesRegex(ValueError, 'missing trials'):
            a.fit(self.fit_root)
        partial = a.fit(self.fit_root, allow_partial=True)
        self.assertTrue(partial['partial'])
        write_json(self.fit_file, partial)
        with self.assertRaisesRegex(ValueError, 'partial fit'):
            a.score(self.score_root, self.fit_file)
        self.assertTrue(a.score(self.score_root, self.fit_file, allow_partial=True)['fit_partial'])

    def test_zero_commits_and_undefined_hold_are_metric_exclusions(self):
        spec = self.score_plan['trials'][0]
        self.change_result(self.score_root, spec, lambda r: r['operations'].update(write_ops_completed_in_window=0))
        second = self.score_plan['trials'][2]
        self.change_result(self.score_root, second, lambda r: r['sync_instrumentation'].update(read_critical_section_nanos={}))
        third = self.score_plan['trials'][4]
        self.change_result(self.score_root, third, lambda r: r.update(sync_instrumentation=None))
        out = a.score(self.score_root, self.fit_file)
        self.assertFalse(out['partial'])
        self.assertEqual([v['round'] for v in out['excluded_rounds']], [1, 2, 3])
        self.assertIn('zero commits', out['excluded_rounds'][0]['reasons'][0])
        self.assertIn('undefined', out['excluded_rounds'][1]['reasons'][0])
        self.assertEqual(out['cells'][spec['cell']]['Q']['n'], 7)

    def test_latest_failure_and_unfinished_attempt_override_stale_success(self):
        tid = self.score_plan['trials'][0]['trial_id']
        retry = [dict(row, attempt=2, status='STARTED' if row['event'] == 'STARTED' else 'FAILED',
                      exit_code=-1 if row['event'] == 'STARTED' else 1)
                 for row in self.score_rows if row['trial_id'] == tid]
        write_ledger(self.score_root, self.score_rows+retry)
        out = a.score(self.score_root, self.fit_file)
        self.assertFalse(out['partial'])
        self.assertEqual(out['failed_trials'], [tid])
        self.assertEqual(len(out['dropped_units']), 1)
        self.assertEqual(out['cells'][a.DEFAULT_CELLS[0]]['Q']['n'], 9)
        write_ledger(self.score_root, self.score_rows+retry[:1])
        with self.assertRaisesRegex(ValueError, 'missing trials'):
            a.score(self.score_root, self.fit_file)

    def test_refit_and_outside_hold_are_descriptive(self):
        self.set_log_q([0]*10)
        out = a.score(self.score_root, self.fit_file)
        for r in a.READERS:
            self.assertEqual(out['c_refitted'][str(r)]['c'], CONSTANTS[str(r)])
        spec = self.score_plan['trials'][0]
        self.change_result(self.score_root, spec, lambda r: r['sync_instrumentation']['read_critical_section_nanos']['A'].update(mean_nanos=1e9))
        out = a.score(self.score_root, self.fit_file)
        self.assertFalse(out['cells'][spec['cell']]['hold_inside_fitted_range'])
        self.assertEqual(out['cells'][spec['cell']]['Q']['n'], 10)
        self.assertIn('outside the fitted range', out['paper_use_sentence'])

    def test_custom_cells_are_exploratory_and_multiwriter_is_rejected(self):
        out = a.score(self.score_root, self.fit_file, cells=a.DEFAULT_CELLS[:2])
        self.assertTrue(out['exploratory'])
        self.assertNotIn('H_CR', out)
        self.assertEqual(out['exploratory_rule_check']['family_size'], 2)
        altered = copy.deepcopy(self.score_plan)
        altered['trials'][0]['writer_concurrency'] = 2
        write_json(self.score_root/'plan.json', altered)
        with self.assertRaisesRegex(ValueError, 'one writer'):
            a.score(self.score_root, self.fit_file)

    def test_bad_envelopes_artifacts_and_fit_fail_closed(self):
        spec = self.score_plan['trials'][0]
        path = self.score_root/'trials'/f"{spec['trial_id']}_a1.json"
        original = a.load_json(path)
        for change in (lambda t: t.update(cell='wrong'),
                       lambda t: t['result']['config'].update(reader_concurrency=16),
                       lambda t: t['result']['operations'].update(validation_error_count=1),
                       lambda t: t['result']['timestamps'].update(measured_window_ns=0)):
            value = copy.deepcopy(original); change(value); write_json(path, value)
            with self.assertRaises(ValueError):
                a.score(self.score_root, self.fit_file)
        path.unlink()
        with self.assertRaisesRegex(ValueError, 'missing SUCCESS artifact'):
            a.score(self.score_root, self.fit_file, allow_partial=True)

    def test_cli_outputs_are_byte_identical_and_print_fit_sha256(self):
        outputs = []
        for index in range(2):
            outdir = self.root/f'out{index}'
            run = subprocess.run([sys.executable, str(HERE/'x_cycle_rule.py'), 'fit', '--data-dir', str(self.fit_root),
                                  '--output-dir', str(outdir)], text=True, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            fitfile = outdir/'x_cycle_rule_fit.json'
            self.assertIn(hashlib.sha256(fitfile.read_bytes()).hexdigest(), run.stdout)
            run = subprocess.run([sys.executable, str(HERE/'x_cycle_rule.py'), 'score', '--data-dir', str(self.score_root),
                                  '--fit', str(fitfile), '--output-dir', str(outdir)], text=True, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            outputs.append({p.name: p.read_bytes() for p in outdir.iterdir()})
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(set(outputs[0]), {'x_cycle_rule_fit.json', 'x_cycle_rule_results.json', 'x_cycle_rule_tables.md'})


if __name__ == '__main__':
    unittest.main()
