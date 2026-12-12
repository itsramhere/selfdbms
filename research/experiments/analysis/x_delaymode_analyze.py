#!/usr/bin/env python3
"""X-delaymode-v1 preregistered analysis; reads artifacts, never launches trials."""
import importlib.util
from pathlib import Path
import sys

_spec = importlib.util.spec_from_file_location('x_entry_helpers', Path(__file__).with_name('x_entry_analyze.py'))
common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(common)
SEED = 20261114
ENTRIES = [f'DM_r{r:02d}' for r in (4, 16)]
TREATMENTS, ARMS = ('d0200_spin', 'd2000_spin', 'd2000_sleep'), common.ARMS
DESIGN = common.EntryDesign('delaymode', SEED, ENTRIES, TREATMENTS, 10)
CELLS, RUNS = DESIGN.cells, DESIGN.runs
nominal, validate_plan, check_spec = DESIGN.nominal, DESIGN.validate_plan, DESIGN.check_spec
tables = common.tables


def analyze(root, allow_partial=False):
    specs, groups, records, out = DESIGN.load(root, allow_partial)
    cells, contrasts, exclusions, trends = common.summaries(DESIGN, groups, records)
    h1, h2, h3 = {}, {}, {}
    for entry in ENTRIES:
        complete = common.locks.complete_units(groups, records, entry)
        for treatment in ('d0200_spin', 'd2000_spin'):
            h1[entry+'_'+treatment] = common.directional(common.ratio(
                complete, records, (treatment, 'A'), (treatment, 'AMIN'), 'R', SEED), treatment == 'd0200_spin')
        for treatment in TREATMENTS:
            stat = common.arithmetic([records[g[treatment, 'A']]['q'] for g in complete.values()], SEED)
            stat.update(rounds=list(complete), undefined_rounds=[k for k, g in complete.items() if records[g[treatment, 'A']]['q'] is None])
            h2[entry+'_'+treatment] = common.band(stat, 1.90, 2.10)
        h3[entry] = common.ratio_of_ratios(complete, records, 'd2000_spin', 'd2000_sleep', SEED, test=True)
    for name, family, equivalence in (('H_DM1', h1, False), ('H_DM2', h2, False), ('H_DM3', h3, True)):
        common.adjust(family, name, equivalence)
        out[name] = common.prediction(family, out['partial'])
    out['paper_use'] = (
        'The crossover also occurred when both doses used one delay method; the change of method did not create it.'
        if out['H_DM1']['verdict'] == 'supported' else
        'Report the crossover as dependent on the delay method; do not explain it through reads per commit alone.')
    if out['H_DM1']['verdict'] == 'supported' and out['H_DM3']['verdict'] != 'supported':
        out['paper_use'] += ' The crossover survives and the method changes its size.'
    if out['partial']:
        out['paper_use'] = 'PARTIAL DATA: no full-campaign claim; report observed settings and missing units.'
    out['delay_method_limit'] = ('A 2 ms yielding spin uses more CPU than device waits; sixteen readers on twelve logical CPUs can add contention. Neither method establishes device realism.')
    return common.finish(out, specs, records, cells, contrasts, exclusions, trends)


if __name__ == '__main__':
    sys.exit(common.main(analyze, 'delaymode'))
