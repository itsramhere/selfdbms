# CloudLab session 2, campaigns H and F: preregistration

Status: **FROZEN** on 2026-12-14, before any trial of these campaigns, by the author's delegate under
the author's standing delegation ("for all the open issues and concerns, take the decision you think is
best"). From this commit on, no hypothesis, criterion, threshold, cell, round count or analysis rule
changes; any departure is recorded in Section 12 as a deviation, with its reason, before the data it
affects is analysed. The analysis code (`x_cloudlab2_analyze.py`, and the frozen modules it imports)
and the Go campaign tables at this commit are part of the frozen protocol. The author may withdraw or
replace this protocol before the first trial; a replacement is a new version, not a deviation.

## 1. Purpose

Session 1 (`X_CLOUDLAB_PREREGISTRATION.md`, results in `X_CLOUDLAB/analysis/RESULTS.md`) replicated
admission coupling on Linux but left three weaknesses. This session tests the two that a campaign can
settle now:

| Weakness in session 1 | Campaign | Driver design | Campaign ID |
|---|---|---|---|
| H-CB2 failed: under CoarseLock about 0.72 to 0.83 of reader-window slots hold a distinct reader, so "each reader completes one read per exclusive acquisition" holds only on average | H | `clident` | X-clident-v1 |
| H-M1 failed: the shadow-key slope of log R on log free share was 1.345, CI [0.794, 1.895], so the memtable explanation was not confirmed | F | `clmemhold` | X-clmemhold-v1 |

The third weakness, the q model's misfit for Lease (H-CA4, H-CD2, H-CE3), is **deferred** (Section 11).

No failed session-1 test is rerun in the hope that it passes. H and F each test a mechanism that, if
right, explains a session-1 failure, against a named rival that predicts a different result.

## 2. What was looked at before this protocol (disclosure)

1. **Campaign B's traces (post hoc, exploratory).** After session 1's frozen analysis, the 60
   CoarseLock traces of X-cltrace-v1 were examined. In every trace checked, counting each read in the
   window of the writer acquisition that precedes it:
   - the count per window is r (reads per reader per window 1.001 to 1.009), while 0.72 to 0.83 of
     reader-window slots hold a distinct reader;
   - 0.937 to 1.000 of repeats (a reader's second read in one window) follow a read by the same reader
     that read no block (io_blocks 0); about 0.30 of all reads read no block;
   - 0.967 to 0.994 of repeats entered the lock after the writer that closes their window had called
     Lock, that is, while the writer was pending.
   One trace, read event by event: at a commit's release the writer immediately calls Lock for the
   flush check; reader 0 finishes a block-free read in 0.7 us, calls RLock again and is admitted
   while the writer is pending, and reader 3, which had been waiting since before the commit, is not
   admitted until after the flush check. The count of r per window is kept; the identity is not.
2. **Mechanism this suggests (to be tested, not assumed).** Go's `sync.RWMutex.Unlock` adds back one
   reader slot for each reader waiting and releases them through a runtime semaphore. A reader that
   finishes a short read and calls RLock before a released reader has run can take the semaphore
   count meant for that reader ("permit stealing"). The count is conserved; the identity is not.
   The repository's experimental phase-fair lock (`lsmengine/lockpolicy.go`, used in X-locks-v1)
   admits, at a writer's release, exactly the readers holding tickets issued before the release, and
   blocks any later ticket while a writer waits. It cannot be stolen from.
3. **Container pilot (design check, not data).** One 1.5 s trial per H cell and arm on this 4-CPU
   cloud container, CoarseLock: reads per reader per window 0.997 to 1.002 under both locks at d = 20
   and 200 us; distinct share 0.738 to 0.896 under Go's lock and 0.995 to 1.000 under phase-fair;
   repeats per read under phase-fair 0.001 to 0.003. One 2 s trial per F cell: the measured hold share
   rose with the delay as designed (by about 0.15 per step) and R/free stayed within about 20% at
   each rate. Pilot numbers are never pooled with, or used to judge, campaign data.
4. **Campaign C (X-memtable-v1) results**: the memtable share and the capacity per rate are known
   (RESULTS.md). F's predictions H-F2 and H-F3 restate what C found in a design where free share no
   longer moves with rate; H-F1 and H-F4 are the tests C could not make.

## 3. Shared design

Both campaigns use the frozen driver (`cmd/xcampaign`), runner (`cmd/i7trial`), ledger, approval
gate, one retry, pause of 20,000 ms before every attempt, and the session-1 artifact checks.

- **H** has the complete-entry layout of session 1's A, B, D and E (Section 2 of the session-1
  protocol): each entry-round unit runs both treatments under both arms (CoarseLock A, Lease AMIN) in
  a shuffled order; all runs of a unit share one paired seed. Master seed 20261217.
