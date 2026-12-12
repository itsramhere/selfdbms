"""CloudLab campaign analyses on synthetic artifacts only; never launches trials."""
import copy
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import importlib.util
import math
from pathlib import Path
import shutil
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, HERE/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


a, lf = sibling('x_cloudlab_analyze'), sibling('test_x_locks_analyze')
WINDOW_S = 10


def phases(spec, q, k, commits, x):
    """Phase stats consistent with a renewal model at ratio x."""
    w = commits/WINDOW_S
    c_ns = 1e9/(k*w)
    h = 1000.
    return dict(read_lock_hold=dict(count=1, mean_ns=h, sd_ns=0), reader_outside_lock=dict(count=1, mean_ns=x*c_ns-h, sd_ns=0),
                read_lock_wait=dict(count=1, mean_ns=1000., sd_ns=0)), dict(
        readers=spec['reader_concurrency'], writers=spec['writer_concurrency'], read_ops_per_sec=q*spec['reader_concurrency']*w,
        write_ops_per_sec=w, q=q, k=k, writer_share_cv=0)


def trace_file(path, readers, windows=50):
    rows = ['op,worker,seq,start,lock_enter,lock_acquired,lock_released,io_start,io_end,io_busy,io_blocks,'
            'validated,wal_write_done,wal_sync_done,applied,flush_enter,flush_acquired,flush_released,done']
    for i in range(windows+1):
        t = 1000*(i+1)
        rows.append(f'w,0,{i},0,{t-1},{t},{t+10},,,,,{t},{t},{t},{t},,,,{t+10}')
        if i < windows:
            rows += [f'r,{r},{i},0,{t+19},{t+20+r},{t+30+r},,,0,0,,,,,,,,{t+31+r}' for r in range(readers)]
    data = gzip.compress(('\n'.join(rows)+'\n').encode())
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


class Campaign:
    """Builds one synthetic campaign. q_of(spec) gives each trial's true q."""

    def __init__(self, root, design, q_of, read_ratio_of=lambda s: 1.25):
        self.root, self.design = root, design
        (root/'trials').mkdir()
        plan = dict(campaign_id=design.campaign, master_seed=design.seed, settle_ms=5000,
                    cells=[dict(id=c, spec=dict(design.nominal(c), cell=c, schema='i7.trial-spec.v1')) for c in design.cells], trials=[])
        rows, clock = [], datetime(2026, 12, 12, tzinfo=timezone.utc)
        for k in range(1, design.rounds+1):
            for entry in design.entries:
                for pos, (t, arm) in enumerate(design.runs):
                    cell = entry+'_'+t
                    tid = f'{cell}_t{k:02d}_{arm}'
                    h = hashlib.sha256(f'{design.seed}|{entry}|{k}'.encode()).digest()
                    s = dict(design.nominal(cell), schema='i7.trial-spec.v1', cell=cell, trial_id=tid, triplet=k, arm=arm,
                             seed=int.from_bytes(h[:8], 'big', signed=True), order_position=pos+1,
                             runlist_position=len(plan['trials'])+1)
                    s = {key: v for key, v in s.items() if v != a.DEFAULTS.get(key, object())}  # Go omits defaults
                    plan['trials'].append(s)
                    noise = math.exp(.002*(k-(design.rounds+1)/2)/design.rounds)
                    commits = 4000 if arm == 'A' else 10000
                    q = q_of(dict(a.DEFAULTS, **s))*(noise if arm == 'AMIN' else 1)
                    reads = round(q*s['reader_concurrency']*commits)
                    res = lf.result(dict(s), commits=commits, reads=reads)
                    res['sync_instrumentation']['read_critical_section_nanos'] = dict(read=dict(count=reads, mean_nanos=1000))
                    if s.get('phase_stats') or s.get('trace_phases'):
                        kk = 1 if s.get('inline_flush_check') else 2
                        x = .1 if arm == 'A' else 2.5
                        res['phase_stats'], res['coupling'] = phases(s, reads/(s['reader_concurrency']*commits), kk, commits, x)
                        res['per_writer'] = [dict(worker=w, completed_in_window=commits//s['writer_concurrency'],
                                                  write_ops_per_sec=commits/WINDOW_S/s['writer_concurrency'],
                                                  latency_write_nanos=dict(p50_nanos=1000, p99_nanos=5000))
                                             for w in range(s['writer_concurrency'])]
                    if s.get('trace_phases'):
                        name = f'{tid}_a1_phases.csv.gz'
                        res['phase_trace'] = dict(file=name, sha256=trace_file(root/'trials'/name, s['reader_concurrency']),
                                                  ring_capacity=65536, reads=1, writes=1, overwritten=0)
                    t_env = dict(schema='i7.trial.v1', status='SUCCESS', trial_id=tid, block='X1', cell=cell, triplet=k,
                                 arm=arm, spec=copy.deepcopy(s), runtime=dict(exe_sha256='a'*64), result=res)
                    lf.write_json(root/'trials'/f'{tid}_a1.json', t_env)
                    clock += timedelta(seconds=20)
                    rows.append(dict(event='STARTED', trial_id=tid, attempt=1, status='STARTED', exit_code=-1, start_utc=clock.isoformat()))
                    clock += timedelta(seconds=12.5)
                    rows.append(dict(event='FINISHED', trial_id=tid, attempt=1, status='SUCCESS', exit_code=0, end_utc=clock.isoformat()))
        lf.write_json(root/'plan.json', plan)
        lf.write_ledger(root, rows)
        lf.write_json(root/'platform.json', dict(campaign_id=design.campaign, runner_sha256='a'*64,
                      plan_sha256=hashlib.sha256((root/'plan.json').read_bytes()).hexdigest(), git_head='synthetic-revision'))


