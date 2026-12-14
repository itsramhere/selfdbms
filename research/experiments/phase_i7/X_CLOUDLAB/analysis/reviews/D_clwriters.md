# Campaign D (X-clwriters-v1): review of the frozen analysis

Reviewer scope: read-only. Repository `/home/user/selfdbms` at HEAD `9abf0a9` (analysis code last changed in `0f21bd0`, before the D2/D3 commits; trials record `git_revision` 3e5dddb, tree clean). Campaign dir: `scratch/cl/clwriters` (160 trials, 160 SUCCESS, attempt 1 each, no retries). Independent scripts: `scratch/tools/verify_d.py` and `describe_d.py` (do not import the frozen analysis; recompute q, k, x, m, both predictors, boundary flags, band tests, Holm, model cells and D3 units from raw artifacts and the ledger).

## Verdict table

| Item | Committed | Independent recomputation | Agree? |
|---|---|---|---|
| Rerun of frozen analysis (`clwriters.json`) | sha256 2776aead...598e | byte-identical (`cmp` clean) | yes |
| Rerun of D3 sensitivity (`sensitivity_D3/clwriters.json`, `--allow-partial` on `sens_clwriters`) | as committed | byte-identical | yes |
| H-CD1 (8 CoarseLock bands, Holm 8) | supported, 8/8 | 8/8: every 95% t CI inside its band and every Holm p < 1e-23; means 2.0007 to 2.0018 (k=2), 1.0009 to 1.0017 (k=1) | yes |
| Coupling boundary (descriptive) | none up to w=8 | none | yes |
| H-CD2 (16 model cells, step, 0.15) | not supported, 12/16 | 12/16; fails CD_w{1,2,4,8}_inline AMIN (step mean error +0.192, +0.177, +0.171, +0.167) | yes |
| H-CD2 sensitivity, step @0.10 / @0.20 | 11/16 / 16/16 | 11/16 / 16/16 | yes |
| H-CD2 smooth @0.10 / 0.15 / 0.20 | 16/16 each | 16/16 each (tightest: CD_w4_second AMIN +0.0985 at 0.10) | yes |
| D3 sensitivity H-CD1 | inconclusive (partial), 8/8 bands pass | 8/8 bands pass (n=4 or 5) | yes |
| D3 sensitivity H-CD2 | not supported, 11/16 (adds CD_w1_second AMIN, +0.154, n=4) | 11/16, CD_w1_second AMIN +0.1541 | yes |
| D3 dropped units | 23 of 40 entry-rounds | 23 entry-rounds, 88 trials overlapping; my keep-set equals the sensitivity ledger exactly | yes |
| Conflict counts must be zero | not reported in JSON or RESULTS.md | 0 in all 160 trials (sum of per-writer `conflict_aborts`); also 0 engine errors, 0 validation errors, 0 compactions | yes (but unreported) |
| Per-trial `measured_flushes`, `final_sstables` | present per trial in JSON; not in RESULTS.md | identical; `final_sstables = 4 + measured_flushes` in every trial | yes |
| RESULTS.md statements about D | see Section 3 | all numbers correct; two presentational issues | yes, with notes |

Per-trial agreement: q identical to the artifact `coupling.q` and to the committed JSON (max relative difference 2.6e-16); x identical (max difference 0); k identical. Disagreements between my recomputation and the committed outputs: **none**.

## 1. Rerun

`python3 research/experiments/analysis/x_cloudlab_analyze.py clwriters <dir> --out reports/D/clwriters.json` exits 0 and is byte-identical to the committed file (both sha256 `2776aeadd02837dab4bbe77d31f3a9b4e6c291c0f167d5c1757226b86f68598e`). The D3 sensitivity rerun on `cl/sens_clwriters` with `--allow-partial` is also byte-identical to `analysis/sensitivity_D3/clwriters.json`.

## 2. Independent verification of H-CD1 and H-CD2

H-CD1: q = R/(rW) from in-window completed operations divided by the measured window; per-entry arithmetic mean over 10 rounds, 95% t CI, one-sided t tests against each band edge, p = max, Holm over 8. All eight pass both the CI-inside-band rule and Holm p < .05. Matches the committed means, CI lower bounds, raw p and Holm p to 1e-9 relative.

H-CD2: k = `acquisitions_per_commit`, h and o = phase-stat means, C = 1/(kW), x = (h+o)/C, m = max(1, ceil(x)), step = k/m, smooth = k/max(1, x+1/2), boundary if x >= 0.9 and |x - round(x)| < 0.10. Scored = not boundary and q > 0. Per-cell means and pass/fail at 0.10/0.15/0.20 for both predictors match every committed cell, in the primary and the D3 analysis.

