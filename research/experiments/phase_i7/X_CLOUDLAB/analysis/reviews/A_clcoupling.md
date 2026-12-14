# Campaign A (X-clcoupling-v1): independent review of the frozen analysis

This is a read-only review. Nothing in /home/user/selfdbms was edited. Every number below was recomputed from the
raw trial artifacts in the extracted campaign directory, using the scripts in `scripts/`.

## 1. Verdict table

| Hypothesis | Frozen verdict | Recomputed | Settings passing | Failing settings |
|---|---|---|---|---|
| H-CA1, CoarseLock q in its k band (Holm 16) | not supported | agrees | 15/16 | CA_r16_d0000_second: mean q 2.1376, 95% t CI [2.1363, 2.1390], band upper limit 2.10, Holm p 1.0 |
| H-CA2, (R_A/R_AMIN)inline / (R_A/R_AMIN)second below 1 (Holm 6) | not supported | agrees | 4/6 | d=0: r=4 0.9995 [0.9894, 1.0098], Holm p 0.92; r=16 1.0060 [0.9989, 1.0131], Holm p 0.955 |
| H-CA3, W_A inline/second above 1 (Holm 4) | supported | agrees | 4/4 | none (1.546, 2.010, 1.575, 2.029; all Holm p < 1e-19) |
| H-CA4, step q model within 0.15 (32 cells) | not supported | agrees | 30/32 | CA_r04_d0020_second_AMIN +0.681; CA_r16_d0020_second_AMIN +0.509 (both CIs `outside`) |

D3 sensitivity (15 of 80 entry-rounds dropped): H-CA1, H-CA2 and H-CA4 are unchanged (the same settings fail).
H-CA3 becomes `inconclusive` only because the design is partial; all 4 settings still pass. I reproduced the committed
sensitivity JSON with the frozen code. Its content matched apart from the `ledger_sha256` field (see 2.4).

Model sensitivity (frozen `H_CA4_fit`, which I confirmed): step passes 29/30/30 cells at 0.10/0.15/0.20, so it is not
supported at any of them. Smooth passes 26/28/29, also not supported at any of them.

## 2. Verification

### 2.1 Reproduction
- `x_cloudlab_analyze.py clcoupling <dir> --out reports/A/clcoupling.json` gave output that is **byte-identical** to the committed
  `analysis/clcoupling.json` (sha256 c89ba4ce...d745e).
- All 969 files in the extracted directory match `SHA256SUMS/clcoupling_node0_20261213T214629Z.SHA256SUMS`.
- The analysis code (`x_cloudlab_analyze.py`, `x_q_model.py`, `x_entry_analyze.py`, `x_locks_analyze.py`) has no diff
  between 3e5dddb (the `git_revision` in the JSON) and HEAD. The last change to it was D1 (0f21bd0).
- Ledger: 320 STARTED and 320 FINISHED rows, all SUCCESS, all attempt 1, with no retries. The campaign ran from 15:17:47 to 18:09:31 UTC.

### 2.2 Independent recomputation (`scripts/verify.py`)
The script reads each `trials/<id>_a1.json` directly. It recomputes q = reads/(r x commits) and R and W from the in-window counts
and the window length. It takes k, h and o from `coupling` and `phase_stats`, then computes C = 1e9/(kW), x, m, the step and
smooth predictions and the boundary flag. It then recomputes the per-cell t CIs, the one-sided band and directional t p-values,
its own Holm step-down, the paired log ratios and the per-cell mean model errors. These were compared with the frozen JSON at
rel. tol. 1e-9 over all 320 trials (q, R, W, k, x, q_hat, q_hat_smooth, boundary) and all 58 tests and cells.
**Disagreements: 0.** Every per-test `supported` flag and all four hypothesis verdicts agree.

### 2.3 RESULTS.md statements about A
Correct: the H-CA1 figures (15/16, q 2.138, CI [2.136, 2.139]); the H-CA2 figures (0.88, 0.91, 0.83, 0.81, 1.00, 1.01); the H-CA3 figures
(1.55, 2.01, 1.58, 2.03); H-CA4 at 30/32, with both failures Lease, k=2, d=20; the step sensitivity ("fails A at 0.10, 0.15 and 0.20");
the D3 sentences ("15 of 80", H-CA3 inconclusive with 4/4 passing, "no primary verdict changes"); and code at 3e5dddb with no failure or retry.

Errors and imprecisions:
1. **Rounding error.** In the failure table, CA_r04_d0020_second AMIN has its smooth error given as +0.33. The value is +0.3247,
   which rounds to **+0.32**. The cell's other entries are right (x 0.77, q 1.19, step 2.00 / +0.68, smooth q-hat 1.58).
2. **Imprecise wording.** "In A and E they sit below x = 1, where both models predict q at or near k". For the two A
   failures, smooth predicts 1.58 and 1.75 against k = 2, which is 79% and 87% of k. Step predicts exactly k.
