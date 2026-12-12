"""Synthetic fixtures shared by the lowdose/delaymode tests; no trial execution."""
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
import shutil
import uuid

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location('locks_fixtures', HERE/'test_x_locks_analyze.py')
fixtures = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fixtures)
write_json, write_ledger = fixtures.write_json, fixtures.write_ledger


def result(module, spec, read_ratio=None, q=None):
    entry, treatment = module.DESIGN.split(spec['cell'])
    k, r = spec['triplet'], spec['reader_concurrency']
    if q is None:
        q = 1 if treatment == 'inline' else 2
    if read_ratio is None:
        read_ratio = (.98 if treatment == 'inline' else 1.2) if module.DESIGN.name == 'lowdose' else (
            1.2 if treatment == 'd0200_spin' else .8)
        read_ratio *= math.exp(.002*(k-(module.DESIGN.rounds+1)/2)/module.DESIGN.rounds)
    reads = r*4000*q
    if spec['arm'] == 'AMIN':
        reads /= read_ratio
    out = fixtures.result(spec, commits=4000 if spec['arm'] == 'A' else 10000, reads=round(reads))
    out['sync_instrumentation']['read_critical_section_nanos'] = dict(read=dict(count=round(reads), mean_nanos=100000))
    return out


def fixture(module, root):
    (root/'trials').mkdir()
    design = module.DESIGN
    plan = dict(campaign_id=design.campaign, master_seed=design.seed, settle_ms=20000,
                cells=[dict(id=c, spec=dict(design.nominal(c), cell=c, schema='i7.trial-spec.v1')) for c in design.cells], trials=[])
    rows, clock = [], datetime(2026, 11, 14, tzinfo=timezone.utc)
    for k in range(1, design.rounds+1):
        for entry in design.entries:
            for pos, (treatment, arm) in enumerate(design.runs):
                cell = entry+'_'+treatment
                tid = f'{cell}_t{k:02d}_{arm}'
                h = hashlib.sha256(f'{design.seed}|{entry}|{k}'.encode()).digest()
                s = dict(design.nominal(cell), schema='i7.trial-spec.v1', cell=cell, trial_id=tid, triplet=k,
                         arm=arm, seed=int.from_bytes(h[:8], 'big', signed=True), order_position=pos+1,
                         runlist_position=len(plan['trials'])+1)
                plan['trials'].append(s)
                t = dict(schema='i7.trial.v1', status='SUCCESS', trial_id=tid, block='X1', cell=cell,
                         triplet=k, arm=arm, spec=copy.deepcopy(s), runtime=dict(exe_sha256='a'*64), result=result(module, s))
                write_json(root/'trials'/f'{tid}_a1.json', t)
                clock += timedelta(seconds=20)
                rows.append(dict(event='STARTED', trial_id=tid, attempt=1, status='STARTED', exit_code=-1, start_utc=clock.isoformat()))
                clock += timedelta(seconds=12.5)
                rows.append(dict(event='FINISHED', trial_id=tid, attempt=1, status='SUCCESS', exit_code=0, end_utc=clock.isoformat()))
    write_json(root/'plan.json', plan)
    write_ledger(root, rows)
    write_json(root/'platform.json', dict(campaign_id=design.campaign, runner_sha256='a'*64,
               plan_sha256=hashlib.sha256((root/'plan.json').read_bytes()).hexdigest(), git_head='synthetic-revision'))
    return plan, rows


