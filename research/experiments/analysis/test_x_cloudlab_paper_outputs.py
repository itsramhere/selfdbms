"""CloudLab paper outputs: run on the committed analysis outputs; never launches trials."""
import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import x_cloudlab_paper_outputs as g  # noqa: E402


class PaperOutputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_macros_from_committed_outputs(self):
        out = self.tmp / 'cloudlab.tex'
        values = g.run(g.S1, g.S2, out, self.tmp, with_figures=False)
        text = out.read_text(encoding='utf-8')
        self.assertEqual(text, g.macro_text(values))
        for key, expected in (('ClBandPassed', '27'), ('ClQFail', '2.138'), ('HDistinctPfRange', '0.997--0.999'),
                              ('FInteraction', '1.29'), ('ClTrialsTotal', '1,640')):
            self.assertEqual(values[key], expected)
        self.assertEqual(text, g.macro_text(g.run(g.S1, g.S2, out, self.tmp, with_figures=False)))

    def test_changed_verdict_stops_the_generator(self):
        s2 = self.tmp / 's2'
        shutil.copytree(g.S2 / 'analysis', s2 / 'analysis')
        shutil.copy(g.S2 / 'NODE_LOG.md', s2 / 'NODE_LOG.md')
        path = s2 / 'analysis/clident.json'
        doc = json.loads(path.read_text(encoding='utf-8'))
        doc['H_I3']['verdict'] = 'not_supported'
        path.write_text(json.dumps(doc), encoding='utf-8')
        with self.assertRaises(ValueError):
            g.run(g.S1, s2, self.tmp / 'x.tex', self.tmp, with_figures=False)

    def test_changed_band_failure_stops_the_generator(self):
        s1 = self.tmp / 's1'
        shutil.copytree(g.S1 / 'analysis', s1 / 'analysis')
        shutil.copy(g.S1 / 'NODE_LOG.md', s1 / 'NODE_LOG.md')
        path = s1 / 'analysis/clcoupling.json'
        doc = json.loads(path.read_text(encoding='utf-8'))
        doc['H_CA1']['settings']['CA_r16_d0000_second']['supported'] = True
        path.write_text(json.dumps(doc), encoding='utf-8')
        with self.assertRaises(ValueError):
            g.run(s1, g.S2, self.tmp / 'x.tex', self.tmp, with_figures=False)


if __name__ == '__main__':
    unittest.main()