| Cell (AMIN = Lease) | scored n / 10 | mean x | m | step error (95% CI) | CI class | smooth error |
|---|---|---|---|---|---|---|
| CD_w1_second AMIN | 10 | 3.68 | 4 | +0.143 (0.126, 0.159) | indeterminate | +0.093 |
| CD_w1_inline AMIN | 3 | 1.92 | 2 | +0.192 (0.158, 0.226) | outside | +0.017 |
| CD_w2_inline AMIN | 8 | 1.84 | 2 | +0.177 (0.159, 0.196) | outside | +0.012 |
| CD_w4_inline AMIN | 10 | 1.81 | 2 | +0.171 (0.155, 0.187) | outside | +0.012 |
| CD_w8_inline AMIN | 10 | 1.80 | 2 | +0.167 (0.147, 0.187) | indeterminate | +0.013 |
| other Lease second cells (w=2,4,8) | 10 | 3.44 to 3.47 | 4 | +0.082 to +0.091 | inside | +0.096 to +0.099 |
| all 8 CoarseLock cells | 10 | 0.53 to 0.60 | 1 | -0.0004 to -0.0009 | inside | -0.033 (k=1), -0.092 (k=2) |

## 3. RESULTS.md statements about D, checked against the JSON

Correct: H-CD1 supported 8/8, q ranges 2.0007 to 2.0018 and 1.0009 to 1.0017, no coupling boundary up to 8 writers; H-CD2 not supported 12/16, all four failures Lease k=1; failure table values (x 1.92/1.84/1.81/1.80, observed q 0.41/0.42/0.43/0.43, step error +0.19/+0.18/+0.17/+0.17, smooth error +0.02/+0.01/+0.01/+0.01); "D passes only at 0.20" for step; "smooth would pass D at all three tolerances"; D3: 23 of 40 entry-rounds dropped, 4 to 5 rounds left, H-CD1 inconclusive with 8/8 passing, CD_w1_second AMIN 0.143 (CI 0.126 to 0.159) to 0.154 (n=4); no primary verdict replaced.

Notes (presentational, no number wrong):
1. The failure table mixes bases. x, observed q and smooth q-hat are all-trial means, while the step error is over scored trials only. For CD_w1_inline AMIN only 3 of 10 trials are scored (7 are boundary-flagged), so 0.50/0.41 - 1 = +0.23 (the all-trial error, 0.231 in the JSON) differs from the printed +0.19. A footnote would prevent a reader from recomputing a mismatch.
2. "the four failures sit between integers (x near 1.8 to 1.9), where the step model jumps": the step model is flat at k/2 over 1 < x <= 2 and jumps at x = 2; these cells sit just below that jump. Wording, not substance.
3. "No primary verdict changes" is right in the sense of D3 (primary not replaced), but the H-CD1 label does go from supported to inconclusive in the sensitivity run (because of missing planned units, as the table says), and H-CD2's failing set grows from 4 to 5 cells. RESULTS.md says both; fine.
4. RESULTS.md reports none of D's preregistered descriptive items (throughput, write latency, share CV, conflict counts, flushes/SSTables; Section 6 and decision 8 say flushes "are reported"). They are below.

## 4. Preregistered descriptive items

### Table D-desc: descriptive outcomes per entry x treatment x arm (10 trials each, means unless noted)

W = aggregate in-window commits/s; per-writer = W/w with min..max over all writers of all 10 trials; write p50/p99 = mean over trials of the trial-level write latency percentiles (us); pw p99 max = largest per-writer p99 (us); CV = writers' share CV (sample SD / mean of per-writer completed commits, the artifact's writer_share_cv; 0 at w=1); conflicts = sum of per-writer conflict_aborts; flushes and final SSTables as min..max over trials.