class ArtifactChecks:
    def setUp(self):
        work = HERE.parents[2]/'_work'
        work.mkdir(exist_ok=True)
        self.root = work/('test_x_entry_'+uuid.uuid4().hex)
        self.root.mkdir()
        self.root.resolve().relative_to(work.resolve())
        self.addCleanup(shutil.rmtree, self.root)
        self.plan, self.rows = fixture(self.module, self.root)

    def change(self, spec, **kw):
        path = self.root/'trials'/f"{spec['trial_id']}_a1.json"
        value = json.loads(path.read_text())
        value['result'] = result(self.module, spec, **kw)
        write_json(path, value)

    def test_supported_descriptions_and_determinism(self):
        a = self.module
        out = a.analyze(self.root)
        for name in self.predictions:
            self.assertEqual(out[name]['verdict'], 'supported', name)
            for stat in out[name]['settings'].values():
                self.assertIn('p_raw', stat)
                self.assertIn('holm_p', stat)
        self.assertEqual(out['counts']['successful'], len(self.plan['trials']))
        self.assertEqual(out['bootstrap_seed'], a.SEED)
        self.assertEqual(out['bootstrap_resamples'], 10000)
        self.assertEqual(out['gaps']['min_ms'], 20000)
        self.assertEqual(out, a.analyze(self.root))
        self.assertEqual(out['outcome_exclusions'], [])
        for c in out['cells'].values():
            self.assertEqual(c['S']['n'], a.DESIGN.rounds)
            self.assertEqual(c['read_ratio_A_AMIN']['n'], a.DESIGN.rounds)
            for arm in a.ARMS:
                for metric in a.common.METRICS:
                    self.assertEqual(c['arms'][arm][metric]['n'], a.DESIGN.rounds)
        self.assertEqual(len(out['path_or_method_ratios']), len(a.ENTRIES))
        json.dumps(out, allow_nan=False)

    def test_missing_and_complete_unit_drop(self):
        a = self.module
        tid = self.plan['trials'][0]['trial_id']
        write_ledger(self.root, [e for e in self.rows if e['trial_id'] != tid])
        with self.assertRaisesRegex(ValueError, 'missing trials'):
            a.analyze(self.root)
        out = a.analyze(self.root, True)
        self.assertTrue(out['partial'])
        self.assertEqual(len(out['missing_units']), 1)
        self.assertEqual(len(out['dropped_units']), 1)
        for t in a.TREATMENTS:
            self.assertEqual(out['cells'][a.ENTRIES[0]+'_'+t]['complete_rounds'], list(range(2, a.DESIGN.rounds+1)))
        self.assertNotEqual(out[self.predictions[0]]['verdict'], 'supported')
        self.assertIn('PARTIAL DATA', a.tables(out))

    def test_retry_failure_is_authoritative_and_not_partial(self):
        a = self.module
        tid = self.plan['trials'][0]['trial_id']
        retry = [dict(e, attempt=2, status='FAILED', exit_code=1) for e in self.rows if e['trial_id'] == tid]
        clock = datetime.fromisoformat(self.rows[-1]['end_utc'])+timedelta(seconds=20)
        retry[0].update(status='STARTED', exit_code=-1, start_utc=clock.isoformat())
        retry[1]['end_utc'] = (clock+timedelta(seconds=12.5)).isoformat()
        write_ledger(self.root, self.rows+retry)
        out = a.analyze(self.root)
        self.assertFalse(out['partial'])
        self.assertEqual(out['failed_trials'], [tid])
        self.assertNotIn(tid, out['trials'])
        self.assertEqual(len(out['dropped_units']), 1)
        self.assertEqual(len(out['failed_attempts_detail']), 1)
        # Other successful observations in this dropped unit stay visible.
        self.assertIn(self.plan['trials'][1]['trial_id'], out['trials'])
        write_ledger(self.root, [dict(e, status='FAILED', exit_code=1) if e['trial_id'] == tid and e['event'] == 'FINISHED' else e for e in self.rows])
        with self.assertRaisesRegex(ValueError, 'missing trials'):
            a.analyze(self.root)
        self.assertEqual(a.analyze(self.root, True)['pending_retry'], [tid])

    def test_plan_and_envelope_fail_closed(self):
        a = self.module
        for edit in (lambda p: p.update(settle_ms=0), lambda p: p['trials'][0].update(seed=0),
                     lambda p: p['trials'][0].update(arm='B'), lambda p: p['trials'][0].update(diag_trace=True),
                     lambda p: p['trials'][0].update(read_delay_mode='sleep'),
                     lambda p: p['trials'][0].update(lock_policy='readerpref'),
                     lambda p: p['trials'][0].update(compaction_trigger_interval_ms=250),
                     lambda p: p['trials'][0].update(write_key_domain='shadow')):
            plan = copy.deepcopy(self.plan); edit(plan)
            with self.assertRaises(ValueError):
                a.validate_plan(plan)
        path = self.root/'trials'/f"{self.plan['trials'][0]['trial_id']}_a1.json"
        original = json.loads(path.read_text())
        for edit in (lambda t: t['spec'].update(seed=0),
                     lambda t: t['result']['config'].update(read_delay_mode='sleep'),
                     lambda t: t['result']['operations'].update(error_ops_count=1),
                     lambda t: t['result']['transaction_ledger']['writes'].update(attempted=1),
                     lambda t: t['result']['lsm_diagnostics'].update(measured_compactions=1),
                     lambda t: t['result'].update(git_revision='other')):
            value = copy.deepcopy(original); edit(value); write_json(path, value)
            with self.assertRaises(ValueError):
                a.analyze(self.root)
        path.unlink()
        with self.assertRaisesRegex(ValueError, 'missing SUCCESS artifact'):
            a.analyze(self.root, True)

    def test_zero_write_rule_applies_to_every_run_in_unit(self):
        a = self.module
        s = self.plan['trials'][0]
        path = self.root/'trials'/f"{s['trial_id']}_a1.json"
        t = json.loads(path.read_text())
        t['result'] = fixtures.result(s, commits=0, reads=10000)
        t['result']['sync_instrumentation']['read_critical_section_nanos'] = {}
        write_json(path, t)
        out = a.analyze(self.root)
        self.assertEqual(out['trials'][s['trial_id']]['W'], 0)
        self.assertIsNone(out['trials'][s['trial_id']]['q'])
        self.assertIsNone(out['trials'][s['trial_id']]['write_p99'])
        self.assertEqual(out['counts']['failed'], 0)
        for treatment in a.TREATMENTS:
            cs = out['cells'][a.ENTRIES[0]+'_'+treatment]
            self.assertEqual(cs['S']['zero_adjusted_rounds'], [1])
        band_name = 'H_LD4' if a.DESIGN.name == 'lowdose' else 'H_DM2'
        self.assertNotEqual(out[band_name]['verdict'], 'supported')
        # Compare a nonzero run in the same unit: both sides get +.1.
        last = a.TREATMENTS[-1]
        cs = out['cells'][a.ENTRIES[0]+'_'+last]
        self.assertAlmostEqual(cs['S']['log_values'][0], math.log(400.1/1000.1))
        json.dumps(out, allow_nan=False)

    def test_cli_outputs_are_byte_deterministic(self):
        outputs = []
        for i in range(2):
            directory = self.root/f'analysis{i}'
            run = subprocess.run([sys.executable, str(HERE/f'x_{self.module.DESIGN.name}_analyze.py'),
                                  '--data-dir', str(self.root), '--output-dir', str(directory)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            outputs.append({p.name: p.read_bytes() for p in directory.iterdir()})
        self.assertEqual(outputs[0], outputs[1])
        name = self.module.DESIGN.name
        self.assertEqual(set(outputs[0]), {f'x_{name}_results.json', f'x_{name}_tables.md'})
