# Campaign E (X-clnvme-v1): review of the frozen analysis

Reviewer: read-only check of the committed analysis. No file in /home/user/selfdbms was edited.

## Verdict table

| Hypothesis | Committed verdict | Independent recomputation | Agreement |
|---|---|---|---|
| H-CE1 CoarseLock q in k band (4 bands, Holm 4) | supported, 4/4 | supported, 4/4 | yes, means and Holm p agree to 1e-9 / 1e-6 |
| H-CE2 (R_A/R_AMIN)_inline / (R_A/R_AMIN)_second < 1 (Holm 2) | supported, 2/2 | supported, 2/2 | yes |
| H-CE3 step q model within 0.15 (8 cells) | not supported, 4/8 | not supported, 4/8 | yes, cell mean errors agree to 1e-9 |

- Rerun of the frozen script: `reports/E/clnvme.json` is byte-identical to the committed
  `analysis/clnvme.json` (sha256 9c262c05...a2c6).
- Disagreements found between my script and the committed JSON: none (0 of ~800 per-trial and per-cell checks).
- Campaign dir re-verified against `SHA256SUMS/clnvme_*.SHA256SUMS` (249 files OK); plan sha256 a83eb243... matches NODE_LOG.
- Analysis code (`x_cloudlab_analyze.py`, `x_q_model.py`, `x_entry_analyze.py`) unchanged since D1 (0f21bd0), before any data.
- E ran 19:36:57 to 20:19:38 UTC on 2026-12-13: outside both D3 overlap windows. 80/80 first-attempt successes,
  0 compactions, 0 errors, pauses 20.008 to 20.020 s.

## 1. Rerun

`python3 research/experiments/analysis/x_cloudlab_analyze.py clnvme <clnvme dir> --out reports/E/clnvme.json`
ran in about 1 s; `cmp` reports identical bytes.

## 2. Independent recomputation

Script: `scratch/scripts_E/verify_e.py` (output `reports/E/verify_e.json`).
It reads the ledger and each trial artifact directly, recomputes R and W from in-window counts / measured window,
q = R/(rW), k = acquisitions_per_commit, h and o from phase_stats, x, m, both predictors, boundary flags, and
the tests with its own t/Holm code (scipy only for t distributions). It does not import the repo's analysis code.

### H-CE1 (CoarseLock q, n = 10 each)

| Setting | mean q | SD | 95% t CI | Bonferroni CI (1-.05/4) | band p (raw) | Holm p |
|---|---|---|---|---|---|---|
| CE_r04_second | 2.0016 | 0.0002 | [2.0015, 2.0017] | [2.0014, 2.0018] | 6.0e-26 | 2.4e-25 |
| CE_r04_inline | 1.0008 | 0.0002 | [1.0007, 1.0009] | [1.0006, 1.0010] | 2.1e-23 | 6.3e-23 |
| CE_r16_second | 2.0116 | 0.0006 | [2.0112, 2.0120] | [2.0110, 2.0122] | 1.7e-21 | 1.7e-21 |
| CE_r16_inline | 1.0027 | 0.0003 | [1.0025, 1.0029] | [1.0025, 1.0030] | 6.6e-22 | 1.3e-21 |

### H-CE2 (paired ratio of read ratios, n = 10 each)

| Entry | (R_A/R_AMIN) inline | (R_A/R_AMIN) second | ratio of ratios | 95% CI | Bonferroni CI | one-sided p | Holm p |
|---|---|---|---|---|---|---|---|
| CE_r04 | 0.841 | 1.028 | 0.8177 | [0.8135, 0.8219] | [0.8128, 0.8226] | 7.0e-15 | 1.4e-14 |
| CE_r16 | 0.746 | 0.868 | 0.8596 | [0.8514, 0.8679] | [0.8498, 0.8695] | 2.8e-11 | 2.8e-11 |

### H-CE3 (q model, all 80 trials scored, 0 boundary, 0 undefined)