| Entry | Treat | Arm | W (sd) | per-writer mean [min..max] | R | q | write p50 | write p99 | pw p99 max | CV mean [max] | conflicts | flushes | final SST |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CD_w1 | second | A | 3639 (17) | 3639 [3598..3656] | 29133 | 2.0014 | 268 | 560 | 565 | 0.0000 [0.0000] | 0 | 5..5 | 9..9 |
| CD_w1 | second | AMIN | 11144 (154) | 11144 [10830..11326] | 19510 | 0.4378 | 82 | 252 | 255 | 0.0000 [0.0000] | 0 | 16..16 | 20..20 |
| CD_w1 | inline | A | 4944 (30) | 4944 [4905..4998] | 19793 | 1.0009 | 197 | 425 | 430 | 0.0000 [0.0000] | 0 | 7..7 | 11..11 |
| CD_w1 | inline | AMIN | 11381 (185) | 11381 [11043..11587] | 18495 | 0.4064 | 80 | 240 | 243 | 0.0000 [0.0000] | 0 | 16..17 | 20..21 |
| CD_w2 | second | A | 3634 (16) | 1817 [1797..1827] | 29098 | 2.0018 | 305 | 1833 | 1843 | 0.0014 [0.0035] | 0 | 5..5 | 9..9 |
| CD_w2 | second | AMIN | 10774 (112) | 5387 [5328..5487] | 19813 | 0.4598 | 87 | 1221 | 1221 | 0.0030 [0.0076] | 0 | 15..16 | 19..20 |
| CD_w2 | inline | A | 4948 (34) | 2474 [2446..2499] | 19812 | 1.0010 | 214 | 1816 | 1827 | 0.0019 [0.0030] | 0 | 7..7 | 11..11 |
| CD_w2 | inline | AMIN | 11025 (156) | 5512 [5384..5627] | 18608 | 0.4221 | 84 | 1274 | 1278 | 0.0013 [0.0025] | 0 | 16..16 | 20..20 |
| CD_w4 | second | A | 3646 (8) | 912 [761..1138] | 29191 | 2.0016 | 437 | 3216 | 3260 | 0.0882 [0.1690] | 0 | 5..5 | 9..9 |
| CD_w4 | second | AMIN | 10722 (165) | 2681 [2514..2825] | 19815 | 0.4622 | 89 | 2848 | 3015 | 0.0291 [0.0524] | 0 | 15..16 | 19..20 |
| CD_w4 | inline | A | 4961 (36) | 1240 [943..1496] | 19866 | 1.0011 | 572 | 1942 | 1982 | 0.1224 [0.1731] | 0 | 7..7 | 11..11 |
| CD_w4 | inline | AMIN | 10936 (126) | 2734 [2325..3344] | 18683 | 0.4272 | 91 | 1386 | 1401 | 0.0723 [0.1679] | 0 | 16..16 | 20..20 |
| CD_w8 | second | A | 3667 (10) | 458 [409..521] | 29350 | 2.0007 | 2595 | 3749 | 3801 | 0.0470 [0.0655] | 0 | 5..5 | 9..9 |
| CD_w8 | second | AMIN | 10794 (113) | 1349 [1256..1461] | 19788 | 0.4584 | 93 | 3883 | 4014 | 0.0358 [0.0479] | 0 | 15..16 | 19..20 |
| CD_w8 | inline | A | 4982 (32) | 623 [591..671] | 19964 | 1.0017 | 1602 | 2713 | 2753 | 0.0291 [0.0380] | 0 | 7..7 | 11..11 |
| CD_w8 | inline | AMIN | 10923 (165) | 1365 [1237..1485] | 18733 | 0.4289 | 1043 | 1454 | 1475 | 0.0458 [0.0569] | 0 | 15..16 | 19..20 |

final_sstables == 4 + measured_flushes in every trial: True. Compactions: 0. Conflicts: 0; per-writer errors 0; engine error ops 0; validation errors 0.


Writers' share CV is not in the committed JSON (the frozen `phase_outcomes` keeps per-writer rows but not `writer_share_cv` or `conflict_aborts`); values here are the artifact's `coupling.writer_share_cv`, which I reproduced as sample SD / mean of per-writer in-window commits (max difference 4e-17). Per-writer write p50/p99 are null in the committed JSON (see Section 7, item 1); the "pw p99 max" column is computed from the raw artifacts.

Observations (descriptive): aggregate W is essentially flat in w within each treatment x arm (CoarseLock about 3,640/s at k=2 and 4,950/s at k=1; Lease 10,700 to 11,400/s), so per-writer throughput falls as 1/w. Write p99 rises with w (CoarseLock k=2: 0.56 ms at w=1 to 3.7 ms at w=8). Share CV is largest at w=4 under CoarseLock (0.088 k=2, 0.122 k=1, max 0.17), smaller at w=8 (0.047, 0.029). Lease flushes 15 to 17 times per window (final 19 to 21 SSTables) against 5 (k=2) or 7 (k=1) for CoarseLock, because it commits 2 to 3 times as fast with the same 1 MiB memtable; the preregistration's container estimate was 4 flushes at w=8.

### Table D-flush: measured_flushes / final_sstables per trial, by round

| Cell | Arm | t01 | t02 | t03 | t04 | t05 | t06 | t07 | t08 | t09 | t10 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| CD_w1_second | A | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 |
| CD_w1_second | AMIN | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 |
| CD_w1_inline | A | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 |
| CD_w1_inline | AMIN | 16/20 | 17/21 | 17/21 | 17/21 | 17/21 | 16/20 | 17/21 | 17/21 | 16/20 | 16/20 |
| CD_w2_second | A | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 |
| CD_w2_second | AMIN | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 15/19 | 16/20 | 16/20 | 16/20 | 16/20 |
| CD_w2_inline | A | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 |
| CD_w2_inline | AMIN | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 |
| CD_w4_second | A | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 |
| CD_w4_second | AMIN | 16/20 | 16/20 | 16/20 | 15/19 | 16/20 | 16/20 | 15/19 | 15/19 | 16/20 | 16/20 |
| CD_w4_inline | A | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 |
| CD_w4_inline | AMIN | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 |
| CD_w8_second | A | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 | 5/9 |
| CD_w8_second | AMIN | 16/20 | 16/20 | 15/19 | 16/20 | 15/19 | 16/20 | 15/19 | 16/20 | 16/20 | 16/20 |
| CD_w8_inline | A | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 | 7/11 |
| CD_w8_inline | AMIN | 16/20 | 16/20 | 16/20 | 16/20 | 16/20 | 15/19 | 16/20 | 16/20 | 16/20 | 16/20 |