def coupled_q(s):
    """CoarseLock q = k; Lease q follows the renewal model at x = 2.5 (m = 3)."""
    k = 1 if s['inline_flush_check'] else 2
    return k if s['arm'] == 'A' else k/3


class CloudlabTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def build(self, name, q_of=coupled_q):
        root = self.tmp/name
        root.mkdir()
        Campaign(root, a.DESIGNS[name], q_of)
        return a.analyze(root, name)

    def test_coupling_supported_when_q_equals_k(self):
        out = self.build('clcoupling')
        self.assertEqual(out['H_CA1']['verdict'], 'supported')
        self.assertEqual(out['H_CA4']['verdict'], 'supported')
        self.assertEqual(out['H_CA1']['planned'], 16)
        self.assertEqual(out['H_CA2']['planned'], 6)
        self.assertEqual(out['H_CA3']['planned'], 4)
        for v in out['H_CA1']['settings'].values():
            self.assertEqual(v['family_size'], 16)

    def test_coupling_fails_when_q_breaks(self):
        out = self.build('clcoupling', q_of=lambda s: 3 if s['arm'] == 'A' else coupled_q(s))
        self.assertEqual(out['H_CA1']['verdict'], 'not_supported')
        self.assertEqual(out['H_CA4']['verdict'], 'not_supported')

    def test_writers_boundary(self):
        out = self.build('clwriters', q_of=lambda s: 2.6 if s['arm'] == 'A' and s['writer_concurrency'] == 8
                         and not s['inline_flush_check'] else coupled_q(s))
        self.assertEqual(out['coupling_boundary_writers'], 8)
        self.assertEqual(out['H_CD1']['verdict'], 'not_supported')
        self.assertEqual(len(next(iter(v for k, v in out['per_writer'].items() if 'CD_w8' in k))), 8)

    def test_nvme(self):
        out = self.build('clnvme')
        self.assertEqual(out['H_CE1']['verdict'], 'supported')
        self.assertEqual(out['H_CE3']['planned'], 8)

    def test_trace_neutral_and_admission(self):
        out = self.build('cltrace')
        self.assertEqual(out['H_CB1']['verdict'], 'supported')
        self.assertEqual(out['H_CB2']['verdict'], 'supported')
        self.assertTrue(out['trace_descriptive'])

    def test_repeat_flag_is_diagnostic_only(self):
        root = self.tmp/'cltrace'
        root.mkdir()
        Campaign(root, a.DESIGNS['cltrace'], coupled_q)
        env_path = root/'trials'/'CB_r04_d0020_traced_t01_A_a1.json'
        env = lf.json.loads(env_path.read_text())
        rows = ['op,worker,seq,start,lock_enter,lock_acquired,lock_released,io_start,io_end,io_busy,io_blocks,'
                'validated,wal_write_done,wal_sync_done,applied,flush_enter,flush_acquired,flush_released,done']
        for i in range(51):
            t = 1000*(i+1)
            rows.append(f'w,0,{i},0,{t-1},{t},{t+10},,,,,{t},{t},{t},{t},,,,{t+10}')
            if i < 50:  # every reader reads twice per window: repeat_share = 0.5
                rows += [f'r,{r},{i},0,{t+19},{t+20+r+d},{t+30+r+d},,,0,0,,,,,,,,{t+31+r+d}' for r in range(4) for d in (0, 50)]
        data = gzip.compress(('\n'.join(rows)+'\n').encode())
        (root/'trials'/env['result']['phase_trace']['file']).write_bytes(data)
        env['result']['phase_trace']['sha256'] = hashlib.sha256(data).hexdigest()
        lf.write_json(env_path, env)
        out = a.analyze(root, 'cltrace')
        diag = out['repeat_diagnostic']
        cell = diag['cells']['CB_r04_d0020_A']
        self.assertEqual(cell['flagged'], ['CB_r04_d0020_traced_t01_A'])
        self.assertAlmostEqual(cell['max'], 0.5)
        self.assertEqual(len(cell['a_trace_unflagged']), a.DESIGNS['cltrace'].rounds - 1)
        # The flagged trial stays in the primary test; the unflagged rerun is a sensitivity analysis.
        self.assertEqual(out['H_CB2']['settings']['CB_r04_d0020']['n'], a.DESIGNS['cltrace'].rounds)
        self.assertEqual(out['H_CB2']['verdict'], 'supported')
        self.assertEqual(diag['H_CB2_unflagged_sensitivity']['settings']['CB_r04_d0020']['n'], a.DESIGNS['cltrace'].rounds - 1)

    def test_model_fit_scores_both_predictors_on_same_trials(self):
        out = self.build('clcoupling')
        fit = out['H_CA4_fit']
        self.assertEqual((fit['primary'], fit['secondary']), ('step', 'smooth'))
        step, smooth = fit['predictors']['step']['scored'], fit['predictors']['smooth']['scored']
        self.assertEqual(step['n'], smooth['n'])
        self.assertEqual(step['n'], fit['scored_n'])
        self.assertLess(step['max_abs_relative_error'], .01)
        for key in ('mae', 'mape', 'rmse', 'max_abs_error'):
            self.assertIsNotNone(smooth[key])
        self.assertEqual(set(fit['residuals_by_distance']), {'x<0.5', 'd[0.25,0.50)'})
        self.assertEqual(set(fit['sensitivity']), {f'{p}@{t}' for p in ('step', 'smooth') for t in ('0.15', '0.10', '0.20')})
        self.assertEqual(fit['sensitivity']['step@0.10']['cells_passing'], 32)
        cell = out['H_CA4']['settings']['CA_r04_d0020_second_AMIN']
        self.assertEqual(cell['predictors']['step']['ci_class'], 'inside')
        self.assertEqual(set(cell['predictors']['step']['sensitivity']), {'0.10', '0.20'})

    def test_boundary_trials_are_excluded_for_both_predictors(self):
        rec = lambda q, qh, qs, b: dict(q=q, q_hat=qh, q_hat_smooth=qs, boundary=b)
        records = dict(t1=rec(1.0, 1.0, 0.8, False), t2=rec(1.0, 2.0, 1.0, True), t3=rec(1.0, 1.1, 0.9, False))
        complete = {k: {('second', 'A'): t} for k, t in enumerate(records, 1)}
        cell = a.model_cell(complete, records, 'second', 'A')
        self.assertEqual((cell['n'], cell['boundary_n'], cell['n_trials']), (2, 1, 3))
        self.assertAlmostEqual(cell['predictors']['step']['mean_error'], .05)
        self.assertAlmostEqual(cell['predictors']['smooth']['mean_error'], -.15)
        self.assertTrue(cell['supported'])
        self.assertEqual(cell['predictors']['smooth']['sensitivity'], {'0.10': False, '0.20': True})
        self.assertEqual(cell['predictors']['step']['all_trials']['n'], 3)
        none = a.model_cell({1: {('second', 'A'): 't2'}}, records, 'second', 'A')
        self.assertIsNone(none['supported'])

    def test_zero_settle_is_omitted_by_go_and_accepted(self):
        design = a.DESIGNS['clnvme']
        root = self.tmp/'clnvme'
        root.mkdir()
        Campaign(root, design, coupled_q)
        plan = lf.json.loads((root/'plan.json').read_text())
        plan.pop('settle_ms')
        design.validate_plan(plan)
        self.assertEqual(plan['settle_ms'], 0)

    def test_driver_data_dir_is_not_a_treatment(self):
        # The plan carries data_dir ''; xcampaign writes each attempt's directory into the artifact.
        d = a.DESIGNS['clnvme']
        expected = dict(d.nominal('CE_r04_second'), data_dir='')
        d.check_spec(dict(expected, data_dir='/scratch/CE_r04_second_t01_A_a1'), expected, 'ctx')
        with self.assertRaises(ValueError):
            d.check_spec(dict(expected, reader_concurrency=5), expected, 'ctx')

    def test_trace_hash_is_checked(self):
        root = self.tmp/'cltrace'
        root.mkdir()
        Campaign(root, a.DESIGNS['cltrace'], coupled_q)
        victim = next((root/'trials').glob('*_phases.csv.gz'))
        victim.write_bytes(gzip.compress(b'op\n'))
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            a.analyze(root, 'cltrace')

    def test_unplanned_treatment_rejected(self):
        root = self.tmp/'clnvme'
        root.mkdir()
        Campaign(root, a.DESIGNS['clnvme'], coupled_q)
        path = next((root/'trials').glob('CE_r04_second_t01_A_a1.json'))
        env = lf.json.loads(path.read_text())
        env['spec']['reader_delay_us'] = 20
        lf.write_json(path, env)
        with self.assertRaises(ValueError):
            a.analyze(root, 'clnvme')


if __name__ == '__main__':
    unittest.main()
