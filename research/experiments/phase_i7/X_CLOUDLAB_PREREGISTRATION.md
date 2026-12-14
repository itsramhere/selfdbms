# CloudLab campaigns A to E: preregistration

Status: **FROZEN** on 2026-12-12 by the author, before any trial of these campaigns. From this commit
on, no hypothesis, criterion, threshold, cell, round count or analysis rule changes; any departure is
recorded in Section 11 as a deviation, with its reason, before the data it affects is analysed. Items
marked *proposed* were filled in from earlier protocols and were accepted at the freeze. Section 9 lists
every decision; the node-dependent ones are fixed rules applied by `feasibility.json`, not choices.
The analysis code (`x_cloudlab_analyze.py`, `x_q_model.py`) and the Go campaign tables at this commit
are part of the frozen protocol.

## 1. Purpose

Center the paper on lock admission coupling, R_CL ~ k r W_CL; validate its mechanism; establish
its boundaries; keep the pre-registered, paired design. The work list names five campaigns:

| | Campaign | Driver design | Campaign ID |
|---|---|---|---|
| A | Upgraded intervention: k=2 vs k=1, 10 paired rounds, independent reader delay | `clcoupling` | X-clcoupling-v1 |
| B | Phase tracing: short traced runs for CoarseLock and Lease | `cltrace` | X-cltrace-v1 |
| C | Memory-hit control: paced rates with disjoint write keys, re-test H-F1 | `memtable` | X-memtable-v1 (unchanged) |
| D | Multi-writer boundary: w in {1, 2, 4, 8}, CoarseLock and Lease, k=1 and k=2 | `clwriters` | X-clwriters-v1 |
| E | Real NVMe I/O: CoarseLock vs Lease, O_DIRECT reads, no injected delay | `clnvme` | X-clnvme-v1 |

Arms: A is CoarseLock and AMIN is Lease throughout. Snapshot (B) is not in A, B, D or E.

## 2. Shared design (A, B, D, E)

Each campaign is a complete-entry design with the X-lowdose-v1 layout. An *entry* is one setting.
Within an entry, every *treatment* runs under both arms, and the 2 x treatments runs of an
entry-round form one paired unit.

- Round k = 1..rounds shuffles the entries with Go `rand.New(rand.NewSource(int64(master + uint64(k)))).Perm(entries)`.
  Each entry's runs are shuffled with `rand.NewSource(int64(master)*1000 + int64(k)*100 + int64(entryIndex))`.
- Every run of an entry-round uses `pairedSeed(master, entry, k)`. Trial ID `<cell>_t%02d_<arm>`,
  cell `<entry>_<treatment>`.
- Default master seeds 20261212 (A), 20261213 (B), 20261214 (D) and 20261215 (E). A supplied seed is
  recorded in the plan.
- Pause before every attempt: `settle_ms`, default 20000, set with `xcampaign -settle-ms`, recorded
  in the plan and bound by the plan hash (execution rule 3).
- Base cell: X1, block reads, 1 MiB memtable, 10,000 keys in 4 initial SSTables of 2,500, 95% target
  hit ratio, uniform reads, WAL sync and synchronization instrumentation on, 2 s warmup, 10 s window,
  200 ms cooldown, no compaction. Workload ID `X-cloudlab`.
- *Independent reader delay*: `reader_delay_us` sets the delay before each reader's SSTable block
  read; `writer_validation_delay_us` = 0, so commit validation is undelayed. `read_io_delay_us` = 0.
- Phase stats (`phase_stats`) are on in A, D and E. They supply the model inputs (Section 7).
- Driver rules as before: runner and plan hashes, clean-tree check, append-only ledger with resume,
  one retry per trial, 5% abort after 40 attempts, hash-bound gate X approval. The harness accepts
  a trial only if `Spec.IsCloudlabCell` matches its whole treatment to the cell ID.

## 3. Campaign A: X-clcoupling-v1

Entries `CA_r<r>_d<d>`: r in {4, 16} x reader delay d in {0, 20, 200, 2000} us (8 entries).
Treatments `second` (k=2, default commit) and `inline` (k=1, `inline_flush_check`). 10 rounds:
320 trials, about 2 h 53 min at a 20 s pause.