## 5. The H-CD2 failures (descriptive only)

### Table D-res: H-CD2 Lease inline trials (and CD_w1_second AMIN), residuals vs x

| Trial | round | overlap | x | dist to int | boundary | q | step q-hat | step err | smooth q-hat | smooth err |
|---|---|---|---|---|---|---|---|---|---|---|
| CD_w1_inline_t01_AMIN | 1 | Y | 1.847 | 0.153 |  | 0.4190 | 0.5001 | +0.1935 | 0.4262 | +0.0172 |
| CD_w1_inline_t02_AMIN | 2 | Y | 1.973 | 0.027 | Y | 0.3981 | 0.5001 | +0.2562 | 0.4044 | +0.0160 |
| CD_w1_inline_t03_AMIN | 3 | Y | 1.963 | 0.037 | Y | 0.3997 | 0.5001 | +0.2511 | 0.4061 | +0.0160 |
| CD_w1_inline_t04_AMIN | 4 | Y | 1.948 | 0.052 | Y | 0.4026 | 0.5001 | +0.2420 | 0.4086 | +0.0148 |
| CD_w1_inline_t05_AMIN | 5 | Y | 1.989 | 0.011 | Y | 0.3952 | 0.5001 | +0.2653 | 0.4018 | +0.0167 |
| CD_w1_inline_t06_AMIN | 6 |  | 1.918 | 0.082 | Y | 0.4071 | 0.5001 | +0.2284 | 0.4136 | +0.0160 |
| CD_w1_inline_t07_AMIN | 7 |  | 1.947 | 0.053 | Y | 0.4025 | 0.5001 | +0.2426 | 0.4088 | +0.0157 |
| CD_w1_inline_t08_AMIN | 8 |  | 1.959 | 0.041 | Y | 0.4003 | 0.5001 | +0.2493 | 0.4068 | +0.0163 |
| CD_w1_inline_t09_AMIN | 9 |  | 1.817 | 0.183 |  | 0.4246 | 0.5001 | +0.1777 | 0.4316 | +0.0165 |
| CD_w1_inline_t10_AMIN | 10 |  | 1.868 | 0.132 |  | 0.4150 | 0.5001 | +0.2049 | 0.4224 | +0.0178 |
| CD_w2_inline_t01_AMIN | 1 | Y | 1.892 | 0.108 |  | 0.4126 | 0.5001 | +0.2119 | 0.4182 | +0.0135 |
| CD_w2_inline_t02_AMIN | 2 | Y | 1.780 | 0.220 |  | 0.4327 | 0.5001 | +0.1558 | 0.4386 | +0.0137 |
| CD_w2_inline_t03_AMIN | 3 | Y | 1.902 | 0.098 | Y | 0.4113 | 0.5001 | +0.2159 | 0.4164 | +0.0124 |
| CD_w2_inline_t04_AMIN | 4 | Y | 1.806 | 0.194 |  | 0.4287 | 0.5001 | +0.1665 | 0.4337 | +0.0116 |
| CD_w2_inline_t05_AMIN | 5 | Y | 1.912 | 0.088 | Y | 0.4101 | 0.5001 | +0.2195 | 0.4147 | +0.0114 |
| CD_w2_inline_t06_AMIN | 6 |  | 1.756 | 0.244 |  | 0.4375 | 0.5001 | +0.1430 | 0.4433 | +0.0132 |
| CD_w2_inline_t07_AMIN | 7 |  | 1.853 | 0.147 |  | 0.4204 | 0.5001 | +0.1897 | 0.4251 | +0.0113 |
| CD_w2_inline_t08_AMIN | 8 |  | 1.835 | 0.165 |  | 0.4233 | 0.5001 | +0.1814 | 0.4283 | +0.0117 |
| CD_w2_inline_t09_AMIN | 9 |  | 1.824 | 0.176 |  | 0.4256 | 0.5001 | +0.1751 | 0.4303 | +0.0111 |
| CD_w2_inline_t10_AMIN | 10 |  | 1.859 | 0.141 |  | 0.4188 | 0.5001 | +0.1941 | 0.4240 | +0.0125 |
| CD_w4_inline_t01_AMIN | 1 | Y | 1.745 | 0.255 |  | 0.4401 | 0.5001 | +0.1362 | 0.4455 | +0.0122 |
| CD_w4_inline_t02_AMIN | 2 | Y | 1.844 | 0.156 |  | 0.4222 | 0.5001 | +0.1845 | 0.4268 | +0.0108 |
| CD_w4_inline_t03_AMIN | 3 | Y | 1.818 | 0.182 |  | 0.4266 | 0.5001 | +0.1723 | 0.4314 | +0.0113 |
| CD_w4_inline_t04_AMIN | 4 | Y | 1.736 | 0.264 |  | 0.4416 | 0.5001 | +0.1325 | 0.4473 | +0.0128 |
| CD_w4_inline_t05_AMIN | 5 | Y | 1.857 | 0.143 |  | 0.4187 | 0.5001 | +0.1943 | 0.4244 | +0.0135 |
| CD_w4_inline_t06_AMIN | 6 | Y | 1.825 | 0.175 |  | 0.4254 | 0.5001 | +0.1755 | 0.4302 | +0.0112 |
| CD_w4_inline_t07_AMIN | 7 |  | 1.852 | 0.148 |  | 0.4193 | 0.5001 | +0.1926 | 0.4253 | +0.0142 |
| CD_w4_inline_t08_AMIN | 8 |  | 1.860 | 0.140 |  | 0.4185 | 0.5001 | +0.1950 | 0.4238 | +0.0127 |
| CD_w4_inline_t09_AMIN | 9 |  | 1.814 | 0.186 |  | 0.4274 | 0.5001 | +0.1700 | 0.4322 | +0.0111 |
| CD_w4_inline_t10_AMIN | 10 |  | 1.787 | 0.213 |  | 0.4316 | 0.5001 | +0.1587 | 0.4373 | +0.0132 |
| CD_w8_inline_t01_AMIN | 1 | Y | 1.773 | 0.227 |  | 0.4337 | 0.5002 | +0.1533 | 0.4401 | +0.0147 |
| CD_w8_inline_t02_AMIN | 2 | Y | 1.797 | 0.203 |  | 0.4309 | 0.5002 | +0.1608 | 0.4355 | +0.0107 |
| CD_w8_inline_t03_AMIN | 3 | Y | 1.849 | 0.151 |  | 0.4202 | 0.5001 | +0.1903 | 0.4259 | +0.0136 |
| CD_w8_inline_t04_AMIN | 4 | Y | 1.733 | 0.267 |  | 0.4422 | 0.5003 | +0.1313 | 0.4482 | +0.0134 |
| CD_w8_inline_t05_AMIN | 5 | Y | 1.858 | 0.142 |  | 0.4188 | 0.5002 | +0.1943 | 0.4243 | +0.0130 |
| CD_w8_inline_t06_AMIN | 6 |  | 1.715 | 0.285 |  | 0.4464 | 0.5003 | +0.1207 | 0.4516 | +0.0117 |
| CD_w8_inline_t07_AMIN | 7 |  | 1.862 | 0.138 |  | 0.4180 | 0.5002 | +0.1967 | 0.4235 | +0.0132 |
| CD_w8_inline_t08_AMIN | 8 |  | 1.772 | 0.228 |  | 0.4348 | 0.5003 | +0.1507 | 0.4403 | +0.0127 |
| CD_w8_inline_t09_AMIN | 9 |  | 1.840 | 0.160 |  | 0.4223 | 0.5002 | +0.1844 | 0.4275 | +0.0122 |
| CD_w8_inline_t10_AMIN | 10 |  | 1.843 | 0.157 |  | 0.4215 | 0.5002 | +0.1868 | 0.4270 | +0.0132 |
| CD_w1_second_t01_AMIN | 1 | Y | 3.625 | 0.375 |  | 0.4442 | 0.5000 | +0.1257 | 0.4848 | +0.0915 |
| CD_w1_second_t02_AMIN | 2 | Y | 3.676 | 0.324 |  | 0.4382 | 0.5000 | +0.1411 | 0.4789 | +0.0929 |
| CD_w1_second_t03_AMIN | 3 | Y | 3.476 | 0.476 |  | 0.4575 | 0.5000 | +0.0929 | 0.5030 | +0.0995 |
| CD_w1_second_t04_AMIN | 4 | Y | 3.777 | 0.223 |  | 0.4294 | 0.5000 | +0.1645 | 0.4677 | +0.0892 |
| CD_w1_second_t05_AMIN | 5 | Y | 3.721 | 0.279 |  | 0.4340 | 0.5000 | +0.1521 | 0.4738 | +0.0918 |
| CD_w1_second_t06_AMIN | 6 | Y | 3.647 | 0.353 |  | 0.4417 | 0.5000 | +0.1321 | 0.4823 | +0.0920 |
| CD_w1_second_t07_AMIN | 7 |  | 3.772 | 0.228 |  | 0.4289 | 0.5000 | +0.1658 | 0.4682 | +0.0916 |
| CD_w1_second_t08_AMIN | 8 |  | 3.710 | 0.290 |  | 0.4348 | 0.5000 | +0.1499 | 0.4751 | +0.0926 |
| CD_w1_second_t09_AMIN | 9 |  | 3.769 | 0.231 |  | 0.4292 | 0.5000 | +0.1649 | 0.4684 | +0.0914 |
| CD_w1_second_t10_AMIN | 10 |  | 3.655 | 0.345 |  | 0.4402 | 0.5000 | +0.1359 | 0.4813 | +0.0935 |