- **F** has X-memtable-v1's layout: Snapshot arm (B) only; every round runs every cell once in an
  order shuffled with `rand.NewSource(master + k)`; seeds are `SHA256(master|cell|round)`. Master
  seed 20261216.

## 4. Campaign H: X-clident-v1

### 4.1 Cells

Entries `CI_r{04,16}_d{0000,0020,0200}`: r readers, one writer, reader delay d us held inside the read
lock on the block read path, writer validation delay 0, k = 2 (flush check after release, not
inline), WAL sync on, memtable 1 MiB, every operation traced (ring 262,144 per worker), 5 s window,
1 s warmup. These are session 1's B traced cells with d = 0 added. Treatments: `go` (Go's
`sync.RWMutex`, the default) and `phasefair` (`lock_policy` "phasefair"). 6 entries x 2 treatments
x 2 arms x 15 rounds = **360 trials**, about 2 h 40 min (B took 2 h 39 min for 360).

### 4.2 Measures (per traced trial; `x_cloudlab2_analyze.ident_measures`)

Windows, the span and the wrapped-ring rule are those of session 1, Section 7.5 (`trace_admission`).
A read belongs to window i when acquisition i-1 < its lock_acquired < acquisition i. With N reads in
the span, P distinct (reader, window) pairs and W windows:

- `a_count` = N / (r W): reads per reader per window (the count form, which Section 7.5's prose
  described).
- `a_distinct` = P / (r W): the frozen `a_trace` (the identity form, which its code computed). The
  analysis refuses a trial where the two computations disagree.
- A *repeat* is a read whose same reader's previous in-span read is in the same window; there are
  N - P of them. `repeat_share` = 1 - P/N.
- `repeat_prev_short_share`: share of repeats whose previous read read no block (io_blocks 0 or
  empty).
- `repeat_pending_share`: share of repeats whose lock_enter is at or after the lock_enter of the
  writer acquisition that closes their window.
- Also reported: `short_share`, and repeat share in windows opened by a commit and by a flush check.

### 4.3 Hypotheses (arm A, CoarseLock; entries with d = 20 and 200)

