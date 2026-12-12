"""X-lowdose-v1 synthetic analysis tests; never launches trials."""
import importlib.util
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, HERE/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


a, fixtures = sibling('x_lowdose_analyze'), sibling('x_entry_fixtures')


class LowdoseTests(fixtures.ArtifactChecks, unittest.TestCase):
    module = a
    predictions = ('H_LD1', 'H_LD2', 'H_LD3', 'H_LD4')

    def test_inline_point_98_equivalent_then_wide_inconclusive(self):
        out = a.analyze(self.root)
        self.assertTrue(all(v['classification'] == 'equivalent' for v in out['H_LD1']['settings'].values()))
        for s in self.plan['trials']:
            if s['cell'].endswith('_inline'):
                self.change(s, read_ratio=.98*(2 if s['triplet'] % 2 else .5))
        out = a.analyze(self.root)
        self.assertTrue(all(v['classification'] == 'inconclusive' for v in out['H_LD1']['settings'].values()))
        self.assertEqual(out['H_LD1']['verdict'], 'not_supported')

    def test_all_prediction_verdicts_flip(self):
        for s in self.plan['trials']:
            self.change(s, read_ratio=1.5 if s['cell'].endswith('_inline') else .8, q=3)
        out = a.analyze(self.root)
        for name in self.predictions:
            self.assertEqual(out[name]['verdict'], 'not_supported', name)
        self.assertTrue(all(v['classification'] == 'not_equivalent' for v in out['H_LD1']['settings'].values()))

    def test_q_band_boundaries_and_planned_holm(self):
        for ci in ([1.90, 2.05], [1.95, 2.10]):
            stat = dict(values=[2]*15, n=15, mean=2, t_ci=ci, undefined_n=0)
            self.assertTrue(a.common.band(stat, 1.90, 2.10)['supported'])
        for ci in ([1.89, 2.05], [1.95, 2.11]):
            stat = dict(values=[2]*15, n=15, mean=2, t_ci=ci, undefined_n=0)
            self.assertFalse(a.common.band(stat, 1.90, 2.10)['supported'])
        family = {'defined': dict(p_tost=.02, t_ci_log=[-.05, .05])}
        family.update({str(i): dict(p_tost=None, t_ci_log=None) for i in range(3)})
        a.common.adjust(family, 'four', True)
        self.assertAlmostEqual(family['defined']['holm_p'], .08)
        self.assertEqual(family['defined']['classification'], 'inconclusive')


if __name__ == '__main__':
    unittest.main()