### Table D-m: measured windows per read (k/q) vs x, Lease cells

| Cell | x mean | x+1/2 | measured k/q mean | m (step) | k/q - x |
|---|---|---|---|---|---|
| CD_w1_second | 3.683 | 4.183 | 4.570 | [4] | +0.887 |
| CD_w1_inline | 1.923 | 2.423 | 2.462 | [2] | +0.539 |
| CD_w2_second | 3.469 | 3.969 | 4.351 | [4] | +0.882 |
| CD_w2_inline | 1.842 | 2.342 | 2.371 | [2] | +0.529 |
| CD_w4_second | 3.442 | 3.942 | 4.330 | [4] | +0.888 |
| CD_w4_inline | 1.814 | 2.314 | 2.342 | [2] | +0.528 |
| CD_w8_second | 3.473 | 3.973 | 4.364 | [4] | +0.891 |
| CD_w8_inline | 1.804 | 2.304 | 2.334 | [2] | +0.530 |


What the tables show:
- In all four failing cells the step prediction is the same constant, k/2 = 0.500, for every trial (m = 2, x in 1.72 to 1.99). Observed q is 0.395 to 0.446, so the step error ranges from +0.12 to +0.27 per trial and moves almost one-for-one with x: it is smallest where x is furthest below 2 (CD_w8_inline t06, x 1.715, +0.121) and largest next to the jump (CD_w1_inline t05, x 1.989, +0.265).
- The smooth residual is flat at +1.1% to +1.8% across the same x range, in every trial, scored or boundary. Measured windows per read, k/q, average x + 0.53 in the four inline Lease cells, against x + 1/2 assumed by the smooth predictor and ceil(x) = 2 by the step predictor.
- Boundary exclusion removes 7 of 10 trials of CD_w1_inline AMIN and 2 of 10 of CD_w2_inline AMIN. The excluded trials are those with x closest to 2, where step error is largest; on all 10 trials the step errors would be +0.231 and +0.185. Exclusion therefore makes the failing cells look better, not worse, and the CD_w1 cell is judged on 3 trials (rounds 1, 9, 10).
- The failing cells are graded by w only through x: mean x falls from 1.92 (w=1) to 1.80 (w=8), and the step error falls with it (0.192 to 0.167). Whether a cell lands just below 2 is set by how h + o compares with C (about 88 to 92 us at k=1), not by a change in the step model's prediction.
- CD_w1_second AMIN (x 3.48 to 3.78, m = 4): per-trial step errors +0.093 to +0.166; 4 of 10 trials exceed 0.15. The mean, +0.1425 (CI 0.126 to 0.159, indeterminate), sits 0.0075 under the line. In the D3 subset (rounds 7 to 10) the four trials are +0.166, +0.150, +0.165, +0.136, mean +0.154. The crossing comes from dropping six earlier trials whose mean error was +0.135; it is within the cell's run-to-run spread (Section 6). The smooth error in this cell is a stable +0.09. In all Lease k=2 cells k/q is about x + 0.89, i.e. smooth under-predicts the windows per read by about 0.39 window at k=2, while it is within 0.03 window at k=1.