Predictions (*proposed*, adapted from X-intervention-v1 and X-lowdose-v1):

- **H-CA1 (primary).** Under CoarseLock, per-entry mean q is inside [1.90, 2.10] for `second` and
  [0.95, 1.05] for `inline`, in all 8 entries (16 bands). The 95% t CI must lie wholly inside the band.
  Holm family of 16 on the band p (the larger one-sided p).
- **H-CA2.** At d in {0, 20, 200} for each r (6 entries), the paired ratio of read ratios
  (R_A/R_AMIN)_inline / (R_A/R_AMIN)_second lies below 1. Holm family of 6.
- **H-CA3.** At d in {200, 2000} for each r (4 entries), W_A(inline)/W_A(second) lies above 1.
  Holm family of 4.
- **H-CA4.** The q model (Section 7) predicts q within the tolerance in all 32 entry x treatment x
  arm cells (Section 7.3).

## 4. Campaign B: X-cltrace-v1

Entries `CB_r<r>_d<d>`: r in {4, 16} x reader delay d in {20, 200} us (4 entries), k=2.
Treatments `plain` (no phase recording), `stats` (phase stats only) and `traced` (full per-operation
trace, `<trial>_phases.csv.gz`). Short runs: 1 s warmup, 5 s window (half of A's). 15 rounds: 360
trials, about 2 h 39 min. Traced cells keep 262,144 operations per worker (`trace_ring`), about
20 MiB per reader: 52,000 operations/s for the whole window, against at most 20,000 reads/s per
reader measured in container calibration. A ring that still wraps is recorded in the artifact
(`overwritten`), and the trace measures then use only the span every ring covers (Section 7.5).

Rounds. H-CB1 is a Holm-adjusted TOST over 32 comparisons, the most demanding test in these
campaigns. In X-paced-v1 (10 s windows, n = 10) the paired log-ratio SD of R and W was 0.00 to 0.09 in
most cells. Simulating 32 independent comparisons with a true ratio of 1 and margin [0.90, 1/0.90],
the chance that all 32 pass is:

| SD of log ratio | n = 3 | n = 10 | n = 15 | n = 20 |
|---|---|---|---|---|
| 0.05 | 0.00 | 1.00 | 1.00 | 1.00 |
| 0.08 | 0.00 | 0.01 | 0.95 | 1.00 |
| 0.10 | 0.00 | 0.00 | 0.09 | 0.84 |

So 3 rounds cannot show neutrality at any plausible SD, and 15 (as in X-lowdose-v1) gives 0.95 at
0.08. Window length was chosen with this in view: if run-to-run noise scales with the inverse square
root of the window, a 10 s SD of 0.05 becomes about 0.11 at 2 s, which fails, and about 0.07 at 5 s,
which passes. The pause dominates each trial, so 5 s instead of 2 s costs 18 minutes. If the SD is
still above about 0.08, H-CB1 is likely to be inconclusive, and it is reported as inconclusive, not as
neutral.

Purpose: a measured timeline figure to replace the schematic Fig. 1, a direct look at the bimodal
read-latency split, and a check that recording does not change what it records.

- **H-CB1 (recording neutrality, *proposed*).** For each entry and arm, R and W under `stats` and
  under `traced` are equivalent to `plain` within [0.90, 1/0.90]: Holm-adjusted TOST, family of 32.
  If H-CB1 fails, the traces are still reported, with the measured cost.
- **H-CB2 (admission mechanism, *proposed*).** Under CoarseLock, reads per reader per exclusive
  window measured from the trace (`a_trace`, Section 7) is inside [0.90, 1.10] in all 4 entries.
  Holm family of 4.
- Descriptive: the timeline figure, the read-lock wait distribution by arm, and its split at the
  commit-to-flush-check window. B makes no claim beyond H-CB1 and H-CB2.
- The repeat flag (Section 7.5) is reported for every traced trial. It excludes nothing.

## 5. Campaign C: X-memtable-v1 on CloudLab

C is X-memtable-v1 as frozen: Snapshot only; rates 183, 366, 549 and 732 writes/s (the work
list's rates); `same` versus `shadow` write keys; WAL sync on and off; 10 rounds, 160 trials. H-M1(a)
is H-F1 on keys that are never read, which is the re-test the work list asks for. No prediction,
cell or rate changes. Writing a second protocol for the same test would leave two versions of it.

CloudLab amendment (*proposed*): the protocol's Windows host rules are replaced by the CloudLab host
rules of Section 8. Before approval, `calibrate.sh --paced "183 366 549 732" --arms AMIN` must
show the writer's hold share changing materially across the four rates on the node's disk. The
slope test needs a spread in free share. If fsync on the node's NVMe is so fast that hold share stays
near zero, C is uninformative there, and the author decides between a slower disk (another node type)
and not running C. The rates stay as frozen either way.

## 6. Campaign D: X-clwriters-v1

Entries `CD_w<w>`: w in {1, 2, 4, 8} writers (4 entries). r = 4 (*proposed*: keeps 4 + 8 goroutines
within the node's cores). Reader delay 20 us (*proposed*: CoarseLock's read gain peaked there), no
validation delay, disjoint write keys, so a commit never conflicts. Treatments `second` (k=2) and
`inline` (k=1). 10 rounds: 160 trials, about 1 h 27 min. D's tests are bands and model cells, not
equivalence tests, so they need less precision than H-CB1. CoarseLock q was 1.0007 at 8 writers in
calibration, and 10 rounds matches A, X-paced-v1 and X-settled-v1.

- **H-CD1 (where coupling holds).** Under CoarseLock, per-entry mean q is inside the k band of H-CA1,
  for each w and k (8 bands). Holm family of 8. The smallest w at which a band fails is reported as
  the coupling boundary. It is descriptive, because it is chosen from the data.
- **H-CD2.** The q model predicts q within the tolerance in all 16 cells; W enters as the total over
  writers.
- Descriptive: per-writer and aggregate throughput, write latency p50 and p99, the writers' share CV,
  and conflict counts, which must be zero.

## 6a. Campaign E: X-clnvme-v1

Entries `CE_r<r>`: r in {4, 16} (2 entries). O_DIRECT block reads (`read_path` `direct`), no reader
or validation delay, phase stats on. Treatments `second` (k=2) and `inline` (k=1). 10 rounds: 80
trials, about 43 min. With n = 10 and a Holm family of 2, the smallest mean change H-CE2 can declare
at the largest earlier read-ratio SD (0.09) is about 7%.

Predictions (*proposed*, the A predictions with real storage latency in place of injected delay):

- **H-CE1.** Under CoarseLock, per-entry mean q is inside the k band of H-CA1 for each r and k
  (4 bands). Holm family of 4.
- **H-CE2.** For each r, (R_A/R_AMIN)_inline / (R_A/R_AMIN)_second lies below 1. Holm family of 2.
- **H-CE3.** The q model predicts q within the tolerance in all 8 cells (Section 7.3).

## 7. The q model and trace measures (all campaigns)

Measured q = R/(rW), with R and W the in-window throughput summed over all workers.

With saturated writers, every exclusive release opens one reader admission window. Windows arrive
every C = 1/(kW). Here k is the measured number of exclusive acquisitions per commit, and W is
summed over all writers. A reader's hold plus its time outside the lock, h + o (phase-stat means),
spans x = (h + o)/C windows. h, o and k are not functions of R, so q_hat is a prediction, not a fit:
no parameter is estimated from q.

### 7.1 Predictors (decided before any CloudLab data)

| | Step (primary, confirmatory) | Smooth (secondary, prespecified) |
|---|---|---|
| Prediction | q_hat = k / max(1, ceil(x)) | q_hat_smooth = k / max(1, x + 1/2) |
| Assumes | every cycle h + o has the same length, so a reader skips the same number of windows each time | cycle lengths vary by at least one window, so the fractional part of a cycle in windows is uniform and E[ceil] = x + 1/2 |
| Both assume | saturated writers on a writer-preferring lock; one admission per reader per window; closed-loop readers, so means of h and o suffice (renewal reward) | same |
| Domain | k >= 1, W > 0, h >= 0, o >= 0; otherwise the trial is unscored (`undefined`) | same |
| Clipping | m = max(1, ceil(x)): q_hat <= k | max(1, x + 1/2): q_hat_smooth <= k, equal to k for x <= 1/2 |
| Boundary | jumps by k/m - k/(m+1) at each integer x; trials with x >= 0.9 and within 0.10 of an integer are flagged `boundary` | continuous everywhere, no jump at the clip or at integers |

The primary predictor never changes on results. A smooth result better than the step one is reported
as such and is not a reason to switch.

### 7.2 Scored trials

A trial is scored if both predictions are defined, q > 0, and it is not `boundary`. Both predictors are
scored on this same set, so their errors are paired. Boundary and undefined trials are kept, listed by
cell, and included in the all-trial metrics (7.4); they are excluded only from the criterion.

### 7.3 Tolerance and criterion

- **Per cell.** A cell (entry x treatment x arm) passes if |mean(q_hat/q - 1)| over its scored trials
  is at most **0.15**, using the step predictor.
- **Per hypothesis** (H-CA4, H-CD2, H-CE3): supported if every planned cell passes; not supported if
  any cell fails; inconclusive if no cell fails but some cell has no scored trial. Across-cell
  metrics are descriptive and decide nothing.
- **Uncertainty.** The verdict uses the point estimate, because the criterion is about the systematic
  bias of a predictor with no fitted parameters, not a hypothesis test; requiring the CI to fit
  inside would make the verdict depend on run-to-run noise in q as much as on the model. Each cell
  reports the 95% t CI of its mean error and classifies it `inside` (CI within +/-0.15), `outside`
  (CI wholly beyond one side) or `indeterminate`. A cell that passes with an `indeterminate` CI is
  reported as passing with that class, in the text and the table. The model criterion is in no Holm
  family.
- **Sensitivity** (prespecified, never a verdict): the same per-cell and per-hypothesis classification
  at +/-0.10 and +/-0.20, for both predictors, and the primary rule for the smooth predictor.
- **Why 0.15.** In container calibration the step model's largest error was 4.0%, so 0.15 leaves room
  for a different machine's measurement of h and o. It is also the resolution of the test: if the model
  is one window off (m against m + 1), the error is 1/m. At 0.15 that is caught for m <= 6; for larger
  m the criterion tests proportionality, not window counting. At 0.10 the limit is m <= 9, at 0.20 it is
  m <= 4. Each cell reports m, so readers can see which cells were tested at window resolution.

### 7.4 Fit reporting

For each model hypothesis, both predictors on identical observations: mean absolute error and RMSE
(q units, reads per reader per commit), maximum absolute error, mean absolute percentage error where
q > 0 (with its n), mean signed relative error, and maximum absolute relative error, on the scored
trials and on all trials. Residuals (q_hat/q - 1) are listed per trial with x and the distance from x
to the nearest integer, and summarized in bins: x < 0.5 (both predict k), distance [0, 0.10),
[0.10, 0.25) and [0.25, 0.50]. The continuous errors are reported alongside every pass/fail.

### 7.5 Trace measures and the repeat flag (B)

Each read is placed in the window closed by the next exclusive acquisition (commit or flush check).
`a_trace` is reads per reader per window.

- **Quantity.** `repeat_share` = 1 - P/N per traced trial.
- **Denominator.** N is the number of reads whose lock acquisition lies strictly between the trial's
  first and last traced exclusive acquisition; P is the number of distinct (reader, window) pairs among
  them.
- **Aggregation.** Per trial, never pooled before flagging. Per entry and arm, every trial's value is
  listed with the mean and maximum.
- **Threshold and action.** A trial with repeat_share above 0.05 is flagged. The flag is diagnostic: no
  trial is excluded, H-CB2 uses every traced trial, and every trace is kept with its hash. Flagged and
  unflagged trials are reported separately (their `a_trace` values), and H-CB2 is recomputed on the
  unflagged trials alone as a sensitivity analysis (its own Holm family of 4; it decides nothing).
- **Wrapped rings.** If any worker's ring overwrote operations, windows are counted only from the
  first exclusive acquisition after every worker's earliest recorded operation, so no window lacks
  reads its ring dropped. Without a wrap the whole span is used.
- **Why diagnostic only.** Cheap reads (misses that skip I/O) legitimately re-enter within a window when
  no writer is queued yet; the container trace showed 3.8% after windows were bounded by acquisitions.

Calibration on the CloudLab container, before this draft and not data for any campaign: on two
Lease trials at 4 and 50 windows per read, the step model was within -4.0% and +1.8%, and the smooth
variant within +0.5% and +2.5%.

## 8. Statistics, failures, host

Paired geometric ratios with two-sided Student t intervals over complete units. Directional and band
tests are Holm-adjusted within each named family. The verdict uses the Holm-adjusted p < .05, and each
test also reports its Bonferroni interval at 1 - .05/m. Holm has no exactly matching interval; the
Bonferroni one is never narrower. Equivalence: margin [0.90, 1/0.90], Holm-adjusted TOST. Every
result is reported whichever way it goes.

Failures: treatment outcomes never fail a trial. An engine operation error, an unplanned compaction,
a ledger violation, a validation error, a crash or a timeout fails it. One retry. A unit with a
failed run is dropped and listed. No outcome-based exclusions.

Host (CloudLab): one bare-metal node for all campaigns, recorded by
`scripts/cloudlab/setup_node.sh`. Scratch data on a local NVMe filesystem. Performance governor
(`--tune`), state recorded before and after. No other workload. Campaigns run sequentially in the
order B, A, D, E, C. B runs first, so a recording cost can be found before A's phase stats are relied on.
At the default pause the five take about 2 h 39 min (B), 2 h 53 min (A), 1 h 27 min (D), 43 min (E)
and 1 h 27 min (C): about 9 h 9 min in all. Node type: d750 if available, else c6525-25g; any
node is acceptable that has local NVMe scratch and passes the feasibility rules of Section 9.

## 9. Decisions

Decided by the author on 2026-12-12, before any CloudLab data:

1. **Model predictor:** step is primary and confirmatory; smooth is a prespecified secondary, scored
   on the same trials (Section 7.1). While its assumptions were written down, the smooth clip was
   changed from "k for x < 1" to max(1, x + 1/2), which removes a jump of one third at x = 1; the two
   calibration values in Section 7 have x > 1 and are unchanged.
2. **Model tolerance:** 0.15 per cell, with 0.10 and 0.20 as sensitivity analyses (Section 7.3).
3. **Repeat flag:** 0.05 on per-trial repeat_share, diagnostic only (Section 7.5).
4. **Rounds:** B 15, D 10, E 10 (A's 10 is from the work list); reasons in Sections 4, 6 and 6a.
   The author delegated this choice.

Decided by the author's delegate on 2026-12-12, before any CloudLab data. Each item that depends on
the node is a fixed rule, applied mechanically by `scripts/cloudlab/summarize_calibration.py`, which
writes `feasibility.json`. Nobody judges calibration output after seeing it:

5. **B's window:** 5 s, with a 262,144-operation ring for traced cells (Section 4).
6. **D's readers and delay:** r = 4 and 20 us, fixed. r = 16 is not added: D asks where the writer
   count breaks coupling, and 16 readers plus 8 writers would put a CPU limit in the same place,
   besides doubling D. Rule: the node needs at least 16 logical CPUs (`d_cpus.ok`). If it has fewer,
   it is not used for any campaign; another node is taken.
7. **C on this node:** `calibrate.sh --paced "183 366 549 732" --arms AMIN`. Rule: C runs if the
   Lease writer's mean hold share at 732 writes/s minus that at 183 writes/s is at least 0.05
   (`c_hold_share.run_c`; container calibration gave 0.092). Otherwise C is not run on CloudLab and is
   reported as not run, with the measured spread. No other node is sought for C, and the rates do not
   change.
8. **Memtable size:** 1 MiB in every campaign, whatever calibration shows, so A to E stay comparable
   with every earlier X campaign. At 8 writers this flushes more often (4 flushes per 10 s window in
   container calibration, SSTables 4 to 8, no compaction). Each trial reports
   `measured_flushes` and `final_sstables`, and measured k and the phase means absorb the cost.

Calibration may look only at feasibility numbers (CPUs, hold share, flush counts), never at read ratios
or q errors.

## 10. Analysis

`research/experiments/analysis/x_cloudlab_analyze.py <design> <campaign dir>`; tests in
`test_x_cloudlab_analyze.py`. The analysis rebuilds each cell's treatment independently of the Go
table and refuses any plan or artifact that disagrees. C uses the frozen X-memtable-v1 analysis.

## 11. Deviations log

Before the freeze, only adhoc calibration trials in the development container and 200 ms
unit-fixture runs of each cell were executed. Neither is campaign data.

**D1 (2026-12-12, before any campaign data): two analysis loading bugs found by a rehearsal.** The
complete X-cltrace-v1 plan was run in the development container (4 vCPUs, `settle_ms` 0, approved by
the author as a rehearsal only; not campaign data, not kept in the repository) to exercise the
driver, artifacts and frozen analysis end to end. The analysis refused to load it for two reasons,
both in loading, neither in any criterion:

1. The driver writes each attempt's `data_dir` into the artifact spec, while the plan holds `''`; the
   strict spec check treated it as an unplanned treatment. It is now skipped, as
   `x_settled_analyze.check_spec` already does. Without this fix no real campaign would have loaded.
2. Go omits a zero `settle_ms` from the plan; the analysis now reads its absence as 0. Real campaigns
   use 20000 and are unaffected.

No hypothesis, criterion, threshold, cell or round changed. The rehearsal's outcome values were not
used for any decision: the trace measures were checked only against their definitions (they agreed),
and the rehearsal is not reported as evidence.

**D2 (2026-12-13, before any campaign data): node type c6620 instead of d750.** Section 8 names the
d750 when one is free, and one was. The author chose a Utah c6620 instead, on hardware grounds stated
before reservation: it is a single-socket machine, so the lock-contention measurements carry no
cross-socket coherence traffic, which would widen the paired spread that the power analysis in
Section 4 depends on; the d750 is two-socket and its published page does not state its disk type; 25
c6620 nodes were free against 3 d750, so a faulty node can be replaced. The choice is still bound by
the existing rules: `setup_node.sh` must find local NVMe scratch and at least 16 logical CPUs, and
`feasibility.json` decides D and C as in Section 9. If the c6620 fails a rule, any node that passes
them is taken under the existing Section 8 clause, and the node used is recorded here before
analysis. Section 8's named fallback, c6525-25g, has SATA disks and would be refused by the NVMe rule;
that clause is not used. Separately, `/_node/` (setup and calibration output) was added to
`.gitignore`: without it, the default output directory makes the checkout dirty and xcampaign
preflight refuses to run. No hypothesis, criterion, threshold, cell, round or analysis changed.

**D3 (2026-12-14, after the campaigns ran, before any campaign outcome was analysed): other activity
on the node, and B's traces held outside the repository.** Written after reading only `NODE_LOG.md`,
the chain log, the approvals, `platform.json`, `progress.json` and the hash lists; no trial outcome had
been opened.

1. Section 8 requires no other workload. The laptop session copied campaign B's finished output off the
   node from 17:37:39 to 18:55:56 UTC on 2026-12-13 (`nice -n 19`, `ionice -c3`, reading only the system
   disk; campaign scratch was on the other NVMe disk). This overlapped A's last 32 minutes and D's first
   45 minutes. A second copy of A's output (6 MB) took a few seconds at about 19:00, during D. The
   primary analysis of A and D is unchanged and uses every trial. Fixed now, before any A or D outcome
   is seen: a sensitivity analysis repeats each A and D hypothesis after dropping every paired unit
   (cell and round, both arms) with any attempt whose start-to-end interval overlaps 17:37:39 to
   18:55:56 or 18:59:00 to 19:01:00 UTC. It is run with the frozen analysis code on a copy of the
   campaign directory whose ledger omits those units (`--allow-partial`). Both results are reported. If
   a verdict differs between them, the difference is reported next to the primary verdict and the
   affected claim is stated as sensitive to the overlap; the primary verdict is not replaced.
2. B's 120 phase traces (about 1.5 GB) are kept on the author's laptop, not in the repository; every
   other B file is in the repository, and the trace hashes are listed in `SHA256SUMS/`. The frozen
   analysis needs the traces for every B hypothesis, so B is analysed only once the traces are supplied
   and match those hashes. No B analysis is run without them.

No hypothesis, criterion, threshold, cell, round or analysis code changed.
