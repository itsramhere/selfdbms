"""X-delaymode-v1 synthetic analysis tests; never launches trials."""
import importlib.util
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, HERE/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


a, fixtures = sibling('x_delaymode_analyze'), sibling('x_entry_fixtures')


class DelaymodeTests(fixtures.ArtifactChecks, unittest.TestCase):
    module = a
    predictions = ('H_DM1', 'H_DM2', 'H_DM3')

    def test_all_prediction_verdicts_flip(self):
        for s in self.plan['trials']:
            ratio = .8 if 'd0200' in s['cell'] else 1.3 if s['cell'].endswith('_spin') else .8
            self.change(s, read_ratio=ratio, q=3)
        out = a.analyze(self.root)
        for name in self.predictions:
            self.assertEqual(out[name]['verdict'], 'not_supported', name)
        self.assertTrue(all(v['classification'] == 'not_equivalent' for v in out['H_DM3']['settings'].values()))

    def test_method_effect_and_crossover_are_separate(self):
        for s in self.plan['trials']:
            if s['cell'].endswith('d2000_sleep'):
                self.change(s, read_ratio=.5)
        out = a.analyze(self.root)
        self.assertEqual(out['H_DM1']['verdict'], 'supported')
        self.assertEqual(out['H_DM3']['verdict'], 'not_supported')
        self.assertIn('changes its size', out['paper_use'])


if __name__ == '__main__':
    unittest.main()
