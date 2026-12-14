# Campaign B (X-cltrace-v1): frozen analysis report

360 trials, 360 succeeded, 0 failed, 0 retries, 0 dropped units, not partial. CloudLab c6620 (er097),
git_head 3e5dddb, runner 98fdb5c6...f323, plan 894f312f...be. Analysis: frozen
`x_cloudlab_analyze.py cltrace`, unchanged since git_head. The reviewer could not write a Markdown report, so
its hand-back text is saved here.

## 1. Verdicts

| Hypothesis | Family | Result | Verdict |
|---|---|---|---|
| H-CB1 recording neutrality (R, W; stats and traced vs plain; margin [0.90, 1/0.90]) | Holm TOST, 32 | 29 of 32 equivalent, 1 not equivalent, 2 inconclusive | not supported |
| H-CB2 a_trace in [0.90, 1.10] under CoarseLock, all 4 entries | Holm band, 4 | 0 of 4; every mean is 0.72 to 0.83 | not supported |
| H-CB2 on unflagged trials (sensitivity; decides nothing) | Holm band, 4 | every CoarseLock traced trial is flagged, so n = 0 in every entry | no data |
| Repeat flag (diagnostic, threshold 0.05) | none | 105 of 120 flagged: 60/60 CoarseLock, 45/60 Lease | reported, nothing excluded |
| Ring wrap | none | 0 of 120 overwrote; max 72,347 reads per reader vs a ring of 262,144 | whole span used |

The only H-CB1 failures are Lease (AMIN), traced, r = 16. In all three, tracing makes throughput
higher:

| Comparison | n | Geometric mean ratio | 90% t CI (TOST) | Holm p | SD of log ratio | Class |
|---|---|---|---|---|---|---|
| CB_r16_d0020 traced/plain AMIN W | 15 | 1.153 | [1.137, 1.168] | 1.0 | 0.030 | not_equivalent |
| CB_r16_d0020 traced/plain AMIN R | 15 | 1.104 | [1.092, 1.115] | 0.406 | 0.023 | inconclusive |
| CB_r16_d0200 traced/plain AMIN W | 15 | 1.120 | [1.093, 1.148] | 1.0 | 0.053 | inconclusive |

H-CB2 per entry (n = 15 each):

| Entry | Mean a_trace | 95% t CI | Holm p |
|---|---|---|---|
| CB_r04_d0020 | 0.8044 | [0.8038, 0.8050] | 1.0 |
| CB_r04_d0200 | 0.8259 | [0.8251, 0.8266] | 1.0 |
| CB_r16_d0020 | 0.7210 | [0.7201, 0.7220] | 1.0 |
| CB_r16_d0200 | 0.7373 | [0.7362, 0.7383] | 1.0 |

## 2. Evidence

### 2.1 Determinism and integrity
- Two runs produced byte-identical output (sha256 6a41b5c4af39627d5f462ef0fb0ce4031b6c9c8271a835e928a304371b8d563c).
- All 1,209 files, traces included, match `SHA256SUMS/cltrace_node0_20261213T214549Z.SHA256SUMS`;
  the file set equals the list exactly. The analysis also checks each trace hash against its artifact.
- Settle gaps 20,000.5 to 20,021 ms.

### 2.2 H-CB1 precision against the power table (Section 4)

| Arm and treatment | Paired log-ratio SD range (n = 15) |
|---|---|
| CoarseLock stats | 0.0033 to 0.0096 |
| CoarseLock traced | 0.0029 to 0.0119 |
| Lease stats | 0.0041 to 0.0517 |
| Lease traced | 0.0092 to 0.0533 |

Every SD is at or below 0.053; the power table gives 1.00 at SD 0.05 with n = 15. Precision is not the
cause of the failures: full tracing speeds up the Lease arm. Every traced ratio is above 1 with a CI
excluding 1 (CoarseLock 1.002 to 1.064, Lease 1.023 to 1.153), largest at d = 20 and r = 16. Every
stats ratio is between 0.975 and 1.001 and all 16 stats comparisons are equivalent: phase stats alone,
which A, D and E rely on, are neutral.

### 2.3 Repeat diagnostic

| Entry | CoarseLock repeat share min/mean/max | flagged | Lease | flagged |
|---|---|---|---|---|
| r04_d0020 | 0.195/0.197/0.199 | 15 | 0.151/0.153/0.155 | 15 |
| r04_d0200 | 0.173/0.176/0.178 | 15 | 0.031/0.033/0.035 | 0 |
| r16_d0020 | 0.280/0.283/0.287 | 15 | 0.270/0.271/0.274 | 15 |
| r16_d0200 | 0.267/0.270/0.273 | 15 | 0.128/0.135/0.142 | 15 |

Lease a_trace (descriptive): about 0.50, 0.13, 0.47 and 0.11.

### 2.4 Independent spot-check
`scripts/spotcheck.py`, a reimplementation from the Section 7.5 text that does not import
x_q_model, reproduces the JSON to 1e-12:

| Trial | N | P | windows | a_trace | repeat_share |
|---|---|---|---|---|---|
| CB_r04_d0020_traced_t01_A | 231,582 | 186,341 | 57,827 | 0.805597 | 0.195356 |
| CB_r16_d0200_traced_t07_A | 228,380 | 166,327 | 14,137 | 0.735335 | 0.271709 |
| CB_r04_d0200_traced_t15_AMIN | 71,276 | 68,887 | 132,875 | 0.129609 | 0.033518 |
| CB_r16_d0020_traced_t03_AMIN | 979,189 | 712,076 | 95,199 | 0.467492 | 0.272790 |