3. **Incomplete statement.** "Every failing cell is a Lease (AMIN) cell; every CoarseLock cell in A, D and E passes"
   holds for the primary step model only. Under smooth at 0.15, two CoarseLock A cells fail: CA_r04_d2000_second_A
   -0.221 and CA_r04_d2000_inline_A -0.174. At 0.10, CA_r16_d2000_second_A -0.119 also fails. The same paragraph discusses
   smooth, so a reader could take the statement as covering both models.
4. **D3 reporting rule (protocol wording).** D3 says that if a verdict differs between the primary and sensitivity analyses, "the difference is reported
   next to the primary verdict and the affected claim is stated as sensitive to the overlap". H-CA3 differs (supported to
   inconclusive), but the verdict table's H-CA3 row does not say so, and RESULTS argues that the difference is only due to the partial design.
   That argument is factually right, because all 4 settings pass with large margins, but the rule as written was not applied in the verdict table.

### 2.4 Notes on the computation, not disagreements
- `holm_family` replaces the CI-based `supported` from `band()` and `directional()` with `holm_p < .05`. Section 3 says that for H-CA1
  "the 95% t CI must lie wholly inside the band" and also "Holm family of 16 on the band p". In A the two rules agree for all
  16 bands and all 10 directional tests, so the question has no consequence here.
- Sensitivity JSON: running the frozen code on my filtered ledger (every row of the 60 dropped trials removed) reproduced every
  field except `ledger_sha256`, which was a665390d... for my file and 4cc062c8... in the committed file. The filtered ledger that the author used is not in the
  repository, so its byte form cannot be checked. The excluded units do match my own computation from the ledger times. Exactly 60 trials
  (15 units, all 4 runs of each) overlap 17:37:39 to 18:55:56. The first of them started at 17:37:35 and A ended at 18:09:31, which is consistent with "A's last 32 minutes".
  No A attempt overlaps the 18:59 to 19:01 window.

## 3. Failure characterisation (descriptive only)

### 3.1 H-CA1, CA_r16_d0000_second, CoarseLock
- All 10 trials lie outside the band: q from 2.1339 to 2.1414, SD 0.0019, CV 0.09%. Measured k is exactly 2.0000 in every trial.
  x = 0.074 to 0.075, so m = 1 and step = smooth = 2.000. Model error -0.064 (passes H-CA4). There are no boundary trials.
- q/k = 1.069, which is more than one read per reader per exclusive acquisition. The Lease arm in the same entry shows the same pattern: q 2.155,
  q/k 1.077. The r=4 d=0 entry also exceeds k slightly (CoarseLock 2.038), but stays inside the band. The excess falls with d
  (r=16, second: 2.138, 2.019, 2.020, 2.008 for d = 0, 20, 200, 2000) and is larger at r=16.
- Phase means per trial: h 4.62 to 4.70 us, o 0.73 to 0.75 us, read-lock wait 61.9 to 63.1 us, and 10 flushes in every trial.

### 3.2 H-CA2 at d=0
- The per-round ratio of ratios is 0.975 to 1.020 (r=4) and 0.990 to 1.016 (r=16). Both CIs contain 1.
- At d=0 the two arms are nearly indistinguishable within each treatment. R_A/R_AMIN is 1.012 (second) and 1.011 (inline) at r=4,
  and 0.994 and 1.000 at r=16. q is near k in both arms (r=4: 2.038/1.992 and 1.010/1.011; r=16: 2.138/2.155 and 1.024/1.031).
  W is similar across arms (r=4 second: 9446 for A against 9553 for AMIN). At d=20 and d=200, Lease W is 2 to 8 times CoarseLock W, and the ratio of ratios is 0.81 to 0.91.
  The data say only that at d=0 the arm contrast that H-CA2 needs is essentially absent.

### 3.3 H-CA4, the two Lease d=20 `second` cells
| | CA_r04_d0020_second_AMIN | CA_r16_d0020_second_AMIN |
|---|---|---|
| q per trial | 1.1849 to 1.1959 (SD 0.0041) | 1.3160 to 1.3347 (SD 0.0057) |
| k measured | 2.0000 (all trials) | 2.0000 (all trials) |
| x | 0.757 to 0.778, m = 1 | 0.624 to 0.658, m = 1 |
| h / o (us) | 1.86 to 1.92 / 34.7 to 35.0 | 1.79 to 1.83 / 40.2 to 41.2 |
| step error per trial | +0.672 to +0.688 (mean +0.681, CI [0.677, 0.685], outside) | +0.499 to +0.520 (mean +0.509, CI [0.505, 0.514], outside) |
| smooth error per trial | +0.321 to +0.331 (mean +0.325) | +0.312 to +0.333 (mean +0.320) |
| corr(x, step error) / corr(x, smooth error) | +0.99 / -0.99 | +0.96 / -0.98 |
| boundary-excluded trials | none (x < 0.9) | none |
| flushes | 15 | 10 to 11 |

- Both predictors over-predict in every trial. Within each cell, the step error rises with x, because step is flat at k while q falls as x rises.
  The smooth error falls with x. The within-cell x range is narrow (0.02 to 0.035), so these correlations are descriptive only.