Post hoc idea, not a finding: Lease readers' cycle times (o has SD of the same order as its mean, e.g. 133 us vs 161 us in CD_w8_inline_t01_AMIN) vary by more than one window, which is the smooth model's stated assumption; the step model's equal-cycle assumption may simply not hold for Lease, whose reader I/O is outside the lock. The extra 0.39 window at k=2 might be the unequal-window effect (commit-to-flush-check window much shorter than the next) noted as an inspection-paradox caveat in `x_q_model.py`. Neither was tested.

## 6. D3 overlap trials vs later rounds of the same cells (descriptive only)

88 of 160 trials overlap the D3 windows (all of rounds 1 to 5 and parts of round 6; the 19:00 copy hits CD_w1_second t06 and CD_w2 t06 A trials). Overlap is completely confounded with round order (early vs late), so any difference is also a time trend.

### Table D-ov: trials overlapping the D3 window vs the other trials of the same cell (descriptive)

Difference = mean(overlap) / mean(non-overlap) - 1. Welch p is descriptive only (unplanned, unadjusted, confounded with round order).

| Cell | Arm | n ov/non | W diff | R diff | q diff | o diff | x diff | step err ov / non | write p99 diff | Welch p (q) |
|---|---|---|---|---|---|---|---|---|---|---|
| CD_w1_second | A | 6/4 | +0.46% | +0.46% | +0.005% | -0.18% | +0.82% | -0.001 / -0.001 | +0.43% | 0.58 |
| CD_w1_second | AMIN | 6/4 | -1.02% | +0.68% | +1.738% | -0.98% | -1.96% | +0.135 / +0.154 | +0.37% | 0.16 |
| CD_w1_inline | A | 5/5 | -0.34% | -0.34% | +0.002% | +0.02% | -0.50% | -0.001 / -0.001 | +0.00% | 0.66 |
| CD_w1_inline | AMIN | 5/5 | +1.09% | -0.62% | -1.698% | +1.13% | +2.22% | +0.242 / +0.221 | +0.00% | 0.29 |
| CD_w2_second | A | 6/4 | -0.55% | -0.55% | +0.000% | -0.79% | -0.94% | -0.001 / -0.001 | -0.33% | 1 |
| CD_w2_second | AMIN | 5/5 | +1.22% | -0.69% | -1.873% | +1.27% | +2.51% | +0.098 / +0.077 | +0.00% | 0.082 |
| CD_w2_inline | A | 6/4 | -1.00% | -1.00% | -0.004% | +0.98% | -1.94% | -0.001 / -0.001 | +0.15% | 0.4 |
| CD_w2_inline | AMIN | 5/5 | +1.08% | -0.37% | -1.419% | +0.70% | +1.80% | +0.194 / +0.177 | -0.39% | 0.34 |
| CD_w4_second | A | 6/4 | -0.15% | -0.15% | +0.002% | -0.50% | -0.44% | -0.001 / -0.001 | +0.04% | 0.89 |
| CD_w4_second | AMIN | 6/4 | +0.60% | -0.18% | -0.827% | +0.39% | +0.96% | +0.086 / +0.077 | -0.43% | 0.67 |
| CD_w4_inline | A | 6/4 | -0.68% | -0.68% | +0.003% | +0.36% | -1.13% | -0.001 / -0.001 | +0.42% | 0.63 |
| CD_w4_inline | AMIN | 6/4 | -0.63% | +0.51% | +1.158% | -0.71% | -1.32% | +0.166 / +0.179 | -0.05% | 0.36 |
| CD_w8_second | A | 5/5 | -0.03% | -0.04% | -0.007% | +0.45% | -0.00% | -0.000 / -0.000 | +0.35% | 0.15 |
| CD_w8_second | AMIN | 5/5 | -0.74% | +0.44% | +1.181% | -0.67% | -1.39% | +0.085 / +0.098 | +0.34% | 0.29 |
| CD_w8_inline | A | 5/5 | -0.09% | -0.09% | +0.007% | +0.31% | -0.13% | -0.001 / -0.001 | +0.00% | 0.54 |
| CD_w8_inline | AMIN | 5/5 | -0.20% | -0.05% | +0.137% | -0.05% | -0.26% | +0.166 / +0.168 | +0.34% | 0.93 |


