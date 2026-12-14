# CloudLab campaigns A to E: compiled results

Node: Utah c6620 `er097` (Xeon Gold 5512U, 1 socket, 56 logical CPUs; Dell DC NVMe 7450 scratch), see
`../NODE_LOG.md`. Code and binaries at `3e5dddb`, tree clean, for every campaign. Protocol:
`X_CLOUDLAB_PREREGISTRATION.md` (frozen) with deviations D1 to D3; C follows
`X_MEMTABLE_PREREGISTRATION.md`. Every campaign completed all planned trials (B 360, A 320, D 160,
E 80, C 160) with no failure or retry.

This file compiles the frozen analysis outputs and five independent reviews (`reviews/`), one per
campaign. Each reviewer reran the frozen analysis (byte-identical to the outputs here) and recomputed
every verdict with its own script from the raw trial artifacts; no verdict disagreed. It replaces the
first version of this file, whose errors are listed at the end.

## Provenance

- All campaign tarballs match the node-side hashes; every file matches its `collect.sh` SHA256SUMS.
  B's 120 phase traces were supplied separately (GitHub release `x-cloudlab-data`); the original B
  tarball matches the node-side hash and all 1,209 files, traces included, match their list.
- Each approval names its campaign's plan and runner hashes, which match `plan.json` and
  `platform.json`; `allow_dirty` false throughout.
- D3: a file copy ran on the node during A's last 32 minutes and D's first 45 minutes; B, E and C ran
  outside it. The preregistered D3 sensitivity analysis is reported below.