- Observed k/q is 1.68 (r=4) and 1.51 (r=16) windows per read, against step 1 and smooth 1.27 and 1.14.
- The matching CoarseLock cells pass (error -0.003 and -0.010). The Lease `inline` cells at d=20 pass but are not small: +0.105 at r=4
  (which fails at 0.10) and +0.062 at r=16. For comparison, the 20 us reader delay appears in o under Lease (o of about 35 to 41 us) and in h under
  CoarseLock (h of about 31.6 us, o of about 0.9 us at r=4), as expected from where each arm places the delay relative to the lock.
- Boundary exclusions in A (15 trials, all Lease, none in a failing cell): CA_r04_d2000_second_AMIN t01, t02, t03, t05, t09 (5 of 10);
  CA_r04_d2000_inline_AMIN t01, t05; CA_r16_d0200_second_AMIN t03, t07, t09, t10; CA_r16_d2000_second_AMIN t05, t09;
  CA_r16_d2000_inline_AMIN t05, t09. Every cell with exclusions passes.

## 4. D3 overlap, descriptive (`scripts/d3_shift.py`, output in `d3_shift.txt`)
For each of the 32 cells, the overlap trials (rounds 9 and 10 for most entries; round 10 only for CA_r04_d2000) are compared with the
cell's earlier rounds:
- The mean shift is about 0 for all three outcomes: q -0.02%, R -0.06%, W -0.04%. The per-cell ranges are q -1.5 to +2.0%, R -1.1 to +1.1% and W
  -2.1 to +1.7%. The signs are balanced (positive z in 18/32, 15/32 and 16/32 cells).
- Overlap trials falling outside the range of the same cell's earlier trials: q 19/60, R 13/60, W 14/60. Under exchangeability about
  13 of 60 would be expected (2/9 for 8 earlier rounds), so q is slightly above that and R and W are at it.
- Largest standardized shift: CA_r16_d0200_second_A q, with rounds 9 and 10 at 2.0257 and 2.0214 against 2.0183 to 2.0199 earlier (z +7). This is an absolute
  shift of +0.2%, well inside the band, and W is unchanged. The other cells with |z| > 2 are CA_r04_d2000_second_A R and W (+0.6%, a single round)
  and CA_r16_d2000_second_A q (+0.05%).
- No systematic shift is visible. The failing settings are unaffected: CA_r16_d0000_second q is +0.00%, and the d=20 Lease cells shift by +0.09% and -0.60%.

## 5. Concerns and observations
Ideas, not findings. Any mechanism mentioned would need its own preregistered test.
1. **q > k at d=0.** H-CA1's r=16 d=0 failure lies above k, and the Lease arm shows the same pattern. Neither predictor can exceed k, by design. Idea
   for a future test: trace repeat_share at d=0. B only covers d = 20 and 200, so B cannot address it.
2. **H-CA4 Lease d=20 `second`.** Both predictors over-predict at x of about 0.6 to 0.8. The x_q_model docstring already notes that under k=2 the
   commit-to-flush-check window is much shorter than the other window (phase mean of about 35 ns at r16 d0). The model's equal-window assumption is therefore a candidate,
   to be tested with traced windows in a preregistered follow-up, not concluded here.
3. **Resolution of H-CA4.** All 16 CoarseLock cells have m = 1 and q_hat = k, so their H-CA4 passes are close to a restatement of H-CA1 at
   a looser tolerance and test no window counting. Of the Lease cells, only m = 1 and m = 4 cells are within the 0.15 resolution
   (m <= 6). The m = 7 to 8 and m = 36 to 76 cells test proportionality only (Section 7.3 states this).
4. **Bimodality and boundary exclusion.** CA_r16_d0200_second_AMIN shows two states that track flush count: 13 flushes, W of about 9260, x of about 6.7,
   q of about 0.264; or 14 flushes, W of about 9580, x of about 7.0, q of about 0.252. The boundary rule removes 4 of the 5 trials in the 14-flush state (x near 7),
   so the scored n = 6 comes mostly from one state. The cell passes either way: step +0.071 scored, and the excluded trials have errors of -0.018 to +0.117.
5. **Smooth vs CoarseLock.** Smooth under-predicts CoarseLock at d=2000 (x 0.6 to 0.8, q of about k). This is consistent with CoarseLock reader cycles not
   varying by a window, which smooth assumes they do. Report it as a secondary-predictor result. It is not a reason to switch predictors.
6. **Provenance limits.** The D3 commit (11:14:14) precedes the analysis commit (11:16:26) by about 2 minutes. Commit order is
   consistent with "before any outcome was analysed", but it cannot prove it. The filtered D3 ledger is not archived (2.4).

## Files
- `REPORT.md` (this file); `clcoupling.json` (rerun, identical); `clcoupling_D3.json` (sensitivity rerun); `d3copy/` (filtered copy)
- `scripts/verify.py`, `verify.json` (independent recomputation); `scripts/d3_shift.py`, `d3_shift.txt`; `sums.txt`