### Table D-trend: Spearman rank correlation with round (all 10 trials), selected measures

| Cell | Arm | rho(W, round) | rho(q, round) | rho(x, round) |
|---|---|---|---|---|
| CD_w1_second | A | -0.48 | -0.16 | -0.49 |
| CD_w1_second | AMIN | +0.37 | -0.44 | +0.35 |
| CD_w1_inline | A | +0.30 | -0.14 | +0.22 |
| CD_w1_inline | AMIN | -0.33 | +0.33 | -0.37 |
| CD_w2_second | A | +0.65 | -0.37 | +0.67 |
| CD_w2_second | AMIN | -0.13 | +0.19 | -0.19 |
| CD_w2_inline | A | +0.52 | +0.14 | +0.53 |
| CD_w2_inline | AMIN | -0.12 | +0.09 | -0.09 |
| CD_w4_second | A | -0.10 | +0.16 | +0.12 |
| CD_w4_second | AMIN | +0.01 | -0.01 | +0.01 |
| CD_w4_inline | A | +0.09 | -0.44 | -0.01 |
| CD_w4_inline | AMIN | +0.21 | -0.19 | +0.19 |
| CD_w8_second | A | +0.32 | +0.64 | +0.25 |
| CD_w8_second | AMIN | +0.41 | -0.36 | +0.36 |
| CD_w8_inline | A | -0.13 | +0.03 | -0.10 |
| CD_w8_inline | AMIN | +0.27 | -0.15 | +0.15 |

Reading:
- CoarseLock: q differs by less than 0.01% between overlap and later trials in every cell; W differs by at most 1.0%. No sign of an effect.
- Lease: q differs by 0.1% to 1.9%, with mixed sign (+1.7% w1_second, -1.7% w1_inline, -1.9% w2_second, +1.2% w4_inline, ...), none with an unadjusted Welch p below 0.08 across 16 looks. The changes in q are mirrored by opposite changes in o and x (e.g. w2_second: o +1.3%, x +2.5%, q -1.9%), which is the direction the model itself predicts; the step error difference is at most 0.02.
- Rank correlations with round are mixed in sign and modest (|rho| <= 0.67, 10 points each); no common trend over the campaign.
- Write p99 differs by under 0.5% in every cell.
- The one verdict-relevant effect, CD_w1_second AMIN crossing 0.15, corresponds to a 0.019 difference in mean step error between the 6 overlap trials and the 4 later ones, the same size as the round-to-round spread in other Lease cells. Nothing here suggests that the copy moved D's outcomes systematically; the data cannot rule out a small effect of either sign.

