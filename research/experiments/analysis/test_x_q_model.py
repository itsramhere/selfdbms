"""Synthetic artifacts only; no engine, campaign trial or smoke is launched."""
import gzip
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('x_q_model', HERE/'x_q_model.py')
qm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qm)

HEADER = ('op,worker,seq,start,lock_enter,lock_acquired,lock_released,io_start,io_end,io_busy,io_blocks,'
          'validated,wal_write_done,wal_sync_done,applied,flush_enter,flush_acquired,flush_released,done\n')


def write_row(acq, rel, flush=None):
    f = ('', '', '') if flush is None else (flush[0] - 1, flush[0], flush[1])
    return f'w,0,0,0,{acq - 1},{acq},{rel},,,,,{acq},{acq},{acq},{acq},{f[0]},{f[1]},{f[2]},{rel}\n'


def read_row(worker, acq):
    return f'r,{worker},0,0,{acq - 1},{acq},{acq + 1},,,0,0,,,,,,,,{acq + 1}\n'


def envelope(q=2.0, k=2.0, w=1000.0, readers=4, h=1000.0, o=1000.0, wait=498000.0, trace=None):
    return dict(status='SUCCESS', trial_id='t', arm='A', result=dict(
        coupling=dict(readers=readers, writers=1, read_ops_per_sec=q*readers*w, write_ops_per_sec=w, q=q, k=k),
        phase_stats=dict(read_lock_hold=dict(mean_ns=h), reader_outside_lock=dict(mean_ns=o),
                         read_lock_wait=dict(mean_ns=wait)),
        phase_trace=trace))


class RenewalTest(unittest.TestCase):
    def test_saturated_readers_catch_every_window(self):
        c, x, m, q_hat, w_hat = qm.renewal(2, 1000, 1000, 1000)
        self.assertAlmostEqual(c, 500000)
        self.assertEqual((m, q_hat), (1, 2))
        self.assertAlmostEqual(w_hat, 498000)

    def test_outside_time_skips_windows(self):
        # h + o = 1.2 C: the next window is missed and the one after is caught.
        _, x, m, q_hat, w_hat = qm.renewal(2, 1000, 0, 600000)
        self.assertAlmostEqual(x, 1.2)
        self.assertEqual((m, q_hat), (2, 1))
        self.assertAlmostEqual(w_hat, 400000)

    def test_writers_enter_only_through_total_rate(self):
        # Eight writers at 125/s each give the same windows as one at 1000/s.
        self.assertEqual(qm.renewal(1, 8*125, 10, 20), qm.renewal(1, 1000, 10, 20))

    def test_exact_integer_is_not_rounded_up(self):
        self.assertEqual(qm.renewal(1, 1000, 0, 1e6)[2], 1)

    def test_invalid_inputs(self):
        for args in ((0.5, 1000, 0, 0), (1, 0, 0, 0), (1, 1000, -1, 0)):
            with self.assertRaises(ValueError):
                qm.renewal(*args)

    def test_boundary(self):
        self.assertTrue(qm.on_boundary(1.05))
        self.assertTrue(qm.on_boundary(1.95))
        self.assertFalse(qm.on_boundary(0.5))
        self.assertFalse(qm.on_boundary(1.5))
        self.assertFalse(qm.on_boundary(0.05))


class TraceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def trace(self, rows):
        path = self.dir/'t_phases.csv.gz'
        with gzip.open(path, 'wt', newline='') as f:
            f.write(HEADER + ''.join(rows))
        return path

    def test_one_read_per_reader_per_window(self):
        rows = [write_row(a, a + 10) for a in (100, 200, 300)]
        rows += [read_row(r, t) for r in (0, 1) for t in (150, 250)]
        a, repeat = qm.trace_admission(self.trace(rows), readers=2)
        self.assertEqual((a, repeat), (1.0, 0.0))

    def test_read_stamped_before_release_stamp_stays_in_its_window(self):
        # Reader admitted by the release at 110 stamps at 105, before the
        # writer's release stamp; the window is still the one closed at 200.
        rows = [write_row(a, a + 10) for a in (100, 200, 300)]
        rows += [read_row(0, 105), read_row(0, 250)]
        self.assertEqual(qm.trace_admission(self.trace(rows), readers=1), (1.0, 0.0))

    def test_repeats_and_flush_acquisitions(self):
        rows = [write_row(100, 110, flush=(120, 130)), write_row(200, 210)]
        # Windows: (100,120) and (120,200). Reader 0 reads twice in the second.
        rows += [read_row(0, 115), read_row(0, 150), read_row(0, 160)]
        a, repeat = qm.trace_admission(self.trace(rows), readers=1)
        self.assertAlmostEqual(a, 1.0)
        self.assertAlmostEqual(repeat, 1/3)

    def test_wrapped_ring_counts_only_the_common_span(self):
        # Reader 1's ring wrapped and kept only its reads from 250 on. Without the
        # clip, window (100,200) would look as if reader 1 skipped it.
        rows = [write_row(a, a + 10) for a in (100, 200, 300, 400)]
        rows += [read_row(0, t) for t in (150, 250, 350)] + [read_row(1, t) for t in (250, 350)]
        self.assertAlmostEqual(qm.trace_admission(self.trace(rows), readers=2)[0], 5/6)
        self.assertEqual(qm.trace_admission(self.trace(rows), readers=2, wrapped=True), (1.0, 0.0))

    def test_analyze_scores_and_flags(self):
        path = self.dir/'env.json'
        path.write_text(json.dumps(envelope()))
        row = qm.analyze(path)
        self.assertEqual(row['status'], 'scored')
        self.assertAlmostEqual(row['q_error'], 0)
        self.assertAlmostEqual(row['w_error'], 0)

        path.write_text(json.dumps(envelope(o=520000)))  # x = 1.042
        self.assertEqual(qm.analyze(path)['status'], 'boundary')

        rows = [write_row(100, 110), write_row(200, 210)] + [read_row(0, 150), read_row(0, 160)]
        self.trace(rows)
        path.write_text(json.dumps(envelope(readers=1, trace=dict(file='t_phases.csv.gz', overwritten=0))))
        row = qm.analyze(path)
        self.assertEqual(row['status'], 'scored+repeats')
        self.assertAlmostEqual(row['repeat_share'], 0.5)

    def test_smooth_variant(self):
        path = self.dir/'env.json'
        path.write_text(json.dumps(envelope(q=0.5, o=1.75e6 - 1000)))  # x = 3.5
        row = qm.analyze(path)
        self.assertAlmostEqual(row['x'], 3.5)
        self.assertEqual(row['m'], 4)
        self.assertAlmostEqual(row['q_hat_smooth'], 0.5)
        path.write_text(json.dumps(envelope()))  # x < 1/2: every window is caught
        self.assertAlmostEqual(qm.analyze(path)['q_hat_smooth'], 2)

    def test_smooth_is_continuous_and_capped(self):
        self.assertEqual(qm.smooth(2, 0.0), 2)
        self.assertEqual(qm.smooth(2, 0.5), 2)
        self.assertAlmostEqual(qm.smooth(2, 1.0), 2/1.5)
        for x in (0.5, 1.0, 2.0, 3.0):  # no jump either side of the clip or an integer
            self.assertAlmostEqual(qm.smooth(2, x - 1e-9), qm.smooth(2, x + 1e-9), places=6)

    def test_fit_metrics(self):
        m = qm.fit_metrics([(2.0, 2.2), (1.0, 0.9), (0.0, 0.1), (None, 1.0)])
        self.assertEqual((m['n'], m['mape_n']), (3, 2))
        self.assertAlmostEqual(m['mae'], (0.2 + 0.1 + 0.1)/3)
        self.assertAlmostEqual(m['rmse'], ((0.04 + 0.01 + 0.01)/3)**0.5)
        self.assertAlmostEqual(m['max_abs_error'], 0.2)
        self.assertAlmostEqual(m['mape'], 0.1)
        self.assertAlmostEqual(m['mean_relative_error'], 0.0)
        self.assertEqual(qm.fit_metrics([])['mae'], None)

    def test_distance_bins(self):
        self.assertEqual(qm.distance_bin(0.3), 'x<0.5')
        self.assertEqual(qm.distance_bin(2.05), 'd[0.00,0.10)')
        self.assertEqual(qm.distance_bin(1.8), 'd[0.10,0.25)')
        self.assertEqual(qm.distance_bin(2.5), 'd[0.25,0.50)')

    def test_missing_phase_stats(self):
        path = self.dir/'env.json'
        env = envelope()
        env['result'].pop('phase_stats')
        path.write_text(json.dumps(env))
        self.assertEqual(qm.analyze(path)['status'], 'no_phase_stats')


if __name__ == '__main__':
    unittest.main()