Outputs: `cltrace.json`, `clcoupling.json`, `clwriters.json`, `clnvme.json` (frozen
`x_cloudlab_analyze.py`), `memtable/` (frozen `x_memtable_analyze.py`), `sensitivity_D3/`,
`cltrace/` (B's figures and descriptive tables).

## Verdicts

| Campaign | Hypothesis | Verdict | Detail |
|---|---|---|---|
| B | H-CB1 recording neutrality, Holm TOST of 32 | not supported | 29/32 equivalent. Fails only for Lease, traced, 16 readers, where tracing raises throughput: W 1.153 [1.137, 1.168] not equivalent; R 1.104 and W 1.120 (d=200) inconclusive |
| B | H-CB2 CoarseLock a_trace in [0.90, 1.10], Holm 4 | not supported | 0/4: 0.804, 0.826, 0.721, 0.737 (CIs about +/-0.001). See the a_trace note below |
| A | H-CA1 CoarseLock q in k band, 16 settings | not supported | 15/16. Fails at r=16, d=0, k=2: q 2.138 [2.136, 2.139] against 2.10 |
| A | H-CA2 inline/second read ratio below 1, Holm 6 | not supported | 4/6. Holds at d=20 (0.88, 0.91) and d=200 (0.83, 0.81); at d=0 the ratio is 1.00 (r=4) and 1.01 (r=16) |
| A | H-CA3 W_A inline/second above 1, Holm 4 | supported | 1.55, 2.01 (r=4); 1.58, 2.03 (r=16). D3 sensitivity: inconclusive only because planned units are missing; all 4 settings still pass |
| A | H-CA4 q model within 15%, 32 cells | not supported | 30/32; both failures Lease, k=2, d=20 |
| D | H-CD1 CoarseLock q in k band, 8 settings | supported | 8/8, q 2.0007 to 2.0018 and 1.0009 to 1.0017. D3 sensitivity: inconclusive only because planned units are missing; 8/8 still pass |
| D | H-CD2 q model within 15%, 16 cells | not supported | 12/16; all four failures Lease, k=1. D3 sensitivity adds CD_w1_second Lease (error 0.143 becomes 0.154, n=4) |
| E | H-CE1 CoarseLock q in k band, 4 settings | supported | 4/4 |
| E | H-CE2 inline/second read ratio below 1, Holm 2 | supported | 0.818 [0.814, 0.822] (r=4), 0.860 [0.851, 0.868] (r=16) |
| E | H-CE3 q model within 15%, 8 cells | not supported | 4/8; all four Lease cells fail, all four CoarseLock cells pass |
| C | H-M1 (primary) | not supported | (a) shadow slope 1.345, 90% CI [0.794, 1.895], not inside [0.80, 1.25]; (b) shadow minus same 4.83 [4.17, 5.49], supported |
| C | H-M2 | supported | Page's L 299, p 4.9e-13; R183/R732 0.803 [0.786, 0.821] |
| C | H-M3 | supported | shadow R183/R732 1.042, equivalent |
| C | H-M4 | supported | Q equivalent to 1 at each of the 8 rate and domain combinations, Holm 8 |
| C | H-X protocol check | supported | no flushes; shadow memtable share 0 in all 80 trials; same share 0.084, 0.163, 0.237, 0.302 |

Band verdicts: the code decides bands by Holm-adjusted p; the preregistration states "95% t CI wholly
inside the band". The two rules agree for every band setting in A, B, D and E (checked).

## What the results say

**Coupling under CoarseLock holds where it was predicted, with one exception.** q is within 2.5% of
k in 27 of the 28 CoarseLock band settings across A, D and E (within 1.1% outside A's d=0 entries), including up to 8 writers (D) and real NVMe
reads (E). The exception is A at 16 readers with no delay, where q is 2.138 (k exactly 2), above the
band; neither predictor can produce q above k. In D, total write throughput is flat across writer
counts, so x stays near 0.6; H-CD1 tests writer count at a fixed window rate, not window counting.

**The inline flush check lowers the read ratio whenever reads have a cost (H-CA2, H-CE2), and not at
d=0.** At zero delay the two arms are almost indistinguishable in both treatments.

**The q model fails only for Lease.** Every failing model cell is Lease; every CoarseLock cell passes
under the step model. In every failing cell the model over-predicts q. Means over the scored trials
(the trials the verdict uses):

| Cell | scored | x | observed q | step q-hat | step error | smooth q-hat | smooth error |
|---|---|---|---|---|---|---|---|
| CA_r04_d0020_second AMIN | 10/10 | 0.77 | 1.190 | 2.00 | +0.681 | 1.58 | +0.325 |
| CA_r16_d0020_second AMIN | 10/10 | 0.64 | 1.325 | 2.00 | +0.509 | 1.75 | +0.320 |
| CD_w1_inline AMIN | 3/10 | 1.84 | 0.420 | 0.50 | +0.192 | 0.43 | +0.017 |
| CD_w2_inline AMIN | 8/10 | 1.83 | 0.425 | 0.50 | +0.177 | 0.43 | +0.012 |
| CD_w4_inline AMIN | 10/10 | 1.81 | 0.427 | 0.50 | +0.171 | 0.43 | +0.012 |
| CD_w8_inline AMIN | 10/10 | 1.80 | 0.429 | 0.50 | +0.167 | 0.43 | +0.013 |
| CE_r04_second AMIN | 10/10 | 0.76 | 1.047 | 2.00 | +0.911 | 1.58 | +0.512 |
| CE_r04_inline AMIN | 10/10 | 0.40 | 0.832 | 1.00 | +0.203 | 1.00 | +0.203 |
| CE_r16_second AMIN | 10/10 | 0.82 | 1.056 | 2.00 | +0.895 | 1.51 | +0.435 |
| CE_r16_inline AMIN | 10/10 | 0.42 | 0.831 | 1.00 | +0.203 | 1.00 | +0.203 |

- In D the failures sit just below the step model's jump at x = 2. Step error rises with x (+0.12 at
  x 1.72, +0.27 at x 1.99); the smooth model stays within +1.1% to +1.8%. The boundary rule removes the
  trials nearest x = 2, which have the largest step errors, so it flatters these cells. Over all ten
  trials, CD_w1_inline's step error is +0.23.
- In A and E the failures sit below x = 1, where the step model predicts k and, at k = 2, the smooth model
  75% to 87% of k; Lease readers achieve 52% to 83% of k. E's errors are larger than A's at similar x, which
  is why E's k=1 Lease cells fail (by 0.003 at the 0.20 sensitivity tolerance) and A's pass.
- Sensitivity: step fails A at 0.10, 0.15 and 0.20, passes D only at 0.20, fails E at all three. The
  smooth model passes D at all three but fails A and E; under smooth at 0.15, two CoarseLock cells in A
  also fail (r=4, d=2000: -0.22 and -0.17). The step model remains the primary predictor.
- Limits of the model test: wherever m = 1 (every CoarseLock cell, all of E), the step prediction is k
  and the CoarseLock passes restate the band tests. In E the Lease writer's commit hold is about 4
  times A's on the same node (about 310 against 77 us), so E changes window lengths as well as read
  cost.

**Recording cost (B).** Phase stats alone are neutral: all 16 stats comparisons are equivalent, ratios
0.975 to 1.001. A, D and E rely on phase stats only. Full tracing raises throughput in every traced
cell (CoarseLock 1.002 to 1.064, Lease 1.023 to 1.153), and beyond the margin for Lease at 16 readers.
All paired log-ratio SDs are 0.003 to 0.053, where the preregistered power is 1.00, so the failures are
a real effect, not imprecision. Traced Lease timelines carry this caveat.

**Admission (B) and the a_trace definition.** Section 7.5's prose says a_trace "is reads per reader
per window"; the frozen code, which the freeze makes part of the protocol, counts distinct (reader,
window) pairs per reader per window. The verdict follows the code: not supported. Under CoarseLock,
windows hold exactly r reads on average (q/k 1.001 to 1.012) but only about 80% (r=4) and 72% (r=16)
of readers are distinct in a window: some readers take two reads while another takes none, a repeat
re-acquiring a median 0.56 us after its own release. Under the read-count reading, a_trace would be
about 1.00 to 1.01 and inside the band. So H-CB2 fails on which readers are admitted, not on how many.
Repeat shares are 17% to 29% under CoarseLock (3.8% in the container), every CoarseLock trial is
flagged, and the unflagged sensitivity family has no data.