| Cell | x (mean) | m | observed q (SD) | step q-hat | step error | 95% CI, class | smooth q-hat | smooth error | pass @0.10/0.15/0.20 (step; smooth same) |
|---|---|---|---|---|---|---|---|---|---|
| CE_r04_second A | 0.348 | 1 | 2.002 (0.000) | 2.000 | -0.001 | inside | 2.000 | -0.001 | Y/Y/Y |
| CE_r04_second AMIN | 0.764 | 1 | 1.047 (0.003) | 2.000 | +0.911 | [0.907, 0.914] outside | 1.583 | +0.512 | N/N/N |
| CE_r04_inline A | 0.248 | 1 | 1.001 (0.000) | 1.000 | -0.001 | inside | 1.000 | -0.001 | Y/Y/Y |
| CE_r04_inline AMIN | 0.396 | 1 | 0.832 (0.002) | 1.000 | +0.203 | [0.200, 0.205] outside | 1.000 | +0.203 | N/N/N |
| CE_r16_second A | 0.279 | 1 | 2.012 (0.001) | 2.000 | -0.006 | inside | 2.000 | -0.006 | Y/Y/Y |
| CE_r16_second AMIN | 0.820 | 1 | 1.056 (0.005) | 2.000 | +0.895 | [0.888, 0.901] outside | 1.515 | +0.435 | N/N/N |
| CE_r16_inline A | 0.223 | 1 | 1.003 (0.000) | 1.000 | -0.003 | inside | 1.000 | -0.003 | Y/Y/Y |
| CE_r16_inline AMIN | 0.420 | 1 | 0.831 (0.003) | 1.000 | +0.203 | [0.201, 0.206] outside | 1.000 | +0.203 | N/N/N |

Across cells (committed `H_CE3_fit`, matches): step MAE 0.281, RMSE 0.482, mean relative error +0.275;
smooth MAE 0.169, RMSE 0.264, mean relative error +0.168. Bins: x<0.5 (n=60) mean error +0.066 for both;
distance [0.10, 0.25) (n=20, the k=2 Lease trials) step +0.903, smooth +0.474.

## 3. RESULTS.md statements about E

| Statement | Check |
|---|---|
| H-CE1 supported, 4/4 | correct |
| H-CE2 supported, 0.818 (r=4), 0.860 (r=16) | correct (0.8177, 0.8596) |
| H-CE3 not supported, 4/8; all four Lease cells fail, all four CoarseLock cells pass | correct |
| Failure table, four CE rows (x, q, step q-hat, step error, smooth q-hat, smooth error) | all values correct to the 2 dp shown (r16 second smooth error 0.43502 rounds to +0.44) |
| "Every CoarseLock cell in A, D and E passes" | correct for E |
| "in A and E they sit below x = 1, where both models predict q at or near k and Lease readers achieve less" | true for step; for smooth imprecise: in the k=2 E cells smooth predicts 1.58 and 1.52, i.e. 76 to 79% of k, not "near k". Minor wording point |
| "E fails at all three" tolerances (step); smooth "fails A and E" | correct; note the inline Lease cells fail at 0.20 only by 0.003 (errors 0.2027, 0.2033, CI lower ends 0.200 and 0.201) |

Nothing in RESULTS.md about E is wrong. Not stated there (not required): CI classes (all four passing cells `inside`,
all four failing cells `outside`), and that every E trial has m = 1.

## 4. Characterisation

### Read latency (end-to-end read op, ns histogram; mean of per-trial values, range across 10 trials)

| Cell | read p50 (us) | read p99 (us) | device read I/O mean (us), share of reads with I/O | read-lock wait (us) |
|---|---|---|---|---|
| CE_r04_second A | 246 (245-248) | 1222 (1212-1237) | 150, 0.71 | 205 |
| CE_r04_second AMIN | 274 (272-274) | 1017 (1008-1024) | 181, 0.70 | 195 |
| CE_r04_inline A | 384 (383-385) | 1878 (1860-1892) | 164, 0.70 | 355 |
| CE_r04_inline AMIN | 323 (317-324) | 1495 (1483-1507) | 180, 0.71 | 266 |
| CE_r16_second A | 339 (328-344) | 1616 (1581-1655) | 160, 0.71 | 299 |
| CE_r16_second AMIN | 309 (303-313) | 1230 (1212-1262) | 220, 0.69 | 205 |
| CE_r16_inline A | 484 (481-487) | 2382 (2359-2408) | 181, 0.71 | 455 |
| CE_r16_inline AMIN | 348 (342-356) | 1785 (1761-1851) | 213, 0.70 | 285 |

