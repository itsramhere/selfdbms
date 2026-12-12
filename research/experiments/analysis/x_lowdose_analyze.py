#!/usr/bin/env python3
"""X-lowdose-v1 preregistered analysis; reads artifacts, never launches trials."""
import importlib.util
from pathlib import Path
import sys

_spec = importlib.util.spec_from_file_location('x_entry_helpers', Path(__file__).with_name('x_entry_analyze.py'))
common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(common)
SEED = 20261113
ENTRIES = [f'LD_r{r:02d}_d{d:04d}' for r in (4, 16) for d in (0, 20)]
TREATMENTS, ARMS = ('second', 'inline'), common.ARMS
DESIGN = common.EntryDesign('lowdose', SEED, ENTRIES, TREATMENTS, 15)
CELLS, RUNS = DESIGN.cells, DESIGN.runs
nominal, validate_plan, check_spec = DESIGN.nominal, DESIGN.validate_plan, DESIGN.check_spec
tables = common.tables


def analyze(root, allow_partial=False):
    specs, groups, records, out = DESIGN.load(root, allow_partial)
    cells, contrasts, exclusions, trends = common.summaries(DESIGN, groups, records)
    h1, h2, h3, h4 = {}, {}, {}, {}
    for entry in ENTRIES:
        complete = common.locks.complete_units(groups, records, entry)
        h1[entry] = common.ratio(complete, records, ('inline', 'A'), ('inline', 'AMIN'), 'R', SEED, test=True)
        h2[entry] = common.directional(common.ratio(complete, records, ('second', 'A'), ('second', 'AMIN'), 'R', SEED), True)
        h3[entry] = common.directional(common.ratio_of_ratios(complete, records, 'inline', 'second', SEED), False)
        for path, low, high in (('second', 1.90, 2.10), ('inline', .95, 1.05)):
            stat = common.arithmetic([records[g[path, 'A']]['q'] for g in complete.values()], SEED)
            stat.update(rounds=list(complete), undefined_rounds=[k for k, g in complete.items() if records[g[path, 'A']]['q'] is None])
            h4[entry+'_'+path] = common.band(stat, low, high)
    for name, family, equivalence in (('H_LD1', h1, True), ('H_LD2', h2, False), ('H_LD3', h3, False), ('H_LD4', h4, False)):
        common.adjust(family, name, equivalence)
        out[name] = common.prediction(family, out['partial'])
    out['paper_use'] = (
        'Removed, at these four settings only.' if out['H_LD1']['verdict'] == 'supported' else
        'Removing the acquisition reduced the gain; parity was not established. Name each setting classification.'
        if out['H_LD3']['verdict'] == 'supported' else
        'The reduction did not replicate at settings where H-LD3 failed; report those settings.')
    out['inline_equivalence_settings'] = {entry: stat['classification'] for entry, stat in h1.items()}
    out['reduction_unestablished_settings'] = [entry for entry, stat in h3.items() if stat['supported'] is not True]
    if out['reduction_unestablished_settings']:
        out['paper_use'] += ' Report the settings where the reduction did not replicate.'
    if out['partial']:
        out['paper_use'] = 'PARTIAL DATA: no full-campaign claim; report observed settings and missing units.'
    return common.finish(out, specs, records, cells, contrasts, exclusions, trends)


if __name__ == '__main__':
    sys.exit(common.main(analyze, 'lowdose'))