D3 unit definition: D3 says "every paired unit (cell and round, both arms)", while Section 2 defines the paired unit as the entry-round (both treatments, both arms). The sensitivity ledger drops entry-rounds (the frozen loader can only drop whole entry-rounds), which also removes 4 non-overlapping trials: CD_w1_inline t06 A and AMIN, CD_w2_inline t06 AMIN and CD_w2_second t06 AMIN. Under the narrower cell-round reading only CD_w1_inline t06 (both arms) would be kept; its AMIN trial is boundary-flagged and its A trial cannot change a band that passes with a 0.0001-wide CI, so no sensitivity result depends on the reading.

## 7. Other observations and possible problems

1. **Frozen analysis drops per-writer write latency.** `phase_outcomes` reads `latency_write_nanos.p50_nanos`/`p99_nanos` from each `per_writer` row, but the artifacts use `p50`/`p99`. All 160 x w per-writer `write_p50` and `write_p99` values in `clwriters.json` are `null`. Trial-level write p50/p99 are present (`trials[*].write_p50/write_p99`). Descriptive only; no hypothesis uses them. Frozen code, so a deviation note rather than a code change would be the route.
2. **Two preregistered descriptives are absent from the committed outputs**: writers' share CV and conflict counts (Section 6 says conflicts "must be zero"). Both are in the raw artifacts; conflicts are 0 in all trials. RESULTS.md reports no D descriptive item, including flushes, which decision 8 says are reported.
3. **Holm overrides the CI rule.** `holm_family` replaces `band()`'s CI-inside-band `supported` with `holm_p < .05`. Section 3 (H-CA1, inherited by H-CD1) requires the CI wholly inside the band and Holm on the band p. For D both hold by a wide margin, so no verdict is affected, but the code's verdict does not check the CI condition.
4. **H-CD1 is a weak test of the multi-writer boundary.** Aggregate W does not grow with w (Table D-desc), so C (window length) is the same at w = 1 and w = 8, and CoarseLock stays at x of about 0.53 to 0.60, m = 1, in every entry: q = k is the clip value. The 8/8 pass shows writer count does not break coupling at a fixed window rate; it does not probe window counting (m > 1) under CoarseLock. Post hoc idea: commits appear serialised by the lock plus WAL sync, so adding writers adds queueing (write p99 up to 3.7 ms), not windows.
5. **Arms run on different LSM shapes.** Lease ends with about 20 SSTables, CoarseLock with 9 or 11, because flush count follows commit rate under the fixed 1 MiB memtable. The phase means absorb this for the model (decision 8), but cross-arm read-throughput comparisons are not at equal SSTable counts.
6. **Boundary flag concentrates in one cell.** 9 boundary trials, all Lease k=1 (7 in CD_w1_inline AMIN). The criterion for that cell rests on 3 trials, selected by x, and the excluded ones have larger step error.
7. **Smooth passes 0.10 narrowly**: CD_w4_second AMIN +0.0985, CD_w8_second AMIN +0.0984. The "smooth passes D at all three tolerances" statement is correct but has 0.0015 of margin at 0.10.
8. **Artifact metadata is partly placeholder**: every trial's `result.environment.filesystem_type` is `NTFS`, `cpu_model` `unknown`, `total_ram_bytes` 0, and `runtime.protocol_version` `1.2.0-windows`, on a Linux node. Harmless for the analysis (which does not use them) but they should not be quoted as host facts; the node description should come from `platform.json`/`NODE_LOG.md`.
9. All 160 trials: SUCCESS, one attempt, inter-trial gaps 20.0 s (min 20000.6 ms), `git_dirty` false, one runner binary hash; specs match the plan (disjoint write keys, 20 us reader delay, 1 MiB memtable, inline flag per treatment). No compaction in any trial.

## Files

- `scratch/reports/D/clwriters.json` (frozen rerun, identical to committed)
- `scratch/reports/D/sens_clwriters.json` (D3 rerun, identical to committed)
- `scratch/reports/D/verify_d.json` (independent recomputation, per trial and per cell)
- `scratch/reports/D/per_trial.csv` (160 rows: W, R, q, k, h, o, x, m, both predictions and errors, per-writer stats, CV, latency, conflicts, flushes, SSTables, overlap flag)
- `scratch/reports/D/descriptive.md` (tables of Sections 4 to 6)
- Scripts: `scratch/tools/verify_d.py`, `scratch/tools/describe_d.py`
