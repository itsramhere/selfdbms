"""Second CloudLab session analyses (F, H) on synthetic artifacts only; never launches trials."""
import copy
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import importlib.util
import math
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, HERE/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


a = sibling('x_cloudlab2_analyze')
tc = sibling('test_x_cloudlab_analyze')
helpers = sibling('test_x_settled_analyze')
HEADER = ('op,worker,seq,start,lock_enter,lock_acquired,lock_released,io_start,io_end,io_busy,io_blocks,'
          'validated,wal_write_done,wal_sync_done,applied,flush_enter,flush_acquired,flush_released,done')


def write_trace(path, readers, windows=40, steal=False):
    """One commit and one flush-check acquisition per cycle, each opening a window.

    Every reader reads once per window (long read, one block). With steal, in each
    window opened by a commit, reader 0 first does a short read (no block) and
    then a second read entered after the flush check entered, and the last reader
    reads nothing: the count per window stays r, the distinct share falls.
    """
    rows, seq = [HEADER], 0
    for i in range(windows):
        base = 10000*(i+1)
        commit, flush = base, base+5000
        rows.append(f'w,0,{i},0,{commit-5},{commit},{commit+10},,,,,{commit},{commit},{commit},{commit},'
                    f'{commit+11},{flush},{flush+10},{flush+10}')
        for opening, closing_enter in ((commit, commit+11), (flush, base+10000-5)):
            for r in range(readers):
                t = opening+100+r*10
                if steal and opening == commit and r == readers-1:
                    continue
                if steal and opening == commit and r == 0:
                    rows.append(f'r,0,{seq},0,{t-1},{t},{t+1},,,0,0,,,,,,,,{t+2}')
                    seq += 1
                    t2 = max(t+5, closing_enter+1)
                    rows.append(f'r,0,{seq},0,{t2},{t2+1},{t2+40},{t2+2},{t2+39},37,1,,,,,,,,{t2+41}')
                    seq += 1
                    continue
                rows.append(f'r,{r},{seq},0,{t-1},{t},{t+40},{t+1},{t+39},38,1,,,,,,,,{t+41}')
                seq += 1
    rows.append(f'w,0,{windows},0,{10000*(windows+1)-5},{10000*(windows+1)},{10000*(windows+1)+10},,,,,,,,,,,,')
    data = gzip.compress(('\n'.join(rows)+'\n').encode())
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


class IdentMeasureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_regular_trace(self):
        p = self.tmp/'t.csv.gz'
        write_trace(p, 4)
        m = a.ident_measures(p, 4)
        self.assertEqual(m['windows'], 80)
        self.assertAlmostEqual(m['a_count'], 1.0, places=2)
        self.assertEqual(m['a_distinct'], a.qm.trace_admission(p, 4)[0])
        self.assertEqual(m['repeats'], 0)
        self.assertEqual(m['repeat_share'], 0)
        self.assertIsNone(m['repeat_prev_short_share'])

    def test_stealing_trace(self):
        p = self.tmp/'s.csv.gz'
        write_trace(p, 4, steal=True)
        m = a.ident_measures(p, 4)
        frozen_a, frozen_repeat = a.qm.trace_admission(p, 4)
        self.assertEqual(m['a_distinct'], frozen_a)
        self.assertAlmostEqual(m['repeat_share'], frozen_repeat)
        # Each commit-opened window: 4 reads by 3 readers; flush-opened windows: 4 by 4.
        self.assertAlmostEqual(m['a_count'], 1.0, places=2)
        self.assertAlmostEqual(m['a_distinct'], 7/8, places=2)
        self.assertEqual(m['repeat_prev_short_share'], 1.0)
        self.assertEqual(m['repeat_pending_share'], 1.0)
        self.assertGreater(m['repeat_share_after_commit'], .2)
        self.assertEqual(m['repeat_share_after_flush'], 0)
        self.assertAlmostEqual(m['short_share'], 1/8, places=2)


def ident_trace_file(path, readers, windows=50):
    return write_trace(path, readers, windows, steal='_go_' in path.name and path.name.endswith('_A_a1_phases.csv.gz'))


class IdentCampaignTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.saved = tc.trace_file
        tc.trace_file = ident_trace_file
        self.addCleanup(setattr, tc, 'trace_file', self.saved)

    def build(self, q_of=tc.coupled_q):
        root = self.tmp/'clident'
        root.mkdir()
        tc.Campaign(root, a.IDENT, q_of)
        return a.analyze_ident(root)

    def test_plan_dimensions(self):
        self.assertEqual(len(a.IDENT.cells), 12)
        self.assertEqual(a.IDENT.rounds*len(a.IDENT.entries)*len(a.IDENT.runs), 360)
        n = a.IDENT.nominal('CI_r16_d0200_phasefair')
        self.assertEqual((n['reader_concurrency'], n['reader_delay_us'], n['lock_policy'], n['trace_phases']),
                         (16, 200, 'phasefair', True))
        self.assertEqual(a.IDENT.nominal('CI_r04_d0000_go')['lock_policy'], '')

    def test_stealing_under_go_only(self):
        out = self.build()
        self.assertEqual(out['H_I1']['planned'], 8)
        self.assertEqual(out['H_I1']['verdict'], 'supported')
        self.assertEqual(out['H_I2']['verdict'], 'supported')
        self.assertEqual(out['H_I3']['verdict'], 'supported')
        self.assertEqual(out['H_I4']['verdict'], 'supported')
        self.assertEqual(set(out['d0_exploratory']), {'CI_r04_d0000', 'CI_r16_d0000'})
        self.assertTrue(all(out['paper_claims'].values()))

    def test_no_stealing_fails_identity_increase(self):
        tc.trace_file = lambda path, readers, windows=50: write_trace(path, readers, windows)
        out = self.build()
        self.assertEqual(out['H_I2']['verdict'], 'supported')
        self.assertEqual(out['H_I3']['verdict'], 'not_supported')
        self.assertEqual(out['H_I4']['verdict'], 'inconclusive')   # no repeats: signature undefined

    def test_unplanned_policy_is_refused(self):
        root = self.tmp/'clident'
        root.mkdir()
        tc.Campaign(root, a.IDENT, tc.coupled_q)
        env = root/'trials'/'CI_r04_d0020_go_t01_A_a1.json'
        doc = a.load_json(env)
        doc['spec']['lock_policy'] = 'phasefair'
        tc.lf.write_json(env, doc)
        with self.assertRaises(ValueError):
            a.analyze_ident(root)


def memhold_fixture(root, capacity_of, sync_extra=0.):
    """R = C * free (times sync_extra on sync cells); free from the phase means."""
    (root/'trials').mkdir()
    plan = dict(campaign_id='X-clmemhold-v1', master_seed=a.F_SEED, settle_ms=20000,
                cells=[dict(id=c, spec=dict(a.f_nominal(c), cell=c, arm='B', schema='i7.trial-spec.v1')) for c in a.F_CELLS],
                trials=[])
    rows, clock = [], datetime(2026, 12, 16, tzinfo=timezone.utc)
    for k in range(1, a.F_ROUNDS+1):
        for c in a.F_CELLS:
            rate, domain, delay = a.f_factors(c)
            tid = f'{c}_t{k:02d}_B'
            h = hashlib.sha256(f'{a.F_SEED}|{c}|{k}'.encode()).digest()
            s = dict(a.f_nominal(c), schema='i7.trial-spec.v1', cell=c, trial_id=tid, triplet=k, arm='B',
                     seed=int.from_bytes(h[:8], 'big', signed=True), order_position=1, runlist_position=len(plan['trials'])+1)
            s = {key: v for key, v in s.items() if not (v == 0 and key in a.mt.settled.OPTIONAL_ZERO)
                 and not (v == '' and key == 'write_key_domain') and not (v is False and key == 'persist_read_histogram')}
            plan['trials'].append(s)
            r = helpers.result(s)
            count = r['stall_diagnostics']['commit_count']
            sync_ns = 50000 if delay is None else 0
            apply_ns = 100+(delay or 0)*1000*(1+.002*k)
            for phase, hist in r['stall_diagnostics']['phase_histograms'].items():
                hist['stats'] = helpers.histogram({'wal_sync': sync_ns, 'apply': apply_ns}.get(phase, 100), count)
            free = 1-count*(sync_ns+apply_ns+200)/1e10
            cap = capacity_of(rate, domain, k)*(sync_extra if delay is None and sync_extra else 1)
            reads = int(cap*free*10)
            r['throughput']['read_ops_per_sec'] = reads/10
            r['operations'].update(read_ops_completed=reads, read_ops_completed_in_window=reads)
            r['latency_read_nanos']['sample_count'] = reads
            for key in ('offered', 'attempted', 'completed_in_window'):
                r['transaction_ledger']['reads'][key] = reads
            share = (.08 if rate == 183 else .30) if domain == 'same' else 0
            r['lsm_diagnostics']['measured_memtable_point_reads'] = int(reads*share)
            t = dict(schema='i7.trial.v1', status='SUCCESS', trial_id=tid, block=s['block'], cell=c, triplet=k,
                     arm='B', spec=copy.deepcopy(s), runtime=dict(exe_sha256='a'*64), result=r)
            helpers.write_json(root/'trials'/f'{tid}_a1.json', t)
            clock += timedelta(seconds=20)
            rows.append(dict(event='STARTED', trial_id=tid, attempt=1, status='STARTED', exit_code=-1, start_utc=clock.isoformat()))
            clock += timedelta(seconds=12.5)
            rows.append(dict(event='FINISHED', trial_id=tid, attempt=1, status='SUCCESS', exit_code=0, end_utc=clock.isoformat()))
    helpers.write_json(root/'plan.json', plan)
    helpers.write_ledger(root, rows)
    helpers.write_json(root/'platform.json', dict(campaign_id=plan['campaign_id'], runner_sha256='a'*64,
                       plan_sha256=hashlib.sha256((root/'plan.json').read_bytes()).hexdigest(), git_head='synthetic-revision',
                       power_scheme='synthetic', selftest=dict(schema='synthetic')))


