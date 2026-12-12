# X-lowdose-v1 preregistration

Status: PRE-DATA. FROZEN once committed before any real trial. The engine's default path, earlier
campaign statistics, margins and frozen earlier plans do not change. Earlier results stand as they ran.

## 1. Purpose

X-intervention-v1 removed the redundant second exclusive acquisition and CoarseLock's read gain fell.
It had five pairs and tested no equivalence. On its data, the one-acquisition CoarseLock/Lease read
ratios at zero and 20 us had raw TOST p of 0.028 to 0.046 at the paper's margin, and Holm-adjusted p of
about 0.11 across four tests, so parity is inconclusive. The paper says the gain was removed. This
campaign tests that word directly, on new data with fresh seeds. The hypotheses arose from earlier
data, so these tests are not independent of how the hypotheses arose. Earlier data are not pooled.

## 2. Design

Campaign ID `X-lowdose-v1`; default master seed 20261113; driver `-design lowdose`. Plan field
`settle_ms` = 20000. All other protocol follows the existing driver. Arm labels: A = CoarseLock,
AMIN = Lease. Snapshot is omitted.

### Cells

The specifications of first-campaign `X1_r{04,16}_d{0000,0020}`: a free-running writer, 1 MiB memtable,
four initial tables, 2 s warmup, 10 s window, 200 ms cooldown, no compaction, WAL sync on, sync
instrumentation on, `diag_trace` off. Each is crossed with the commit path: `second` (default,
`inline_flush_check` absent) and `inline` (`inline_flush_check` true). Cell ID
`LD_r04_d0000_second` and so on. Four settings, two paths, two arms, fifteen rounds: 240 trials.

### Order and seeds

An entry is one setting's four runs in one round, ID `LD_r%02d_d%04d`. Each round k = 1..15 shuffles the
four entries with `rand.New(rand.NewSource(int64(master + uint64(k)))).Perm(4)`. Within an entry the runs
are shuffled with `rand.New(rand.NewSource(int64(master)*1000 + int64(k)*100 + int64(i))).Perm(4)`, with i
the entry's list index. Canonical runs are second/A, second/AMIN, inline/A, inline/AMIN. Seed is
`pairedSeed(master, entryID, k)`, shared across the four runs. Trial ID `<cell>_t%02d_<arm>`.

### Why fifteen rounds

A simulation used the standard deviations implied by X-intervention-v1's one-acquisition intervals (0.057
to 0.080) and required all four tests to pass after Holm. If the true ratios equal the earlier point
estimates (0.963 to 0.987), power is about 0.89 at twelve rounds and 0.97 at fifteen.

## 3. Definitions

W and R are in-window completions per second. q = R / (r W) per trial. Read ratio = R_A / R_AMIN within a
round and path. Ratio of ratios = (R_A / R_AMIN) inline over (R_A / R_AMIN) second within a round. The
equivalence classes are as X-paced-v1 section 3, margin +/- ln(1/0.90), on the 90% paired log-t CI with
Holm-adjusted TOST.

## 4. Confirmatory predictions

**H-LD1 (primary).** On the inline path, the read ratio is `equivalent` in all four settings, one Holm
family of four. Supported only if all four are `equivalent`.

**H-LD2.** On the second path, the read ratio has a 95% paired log-t CI wholly above 1 in all four
settings. Supported only if all four hold.

**H-LD3.** The ratio of ratios has a 95% paired log-t CI wholly below 1 in all four settings. Supported
only if all four hold.

**H-LD4.** CoarseLock's arithmetic mean q over rounds, with a 95% t CI, lies wholly inside [1.90, 2.10] on
the second path and wholly inside [0.95, 1.05] on the inline path, in all four settings. Supported only if
all eight hold.

## 5. Use in the paper and descriptive reporting

The paper states only what these tests support.

- "Removed" or an equivalent word is used only if H-LD1 holds, and only at these settings.
- If H-LD1 fails and H-LD3 holds, the paper says removing the acquisition reduced the gain and parity was
  not established, naming the settings that were equivalent, non-equivalent or inconclusive.
- If H-LD3 fails, the paper reports that the reduction did not replicate at the settings where it failed.

Descriptive, no prediction: write ratio S and read ratio with 95% CIs per setting and path; W_A and W_AMIN
inline over second; q under Lease per path; first-acquisition commit wait; read and write p50 and p99;
per-setting TOST p values before and after Holm. Comparison with X-intervention-v1 is across-campaign and
descriptive, because that campaign did not pause and did not have the manager lock's interface call.

## 6. Failures, drift, host protocol

Failure, zero and missing-data rules are as X-paced-v1 section 5. Failed attempts are retried once; a
second failure drops that complete entry-round unit from paired tests and it is listed. No outcome-based
exclusions. AC power; no other user applications; no Codex, ChatGPT or WSL VM process at the start; Windows
power mode and Defender as found and recorded. The operator and the assistant leave the machine alone
during the run, and any interaction or background process is recorded as a deviation.

Limits: one host, one writer, injected delay at 0 and 20 us only. Equivalence means within the margin the
author chose, not identical.

## 7. Analysis and deviations log

Analysis: `research/experiments/analysis/x_lowdose_analyze.py`, CLI `--data-dir --output-dir
[--allow-partial]`. Deterministic outputs `x_lowdose_results.json` and `x_lowdose_tables.md` with
provenance, plan and ledger hashes, runner, revision, platform, exclusions, failures, missing units and
every prediction above. Bootstrap sensitivity uses 10000 paired resamples, seed 20261113.

- Mechanical smoke, excluded from every analysis: to be run after the freeze, first trials of the plan
  only, reading status, cleanup and gaps, not outcomes. Recorded here if run.
- Plan SHA-256 (indented JSON bytes without trailing newline): `6e79732367539c6343fcd130c957abe5ff8a26f6ed9b2f8ef855ae593306833c`
- Unit tests, synthetic fixtures and the driver dry-run are mechanical verification, not campaign
  observations.
