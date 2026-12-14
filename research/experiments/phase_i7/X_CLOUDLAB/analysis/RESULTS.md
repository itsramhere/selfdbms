# CloudLab campaigns: results of the frozen analysis

Node: Utah c6620 (`er097`), see `../NODE_LOG.md`. Code at `3e5dddb`; preregistration
`X_CLOUDLAB_PREREGISTRATION.md` with deviations D1 to D3. Every campaign completed all planned trials
with no failure or retry. Outputs here were produced by the frozen analysis code without change:

- `clcoupling.json`, `clwriters.json`, `clnvme.json`: `x_cloudlab_analyze.py <design> <campaign dir> --out`.
- `memtable/`: `x_memtable_analyze.py --data-dir --output-dir` (the 54 MB results JSON is gzipped).
- `sensitivity_D3/`: the D3 sensitivity analysis for A and D (ledger without the overlapping units,
  `--allow-partial`).

Campaign B (X-cltrace-v1) is **not analysed yet**: its 120 phase traces are not in the repository,
and the frozen analysis needs them for every B hypothesis (D3 item 2).

Provenance checked before analysis: tarball hashes match the node-side list (B's rebuilt tarball
excepted, as recorded); every file matches its `collect.sh` SHA256SUMS (B without its traces); each
approval names the campaign's plan and runner hashes, which match `plan.json` and `platform.json`;
`git_head` 3e5dddb, tree clean, `allow_dirty` false; `progress.json` 0 failed, 0 remaining in all five.

## Verdicts

| Hypothesis | Verdict | Detail |
|---|---|---|
| H-CA1 CoarseLock q in k band, 16 settings | not supported | 15/16. Fails at r=16, d=0, k=2: q 2.138, CI [2.136, 2.139], band upper 2.10 |
| H-CA2 inline/second read ratio below 1, 6 settings | not supported | 4/6. Holds at d=20 (0.88, 0.91) and d=200 (0.83, 0.81); at d=0 the ratio is 1.00 (r=4) and 1.01 (r=16) |
| H-CA3 W_A inline/second above 1, 4 settings | supported | 1.55 and 2.01 (r=4), 1.58 and 2.03 (r=16) |
| H-CA4 q model within 15%, 32 cells | not supported | 30/32. Both failures are Lease, k=2, d=20 |
| H-CD1 CoarseLock q in k band, 8 settings | supported | 8/8, q 2.0007 to 2.0018 and 1.0009 to 1.0017; no coupling boundary up to 8 writers |
| H-CD2 q model within 15%, 16 cells | not supported | 12/16. All four failures are Lease, k=1 |
| H-CE1 CoarseLock q in k band, 4 settings | supported | 4/4 |
| H-CE2 inline/second read ratio below 1, 2 settings | supported | 0.818 (r=4), 0.860 (r=16) |
| H-CE3 q model within 15%, 8 cells | not supported | 4/8. All four Lease cells fail; all four CoarseLock cells pass |
| C: H-M1 (primary) | not supported | (a) shadow slope 1.34, 90% CI [0.79, 1.90], not inside [0.80, 1.25]; (b) shadow minus same 4.83, CI [4.17, 5.49], supported |
| C: H-M2 | supported | Page's L p 4.9e-13; R183/R732 0.803, CI [0.786, 0.821] |
| C: H-M3 | supported | shadow R183/R732 1.042, equivalent |
| C: H-M4 | supported | Q equivalent to 1 at all 8 rate and domain combinations |
| C: H-X protocol check | supported | no flushes; shadow memtable share 0; same share rises 0.084 to 0.302 |

Under X-memtable-v1 Section 5 the memtable explanation needs H-M1, H-M2, H-M3 and H-X; H-M1 fails on
its part (a), so the explanation is **not claimed** from this campaign. The capacity-times-free-share
statement holds at all eight combinations (H-M4). The shadow slope's CI is wide because the node's NVMe
keeps hold share small (0.022 to 0.075 in calibration), so log free share spans a narrow range.

## The q model failures

The step model (primary) and the smooth model (secondary) were scored on the same trials. Every
failing cell is a Lease (AMIN) cell; every CoarseLock cell in A, D and E passes.

| Cell | x | observed q | step q-hat | step error | smooth q-hat | smooth error |
|---|---|---|---|---|---|---|
| CA_r04_d0020_second AMIN | 0.77 | 1.19 | 2.00 | +0.68 | 1.58 | +0.33 |
| CA_r16_d0020_second AMIN | 0.64 | 1.33 | 2.00 | +0.51 | 1.75 | +0.32 |
| CD_w1_inline AMIN | 1.92 | 0.41 | 0.50 | +0.19 | 0.41 | +0.02 |
| CD_w2_inline AMIN | 1.84 | 0.42 | 0.50 | +0.18 | 0.43 | +0.01 |
| CD_w4_inline AMIN | 1.81 | 0.43 | 0.50 | +0.17 | 0.43 | +0.01 |
| CD_w8_inline AMIN | 1.80 | 0.43 | 0.50 | +0.17 | 0.43 | +0.01 |
| CE_r04_second AMIN | 0.76 | 1.05 | 2.00 | +0.91 | 1.58 | +0.51 |
| CE_r04_inline AMIN | 0.40 | 0.83 | 1.00 | +0.20 | 1.00 | +0.20 |
| CE_r16_second AMIN | 0.82 | 1.06 | 2.00 | +0.90 | 1.52 | +0.44 |
| CE_r16_inline AMIN | 0.42 | 0.83 | 1.00 | +0.20 | 1.00 | +0.20 |

The model over-predicts q in every failing cell. In D the four failures sit between integers (x near
1.8 to 1.9), where the step model jumps and the smooth model fits within 2%; in A and E they sit below
x = 1, where both models predict q at or near k and Lease readers achieve less. Sensitivity
(Section 7.3): step fails A at 0.10, 0.15 and 0.20; D passes only at 0.20; E fails at all three.
The smooth model would pass D at all three tolerances but fails A and E. The primary predictor stays
the step model; these are reported, not used to switch.

## D3 sensitivity (copy activity during A and D)

| Campaign | Units dropped | Change |
|---|---|---|
| A | 15 of 80 entry-rounds | No setting changes outcome. H-CA3 reads `inconclusive` only because planned units are missing; all 4 settings still pass |
| D | 23 of 40 entry-rounds (4 to 5 rounds left per entry) | H-CD1 likewise `inconclusive` with 8/8 settings passing. H-CD2 loses CD_w1_second AMIN: step error 0.143 (CI 0.126 to 0.159) becomes 0.154 (n=4), across the 0.15 line |

No primary verdict changes. CD_w1_second AMIN is reported as sensitive to the overlap; it lies on the
tolerance boundary either way.