def memtable_capacity(rate, domain, k):
    noise = 1+.003*math.sin(k)
    return 100000*noise*(1.25 if domain == 'same' and rate == 732 else 1)


class MemholdTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def build(self, capacity_of=memtable_capacity, **kw):
        root = self.tmp/'clmemhold'
        root.mkdir()
        memhold_fixture(root, capacity_of, **kw)
        return a.analyze_memhold(root)

    def test_cells_mirror_go(self):
        self.assertEqual(len(a.F_CELLS), 20)
        self.assertEqual(a.f_nominal('MH_w0732_shadow_d0615')['commit_hold_delay_us'], 615)
        self.assertNotIn('commit_hold_delay_us', a.f_nominal('MH_w0732_shadow_d0000'))
        self.assertTrue(a.f_nominal('MH_w0183_same_sync')['wal_sync'])
        for w in a.F_RATES:
            for x, share in zip(a.F_DELAYS[w], a.F_ADDED_SHARE):
                self.assertAlmostEqual(w*x/1e6, share, delta=.001)

    def test_memtable_model_supported(self):
        out = self.build()
        self.assertTrue(out['H_X']['supported'])
        self.assertTrue(out['H_F1']['supported'])
        self.assertTrue(out['H_F2']['supported'])
        self.assertTrue(out['H_F3']['supported'])
        self.assertAlmostEqual(out['H_F3']['ratio_of_ratios'], 1.25, places=3)
        self.assertTrue(out['H_F4']['supported'])
        self.assertTrue(all(out['paper_claims'].values()))

    def test_rate_cost_on_shadow_fails_f2(self):
        out = self.build(lambda w, d, k: memtable_capacity(w, d, k)*(.80 if w == 732 else 1))
        self.assertFalse(out['H_F2']['supported'])
        self.assertTrue(out['H_F3']['supported'])
        self.assertFalse(out['paper_claims']['memtable_explanation'])

    def test_sync_costs_more_than_hold_fails_f4(self):
        out = self.build(sync_extra=.80)
        self.assertFalse(out['H_F4']['supported'])
        self.assertTrue(out['H_F1']['supported'])

    def test_unplanned_delay_is_refused(self):
        root = self.tmp/'clmemhold'
        root.mkdir()
        memhold_fixture(root, memtable_capacity)
        env = root/'trials'/'MH_w0183_same_d0000_t01_B_a1.json'
        doc = a.load_json(env)
        doc['spec']['commit_hold_delay_us'] = 820
        helpers.write_json(env, doc)
        with self.assertRaises(ValueError):
            a.analyze_memhold(root)


PLAN_HASHES = dict(clmemhold='047377b7936a9af33aa454c191fea53c2b0050f06fd83ba0180974a77c18dbc4',
                   clident='638c57b28a4c576daccd805c31859dcce1b0f8cf46edd399bbc74f458f1e2dd4')


@unittest.skipUnless(shutil.which('go'), 'Go toolchain not on PATH')
class GoPlanTests(unittest.TestCase):
    """The driver's real plans pass this module's plan validators."""

    def test_driver_plans_validate(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        repo = HERE.parents[2]
        subprocess.run(['go', 'test', '-count=1', '-run', 'TestCloudlab2PlanHashes', './research/experiments/phase_i7/cmd/xcampaign'],
                       cwd=repo, check=True, capture_output=True, env=dict(os.environ, XC2_PLAN_DIR=str(tmp)))
        for name, digest in PLAN_HASHES.items():
            raw = (tmp/f'{name}.plan.json').read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
        specs, groups = a.f_validate_plan(a.load_json(tmp/'clmemhold.plan.json'))
        self.assertEqual((len(specs), len(groups)), (200, 200))
        specs, groups = a.IDENT.validate_plan(a.load_json(tmp/'clident.plan.json'))
        self.assertEqual((len(specs), len(groups)), (360, 90))


if __name__ == '__main__':
    unittest.main()