Device reads are real: per-I/O 150 to 220 us (contrast A's Lease d=0 cells, p50 6 to 8 us for k=2,
i.e. page-cache reads). End-to-end p50 is dominated by read-lock wait plus I/O. Miss share 0.050 in every cell.

### Phase means, x and writer timing

| Cell | k | W (/s) | h (us) | o (us) | C = 1/(kW) (us) | x | commit hold mean/SD (us) | writer exclusive duty | open gap per commit (us) |
|---|---|---|---|---|---|---|---|---|---|
| r04_second A | 2.000 | 1585 | 109.1 | 0.62 | 315 | 0.348 | 213 / 121 | 0.34 | 417 |
| r04_second AMIN | 2.000 | 2948 | 1.37 | 128.1 | 170 | 0.764 | 308 / 203 | 0.91 | 31 |
| r04_inline A | 1.000 | 2116 | 116.7 | 0.60 | 473 | 0.248 | 241 / 147 | 0.51 | 232 |
| r04_inline AMIN | 1.000 | 3029 | 1.33 | 129.4 | 330 | 0.396 | 314 / 207 | 0.95 | 17 |
| r16_second A | 2.000 | 1197 | 116.0 | 0.75 | 418 | 0.279 | 195 / 97 | 0.24 | 638 |
| r16_second AMIN | 2.000 | 2627 | 1.56 | 154.6 | 190 | 0.820 | 318 / 208 | 0.84 | 61 |
| r16_inline A | 1.000 | 1699 | 130.7 | 0.75 | 589 | 0.223 | 227 / 128 | 0.39 | 362 |
| r16_inline AMIN | 1.000 | 2748 | 1.57 | 151.3 | 364 | 0.420 | 320 / 210 | 0.88 | 44 |

(duty = W x (commit hold + flush-check hold per commit); open gap = 1/W minus that. Under k=2 the commit-to-flush-check
interval is 0.02 to 0.03 us, so the two releases of a commit cycle are a few us apart.)

CoarseLock puts the I/O inside h; Lease puts it in o. x ranges 0.22 to 0.85 over all 80 trials, so m = 1 everywhere
and the step predictor is q-hat = k in every trial.

### Why the four Lease cells fail

- Observed vs predicted: k=2 Lease q is 1.05 to 1.06 against step 2.00 (+0.90, +0.91) and smooth 1.52 to 1.58
  (+0.44, +0.51); k=1 Lease q is 0.83 against 1.00 for both (+0.20). Lease readers obtain roughly one admission
  per commit at k=2 (not two) and about 0.83 per commit at k=1, while CoarseLock readers obtain exactly k.
- Residuals vs x: within cells x spans only 0.01 to 0.05 and q falls as x rises (corr(x, error) 0.67 to 0.96),
  but because step = k throughout, the error is just k/q - 1. For smooth to match, x would have to be about 1.4
  (k=2 cells) or 0.7 (k=1 cells) instead of the measured 0.76-0.82 and 0.40-0.42.
- Post hoc idea, not a finding: the model's window spacing C = 1/(kW) is a mean, but on the real disk the Lease
  writer holds the lock 84 to 95% of the time (commit hold about 310 us, SD about 205 us, with WAL fsync inside),
  so admission opportunities are a few short gaps, not evenly spaced windows. (a) At k=2 the commit release and
  the flush-check release fall within a few microseconds; a Lease reader whose cycle h+o is about 130 to 155 us
  can catch only one of them, giving q near 1 rather than 2 (the unequal-window issue the q-model docstring
  already notes for w_hat). (b) At k=1 a reader misses a window whenever its cycle exceeds the next commit hold;
  a crude simulation with independent gamma-distributed o and commit hold (moments from the phase stats)
  gives about 18 to 19% missed windows, i.e. q about 0.81 to 0.82 against 0.83 observed. CoarseLock readers
  have o under 1 us, are always queued at each release, and so get exactly k regardless.
  These are untested explanations from the same data; the phase stats hold only means and SDs.