### 2.5 Why a_trace is about 0.8 while q is about 2 (descriptive)
- Under CoarseLock, q/k is 1.001 to 1.012 in every cell, and windows hold exactly r reads on average
  (4.000 to 4.009 at r = 4, 16.0 to 16.2 at r = 16).
- Only 3.2 to 3.3 of 4 readers, and 11.5 of 16, are distinct in a window: about 20% (r = 4) and 27%
  (r = 16) of reader-window slots hold two or more reads while another reader has none.
- A repeat re-acquires a median 0.56 us after the same reader's release; non-repeats take 63 to 68 us.

H-CB2 fails on the identity of admitted readers, not their count.

## 3. Descriptive (no tests)

Read-lock wait (lock_acquired - lock_enter), pooled over 15 traced trials, us:

| Entry, arm | reads | p10 | p25 | p50 | p90 | p99 | mean |
|---|---|---|---|---|---|---|---|
| r04_d0020 A | 3.46M | 0.0 | 3.0 | 51.6 | 137.0 | 284.8 | 58.2 |
| r04_d0020 AMIN | 4.28M | 0.0 | 3.7 | 40.8 | 73.3 | 142.4 | 37.9 |
| r04_d0200 A | 1.01M | 0.0 | 3.5 | 55.2 | 289.0 | 764.8 | 122.8 |
| r04_d0200 AMIN | 1.06M | 1.6 | 3.1 | 20.2 | 67.0 | 90.1 | 28.4 |
| r16_d0020 A | 10.73M | 0.0 | 0.1 | 71.5 | 190.9 | 336.4 | 83.1 |
| r16_d0020 AMIN | 14.45M | 0.1 | 0.1 | 38.4 | 120.3 | 257.2 | 47.7 |
| r16_d0200 A | 3.44M | 0.0 | 0.1 | 92.2 | 516.8 | 967.3 | 189.2 |
| r16_d0200 AMIN | 3.31M | 0.1 | 2.8 | 26.1 | 81.9 | 180.9 | 36.7 |

Both arms are bimodal (one mode under 1 us, one at tens to hundreds of us); CoarseLock's upper mode
lies further right (`../cltrace/read_wait_by_arm.png`).

Split at the commit-to-flush-check window (each read classified by the exclusive acquisition that
closes its window, as in the reviewer's `scripts/windows.py`):

| Entry, arm | share after commit | after-commit wait p10/p50/p90 (us) | after-flush-check wait p10/p50/p90 (us) |
|---|---|---|---|
| r04_d0020 A | 0.499 | 0.0/69.4/142.2 | 0.0/9.3/128.0 |
| r04_d0020 AMIN | 0.743 | 0.0/43.3/70.7 | 0.1/6.9/79.5 |
| r04_d0200 A | 0.499 | 0.0/63.4/287.4 | 0.0/8.2/291.7 |
| r04_d0200 AMIN | 0.730 | 3.5/32.6/68.8 | 1.4/2.2/20.7 |
| r16_d0020 A | 0.497 | 0.0/98.6/187.4 | 0.0/44.8/194.4 |
| r16_d0020 AMIN | 0.702 | 0.1/50.0/132.8 | 0.0/0.2/98.7 |
| r16_d0200 A | 0.496 | 0.0/104.9/510.6 | 0.0/49.2/523.2 |
| r16_d0200 AMIN | 0.680 | 0.1/36.0/81.8 | 0.1/5.8/82.3 |

CoarseLock splits reads about 50/50, as k = 2 implies; Lease puts 68 to 74% after the commit. Timeline
figures: `../cltrace/timeline_CB_r04_d0200_t01.png` and `timeline_CB_r04_d0020_t01.png` (Lease reader
I/O happens outside the lock and is not drawn).

## 4. Concerns (nothing excluded)
1. Prose against code for a_trace: Section 7.5 says "reads per reader per window"; the frozen code
   counts distinct (reader, window) pairs per reader per window. Under the count reading CoarseLock is
   about 1.00 to 1.01 and would pass. The frozen code is part of the protocol, so the verdict stands;
   the discrepancy must be stated wherever H-CB2 is reported.
2. Repeats of 17 to 29% against 3.8% in the container, so the unflagged sensitivity is empty.
3. Tracing raises Lease throughput by up to 15% at r = 16; traced Lease descriptives carry that caveat.
4. About 0.5% of reads are stamped as acquired before an exclusive release stamp, consistent with the
   release being stamped after Unlock; a_trace is unaffected (windows are bounded by acquisitions).
5. B ran 12:35:41 to 15:17:13 UTC, before the D3 copy windows. Selftest labels ("1.2.0-windows",
   "QueryPerformanceCounter") are legacy labels on Linux.
6. A few rounds lie more than 2.5 SD from their cell mean; none changes a classification.

Post hoc idea for a future preregistered test, not a finding: exactly r reads per window, fewer
distinct readers and sub-microsecond re-acquisition fit reader barging in Go's sync.RWMutex. A future
test could preregister both the count and identity forms, or add a FIFO reader-lock arm.