**C (memtable).** H-M2, H-M3, H-M4 and H-X hold; H-M1 fails on part (a). Under the memtable protocol's
Section 5, the memtable explanation is therefore not claimed from this campaign. H-M1(a) fails at both
ends: the point estimate 1.345 is above 1.25, so a narrower CI would still fail. The slope is poorly
determined because the node's fast fsync keeps Snapshot hold share small (measured 0.021, 0.044, 0.054,
0.073 across the rates); the per-round range of ln(free share) is only about 0.055, against about 1.05
on the earlier Windows host. The `same` slope is -3.49 [-3.95, -3.02] (Windows X-followup-v1: +0.78),
which is most of what makes H-M1(b) pass. The capacity-times-free-share statement holds at each of the
eight combinations (the analysis's combined flag is false and the statement is made per combination),
but H-M4 cannot distinguish it from "sync costs reads nothing", which also passes the same equivalence
test at all 8. Descriptive: largest fsync 0.451 ms; Q 0.985 to 1.027; shadow over same capacity 0.90,
0.85, 0.77, 0.69; shadow reads fall about 4% across rates even with sync off.

## D3 sensitivity

| Campaign | Entry-rounds dropped | Result |
|---|---|---|
| A | 15 of 80 | No setting changes; H-CA3 reads inconclusive only because units are missing |
| D | 23 of 40 (4 to 5 rounds left per entry) | H-CD1 likewise inconclusive with 8/8 passing; H-CD2 loses CD_w1_second Lease (0.143 to 0.154 at n=4, within its trial-to-trial spread) |

No primary verdict changes. The reviewers found no visible shift in q, R or W during the overlap (A
within about +/-2%, balanced signs; D CoarseLock under 0.01%, Lease 0.1% to 1.9% with mixed signs);
in D the overlap is confounded with round order. D3's text says "cell and round"; the procedure drops
whole entry-rounds, which removed 4 trials in D that did not overlap and changes no result.

## Problems found in the frozen code and artifacts (reported, not fixed)

1. a_trace: prose and code define it differently (above). The code governs.
2. Per-writer write latency p50/p99 are null in every output: the code reads `p50_nanos`/`p99_nanos`,
   the artifacts write `p50`/`p99`. D's preregistered descriptives were computed by its reviewer
   instead (`reviews/D_clwriters_descriptive.md`), with the writers' share CV and conflict counts
   (zero in all 160 trials; no engine errors, validation errors or compactions).
3. Every trial's static platform block says "NTFS", protocol "1.2.0-windows", a Windows clock name and
   unknown CPU, although the node ran Linux. These are legacy placeholders; host facts come from
   `NODE_LOG.md` and `node/`. No analysis uses them.
4. C's memtable plus SSTable read counters exceed completed reads by 8% to 15%; the memtable share as
   defined is unaffected.

## Post hoc ideas for future preregistered tests (not findings)

- Lease over-prediction: the model's reader cycle (h + o) may miss time Lease readers lose to the
  writer, which holds the lock 84% to 95% of the time in E; a reader may catch only one of the two
  closely spaced releases per commit at k=2.
- Reader identity in B: exactly r reads per window with fewer distinct readers and sub-microsecond
  re-acquisition fit reader barging in Go's sync.RWMutex. A test could preregister both the count and
  identity forms of a_trace, or add a FIFO reader-lock arm.
- q above k at r=16, d=0 (A) is outside both predictors and was not covered by B.
- C: shadow keys may slow every read, or the writer may compete for CPU.

## Corrections to the first version of this file

- Hold shares for C were Lease calibration values; C ran Snapshot (now the measured values).
- A's smooth error for CA_r04_d0020_second AMIN was printed +0.33; it is +0.325.
- "Every CoarseLock cell passes" held for the step model only.
- The failure table mixed all-trial x and q with scored-trial errors; it now uses scored trials
  throughout.
- D's failures were described as "between integers"; they sit just below x = 2.
- "Both models predict q at or near k" was wrong for the smooth model at k = 2.
- The D3 sensitivity's inconclusive readings are now marked next to the verdicts they affect.