### Comparison with A's Lease d=20 cells (descriptive)

| Cell | x | q | step error | smooth error | commit hold mean/SD (us) | o mean/SD (us) | verdict |
|---|---|---|---|---|---|---|---|
| CA_r04_d0020_second AMIN | 0.77 | 1.19 | +0.68 | +0.33 | 77 / 25 | 35 / 39 | fail |
| CA_r16_d0020_second AMIN | 0.64 | 1.33 | +0.51 | +0.32 | 79 / 33 | 41 / 47 | fail |
| CA_r04_d0020_inline AMIN | 0.42 | 0.905 | +0.105 | +0.105 | 77 / 25 | 36 / 39 | pass |
| CA_r16_d0020_inline AMIN | 0.37 | 0.942 | +0.062 | +0.062 | 80 / 31 | 40 / 47 | pass |
| CE_r04_second AMIN | 0.76 | 1.05 | +0.91 | +0.51 | 308 / 203 | 128 / 127 | fail |
| CE_r16_second AMIN | 0.82 | 1.06 | +0.90 | +0.44 | 318 / 208 | 155 / 158 | fail |
| CE_r04_inline AMIN | 0.40 | 0.83 | +0.20 | +0.20 | 314 / 207 | 129 / 128 | fail |
| CE_r16_inline AMIN | 0.42 | 0.83 | +0.20 | +0.20 | 320 / 210 | 151 / 152 | fail |

Yes, the same pattern: in the m = 1 regime with x roughly 0.35 to 0.85, Lease q falls below k and both predictors
over-predict, more at k=2 than k=1. E's over-prediction is larger at similar x (k=2: +0.90 vs +0.51/+0.68;
k=1: +0.20 vs +0.06/+0.10), which is why E's k=1 cells cross 0.15 while A's do not. A's Lease cells at d=0
(x about 0.1) and at d=200/2000 (m 4 to 76) pass. Post hoc idea: the larger E shortfall goes with much longer and
more variable commit holds (CV about 0.66 vs 0.3), which the crude simulation above also reproduces in direction
(about 12 to 13% missed windows for A's k=1 cells, against 6 to 10% observed: it over-states A). Not a finding.

## 5. Things to note (none invalidates the verdicts)

1. H-CE3 has no window-counting power in E. Every trial has m = 1, so step q-hat = k throughout. The four
   CoarseLock passes restate H-CE1 (q = k) rather than test the renewal mechanism; the Lease failures show
   the m = 1 clip is wrong for Lease on this disk. Worth saying when E's model result is cited.
2. Margins: H-CE1/H-CE2 pass by huge margins (SDs of 0.0002 to 0.0006 in q). The k=1 Lease cells fail the 0.20
   sensitivity tolerance by only 0.003; at 0.20 they are borderline.
3. CoarseLock q sits slightly above k (2.0016, 2.0116 at r=16); still well inside the band. Probably window-edge
   counting; not checked.
4. Lease commit hold on E is about 4x A's on the same node (310 vs 77 us), with W lower. Plausibly the WAL fsync
   contending with concurrent O_DIRECT reads on nvme1n1 (post hoc). It is part of the treatment, not a defect, but it
   means E changes window lengths as well as read cost, so "A with real latency in place of injected delay" is not
   a like-for-like substitution.
5. Provenance labels in every trial artifact are wrong for this host: `result.environment.filesystem_type` = "NTFS",
   `protocol_version` = "1.2.0-windows", selftest clock "QueryPerformanceCounter", cpu_model "unknown", total RAM 0.
   These are static strings from the Windows harness; the analysis does not use them, and NODE_LOG records the
   real host (ext4 on nvme1n1, Ubuntu 24.04). Cosmetic but misleading if anyone reads the artifacts alone.
6. `holm_family` overwrites the CI-based `supported` from `band()` with Holm p < .05. This matches Section 8
   (verdict on Holm-adjusted p); with these margins both rules agree.

## Files

- `scratch/reports/E/clnvme.json` (rerun, identical to committed)
- `scratch/reports/E/verify_e.json` (independent recomputation, per-trial records)
- `scratch/scripts_E/verify_e.py`, `scratch/scripts_E/phases.py`
