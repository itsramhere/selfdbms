# Independent reviews of the CloudLab analysis

One review per campaign, each written by a separate reviewer that reran the frozen analysis, checked
it was byte-identical to the committed output, and recomputed the verdicts with its own script from
the raw trial artifacts (no import of the frozen analysis code). None changed the repository or the
analysis code. `../RESULTS.md` compiles them.

| File | Campaign |
|---|---|
| `A_clcoupling.md` | A, X-clcoupling-v1 |
| `B_cltrace.md` | B, X-cltrace-v1 (first analysis of B, with traces) |
| `C_memtable.md` | C, X-memtable-v1 |
| `D_clwriters.md`, `D_clwriters_descriptive.md` | D, X-clwriters-v1 |
| `E_clnvme.md` | E, X-clnvme-v1 |

`scripts/` holds the reviewers' scripts. They were run in a session scratch directory (`scratch/` in
the reports); paths inside them point there and must be edited to rerun. B's figures and descriptive
tables are in `../cltrace/`.