- **H-I1 (count form).** `a_count` lies in [0.90, 1.10] under both locks: 95% t CI of the round mean
  inside the band, Holm family of 8 (4 entries x 2 locks), verdict on Holm-adjusted p < .05 of the
  band test (session 1's H-CB2 rule).
- **H-I2 (identity under phase-fair).** Under `phasefair`, `a_distinct` lies in [0.90, 1.10]; same
  rule, Holm family of 4.
- **H-I3 (phase-fair raises identity).** Per round, `a_distinct`(phasefair) - `a_distinct`(go) > 0:
  one-sided paired t test, Holm family of 4, verdict on Holm-adjusted p < .05.
- **H-I4 (signature of permit stealing, Go's lock).** Under `go`, the cell mean of
  `repeat_pending_share` is at least 0.90 and the cell mean of `repeat_prev_short_share` is at least
  0.80, in each of the 4 entries. Point criteria; CIs reported.

Rivals and what they predict:

| Explanation of distinct share < 1 | H-I3 | H-I4 pending | H-I4 short |
|---|---|---|---|
| Permit stealing (Section 2) | supported | >= 0.90 | >= 0.80 |
| Free-period re-entry: readers re-enter before the writer calls Lock | not supported | about 0 | any |
| Trace artifact (timestamps misassign reads to windows) | not supported | any | near `short_share` (about 0.3) |

Paper mapping: the Fig. 1 caption may say each reader completes one read per exclusive acquisition
*on average* if H-I1 holds; it may say *each reader* only under a lock that cannot be stolen from if
H-I2 and H-I3 hold; the stealing explanation is claimed only if H-I3 and H-I4 both hold.

### 4.4 Exploratory (no verdicts)

- **d = 0.** All reads are short, so stealing predicts many repeats under Go's lock; session 1 found
  q above k at r = 16, d = 0 (H-CA1). Reported: q, `a_count`, `a_distinct` per lock, and q under
  phase-fair against [1.90, 2.10]. Expectation, not a test: phase-fair brings `a_distinct` near 1;
  q may stay above 2 because readers can re-enter during the writer's short free period.
- **Lease (AMIN).** Every measure for both locks, for the deferred Lease model (Section 11).
- **R and W, phase-fair over Go**, both arms: paired ratios, descriptive.

## 5. Campaign F: X-clmemhold-v1

### 5.1 Engine and cells

New experiment-only engine setting, `Config.CommitHoldDelay` (spec field `commit_hold_delay_us`,
refused outside this campaign's cells): a wait inside the commit's exclusive hold, after the WAL
append and memtable apply, before the hold ends. It sleeps for all but the last 0.5 ms and yields
until the deadline (the existing `injectReadDelay`). With WAL sync off it stands in for a sync of
known length, so the writer's hold share changes while the write rate and the disk do not. Default
zero: every earlier plan is byte-identical (session-1 plan hashes and X-memtable-v1's are pinned in
tests and unchanged). The delay falls in the commit's apply phase, which X-memtable-v1's hold share
already counts.

Base cell: X-memtable-v1's (X4, Snapshot, one paced writer, 16 closed readers, zero read delay, 16 MiB
memtable, diag trace). Factors: rate 183 or 732 writes/s; key domain `same` (writes read keys) or
`shadow` (writes never-read keys); and either WAL sync off with delay 0, 0.15, 0.30 or 0.45 of the
write period (183: 0, 820, 1640, 2459 us; 732: 0, 205, 410, 615 us) or WAL sync on with no delay.
20 cells x 10 rounds = **200 trials**, about 1 h 50 min (C took 1 h 27 min for 160).

### 5.2 Quantities

As X-memtable-v1: R, hold share (sum of the four commit phase means x commits / window), free share
= 1 - hold, memtable share. For rate w, domain d and round k, capacity
C = exp(mean over the four delay cells of log(R / free)).

### 5.3 Hypotheses

- **H-F1 (reads scale with free share at a fixed rate).** For each of the 4 rate-domain
  combinations, the per-round OLS slope of log R on log free share over the four delay cells has a
  mean whose 90% t CI lies in [0.80, 1.25] (X-memtable-v1's H-M1 band). All four must hold. This is
  the test C could not make: across C's rates log free share spanned about 0.055, here about 0.6.
- **H-F2 (rate costs no capacity on never-read keys).** Shadow, per round log(C732 / C183):
  equivalence, margin [0.90, 1/0.90], TOST.
- **H-F3 (memtable effect).** Per round, log(C732/C183) for `same` minus that for `shadow`: 90% t CI
  wholly above 0.
- **H-F4 (sync costs reads only through its hold).** For each rate-domain combination, per round
  Q = R_sync / (C x free_sync): equivalence to 1, margin [0.90, 1/0.90], Holm family of 4.
- **H-X (manipulation and validity).** No measured flushes; in each rate-domain combination the cell
  mean hold share rises strictly across the four delays and rises by at least 0.35 from the first to
  the last; shadow memtable share below 0.001 in every shadow cell; `same` memtable share at 732
  above that at 183 (delay-0 cells). A failure suspends interpretation of H-F1 to H-F4.

Rivals: "rate itself costs reads" (a larger memtable or writer CPU slows every read) predicts H-F2
not equivalent; "sync costs more than its hold" predicts H-F4 not equivalent. "Sync costs reads
nothing" (session 1, C concern 1) is reported, R_sync / R_d0000 with the same TOST, but cannot be told
apart from H-F4 where the sync hold share is below the margin; this is stated with the result.

Paper mapping: "reads scale with free share" if H-F1 and H-X; the memtable explanation if H-F2, H-F3
and H-X; "sync costs reads only through its hold" if H-F4 and H-X.

## 6. Statistics, failures

Session 1, Section 8, unchanged: two-sided Student t intervals over complete units; Holm within each
named family; equivalence margin [0.90, 1/0.90] with Holm-adjusted TOST; every result reported
whichever way it goes. F uses X-memtable-v1's rules for its own tests (90% intervals, per-round OLS,
X-paced equivalence classes). Treatment outcomes never fail a trial; one retry; a unit with a failed
run is dropped and listed; no outcome-based exclusions.

## 7. Host and run order

One bare-metal node, set up with `scripts/cloudlab/setup_node.sh --tune`, scratch on local NVMe, no
other workload, nothing else copied off the node while a campaign runs (session 1, D3). Order:
**H, then F**. Total about 4 h 30 min plus setup (15 min) and collection.

Node type: c6620, as in session 1 (deviation D2), so descriptive comparisons with session 1 are on
the same hardware. If none is available, any node with local NVMe and at least 16 logical CPUs, one
socket preferred; the type is recorded and, if not c6620, logged as a deviation before analysis. Every
H and F test is within-campaign, so the node type does not affect a verdict. No calibration grid is
run: no rule of this protocol depends on one.

## 8. Decisions (author's delegate, 2026-12-14, before any data)

1. H keeps B's 15 rounds and 5 s window; d = 0 is exploratory because its rival (free-period
   re-entry) is plausible there and the stealing prediction is not sharp.
2. H-I4 thresholds: pending 0.90; previous-read-short 0.80, which is well above the rival value of
   about 0.3 and below B's lowest observed 0.937, so that oversubscription on a different node does not
   decide the test (the 4-CPU pilot gave 0.888 at r = 16).
3. F's delays add 0, 0.15, 0.30 and 0.45 of the write period, so the largest still leaves the writer
   time to keep its rate (the pilot kept 183 and 732 writes/s exactly).
4. F's rates are C's endpoints; the middle rates add nothing to H-F2 or H-F3.
5. Lease model (G) deferred (Section 11).

## 9. Analysis

`research/experiments/analysis/x_cloudlab2_analyze.py clident|clmemhold <campaign dir> [--out FILE]`;
tests in `test_x_cloudlab2_analyze.py`, which also validate the driver's real plans. Pinned plan
hashes (default master seeds, pause 20,000 ms): clident
`638c57b28a4c576daccd805c31859dcce1b0f8cf46edd399bbc74f458f1e2dd4`, clmemhold
`047377b7936a9af33aa454c191fea53c2b0050f06fd83ba0180974a77c18dbc4`.

## 10. Approvals

As in session 1: the author approves each campaign by name in chat; the approval file quotes their
words and binds the runner and plan hashes. Scripts never write approvals.

## 11. Deferred: Lease admission model (G)

Prototype admission models fitted to session-1 data predicted Lease within -10% to +2% on E but
missed A by up to +47% at d = 0 and biased CoarseLock by up to +11%. Both misses involve who is
admitted when a writer releases, which H measures for both arms and both locks. A Lease model built
before H's traces exist would be fitted to the same data it explains. G is therefore written after H,
from H's traces, and tested out of sample in a later session.

## 12. Deviations log

None yet.
