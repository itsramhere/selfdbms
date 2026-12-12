# CloudLab campaigns A to E: preregistration

Status: **DRAFT, NOT FROZEN.** Nothing here binds until the author approves it and it is committed
with the status changed to FROZEN, before any real trial of these campaigns. Section 9 lists the
decisions still open. Items marked *proposed* were not in the author's work list and were filled in
from earlier protocols; the author may change them before the freeze, not after.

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
  arm cells.

## 4. Campaign B: X-cltrace-v1

Entries `CB_r<r>_d<d>`: r in {4, 16} x reader delay d in {20, 200} us (4 entries), k=2.
Treatments `plain` (no phase recording), `stats` (phase stats only) and `traced` (full per-operation
trace, `<trial>_phases.csv.gz`). Short runs: 1 s warmup, 2 s window. 3 rounds: 72 trials, about
28 min.

Purpose: a measured timeline figure to replace the schematic Fig. 1, a direct look at the bimodal
read-latency split, and a check that recording does not change what it records.

- **H-CB1 (recording neutrality, *proposed*).** For each entry and arm, R and W under `stats` and
  under `traced` are equivalent to `plain` within [0.90, 1/0.90]: Holm-adjusted TOST, family of 32.
  If H-CB1 fails, the traces are still reported, with the measured cost.
- **H-CB2 (admission mechanism, *proposed*).** Under CoarseLock, reads per reader per exclusive
  window measured from the trace (`a_trace`, Section 7) is inside [0.90, 1.10] in all 4 entries.
  Holm family of 4.
- Descriptive: the timeline figure, the read-lock wait distribution by arm, and its split at the
  commit-to-flush-check window. With n = 3, B makes no claim beyond H-CB1 and H-CB2.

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
`inline` (k=1). 10 rounds (*proposed*): 160 trials, about 1 h 27 min.

- **H-CD1 (where coupling holds).** Under CoarseLock, per-entry mean q is inside the k band of H-CA1,
  for each w and k (8 bands). Holm family of 8. The smallest w at which a band fails is reported as
  the coupling boundary. It is descriptive, because it is chosen from the data.
- **H-CD2.** The q model predicts q within the tolerance in all 16 cells; W enters as the total over
  writers.
- Descriptive: per-writer and aggregate throughput, write latency p50 and p99, the writers' share CV,
  and conflict counts, which must be zero.

## 7. The q model and trace measures (all campaigns)

Measured q = R/(rW), with R and W the in-window throughput summed over all workers.

With saturated writers, every exclusive release opens one reader admission window. Windows arrive
every C = 1/(kW). Here k is the measured number of exclusive acquisitions per commit, and W is
summed over all writers. A reader's hold plus its time outside the lock, h + o (phase-stat means),
spans x = (h + o)/C windows. The step model predicts q_hat = k / max(1, ceil(x)). The smooth variant
predicts k/(x + 1/2) for x >= 1, and k below that. One of the two is the scored predictor
(decision 2). A cell passes if the mean of q_hat/q - 1 over its trials is within +/-0.15
(*proposed*). Trials with x within 0.10 of an integer, x >= 0.9, are flagged `boundary` and not scored.
This is a point criterion and is in no Holm family.

Trace measures (B): reads are placed in the window closed by the next exclusive acquisition.
`a_trace` is reads per reader per window. `repeat_share` is the share of reads that repeat a
reader's window. Above 5% (decision 3) it is flagged; it excludes nothing.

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

Host (CloudLab, *proposed*): one bare-metal node for all campaigns, recorded by
`scripts/cloudlab/setup_node.sh`. Scratch data on a local NVMe filesystem. Performance governor
(`--tune`), state recorded before and after. No other workload. Campaigns run sequentially in the
order B, A, D, E, C. B runs first, so a recording cost can be found before A's phase stats are relied on.

## 9. Open decisions (author)

1. **Model predictor:** step (current) or smooth k/(x + 1/2) as the scored q_hat.
2. **Model tolerance:** +/-0.15 (proposed), or another value.
3. **Repeat flag threshold:** 5% (proposed).
4. **D's readers and delay:** r = 4 and 20 us (proposed), or add r = 16.
5. **C on this node:** decided after the hold-share check of Section 5.
6. **Memtable size:** 1 MiB as in every earlier X campaign. At 8 writers this flushes more often.
   Flushes are counted, and measured k absorbs them.
7. **Rounds for B, D and E:** 3, 10 and 10 (proposed). A's 10 is from the work list.

## 10. Analysis

`research/experiments/analysis/x_cloudlab_analyze.py <design> <campaign dir>`; tests in
`test_x_cloudlab_analyze.py`. The analysis rebuilds each cell's treatment independently of the Go
table and refuses any plan or artifact that disagrees. C uses the frozen X-memtable-v1 analysis.

## 11. Deviations log

None yet. Before this draft, only adhoc calibration trials and 200 ms unit-fixture runs of each cell
were executed. Neither is campaign data.
