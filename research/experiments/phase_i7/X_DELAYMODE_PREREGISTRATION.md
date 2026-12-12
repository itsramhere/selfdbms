# X-delaymode-v1 preregistration

Status: PRE-DATA. FROZEN once committed before any real trial. The engine's default path, earlier
campaign statistics, margins and frozen earlier plans do not change. Earlier results stand as they ran.

## 1. Purpose

With a saturated writer, CoarseLock read more than Lease through 200 us and less at 2 ms. The paper explains
this through reads per commit. The injected delay also changes method between those doses: below 1 ms it
spins with CPU yielding, and at 2 ms it sleeps for 1.5 ms and then spins. The crossover therefore coincides
with a change of method, and no campaign has separated them.

This campaign runs both doses under one method. A precise 200 us sleep is not available on this host, since
the recorded 1 ms sleep averages about 1.5 ms, so the shared method is the yielding spin. The hypotheses
arose from earlier data; these are new-data tests with fresh seeds.

## 2. Design

Campaign ID `X-delaymode-v1`; default master seed 20261114; driver `-design delaymode`. Plan field
`settle_ms` = 20000. All other protocol follows the existing driver. Arm labels: A = CoarseLock,
AMIN = Lease. Snapshot is omitted.

### The treatment, spec field `read_delay_mode`

When `spin`, the injected delay yields and spins for its whole duration at any dose. When absent, the
existing method applies: yielding spin below 1 ms, sleep then spin at 1 ms and above. The field applies to
every delayed point read, including writer validation. At 200 us the two methods are the same code path, so
this campaign runs only the default there.

### Cells

The specifications of first-campaign `X1_r{04,16}_d{0200,2000}`: a free-running writer, 1 MiB memtable, four
initial tables, 2 s warmup, 10 s window, 200 ms cooldown, no compaction, WAL sync on, sync instrumentation
on, `diag_trace` off.

| Treatment | Delay | `read_delay_mode` | Method used | Cell ID |
| --- | --- | --- | --- | --- |
| `d0200_spin` | 200 us | absent | yielding spin | `DM_r04_d0200_spin`, `DM_r16_d0200_spin` |
| `d2000_spin` | 2 ms | `spin` | yielding spin | `DM_r04_d2000_spin`, `DM_r16_d2000_spin` |
| `d2000_sleep` | 2 ms | absent | sleep then spin | `DM_r04_d2000_sleep`, `DM_r16_d2000_sleep` |

Two reader settings, three treatments, two arms, ten rounds: 120 trials.

### Order and seeds

An entry is one reader setting's six runs in one round, ID `DM_r%02d`. Each round k = 1..10 shuffles the two
entries with `rand.New(rand.NewSource(int64(master + uint64(k)))).Perm(2)`. Within an entry the six runs are
shuffled with `rand.New(rand.NewSource(int64(master)*1000 + int64(k)*100 + int64(i))).Perm(6)`, with i the
entry's list index. Seed is `pairedSeed(master, entryID, k)`, shared across the six runs. Trial ID
`<cell>_t%02d_<arm>`.

## 3. Definitions

W and R are in-window completions per second. q = R / (r W) per trial. Read ratio = R_A / R_AMIN within a
round and treatment. The equivalence classes are as X-paced-v1 section 3, margin +/- ln(1/0.90), on the 90%
paired log-t CI with Holm-adjusted TOST.

## 4. Confirmatory predictions

**H-DM1 (primary).** The crossover occurs under one delay method. At both reader settings, the read ratio has
a 95% paired log-t CI wholly above 1 under `d0200_spin` and wholly below 1 under `d2000_spin`. Supported only
if all four hold.

**H-DM2.** CoarseLock's arithmetic mean q over rounds, with a 95% t CI, lies wholly inside [1.90, 2.10] in all
six cells. Supported only if all six hold.

**H-DM3.** At 2 ms, the method does not change the read ratio. (R_A / R_AMIN) under `d2000_spin` over
(R_A / R_AMIN) under `d2000_sleep`, paired by round, is `equivalent` at both reader settings, one Holm family
of two. Supported only if both are `equivalent`.

## 5. Use in the paper and descriptive reporting

The paper states only what these tests support.

- If H-DM1 holds, the paper says the crossover also occurred when both doses used one delay method, so the
  change of method did not create it.
- If H-DM1 fails, the paper reports the crossover as dependent on the delay method and does not explain it
  through reads per commit alone.
- If H-DM1 holds and H-DM3 fails, the paper says the crossover survives and the method changes its size.

Descriptive, no prediction: write ratio S and read ratio with 95% CIs per cell; q under Lease per cell; R, W and
read-lock hold per arm and treatment; spin over sleep ratios of R and W per arm; first-acquisition commit wait;
read and write p50 and p99. Comparison with first-campaign values is across-campaign and descriptive, because
that campaign did not pause and did not have the manager lock's interface call.

## 6. Failures, drift, host protocol

Failure, zero and missing-data rules are as X-paced-v1 section 5. Failed attempts are retried once; a second
failure drops that complete entry-round unit from paired tests and it is listed. No outcome-based exclusions. AC
power; no other user applications; no Codex, ChatGPT or WSL VM process at the start; Windows power mode and
Defender as found and recorded. The operator and the assistant leave the machine alone during the run, and any
interaction or background process is recorded as a deviation.

Limits: one host, one writer, injected delay. A yielding spin at 2 ms uses more CPU than real device waits, and
sixteen readers run on twelve logical CPUs, so spin cells can add CPU contention. This campaign tests whether
the crossover depends on the method; it does not show that either method reproduces a device. X-realism-v1
addresses device reads.

## 7. Analysis and deviations log

Analysis: `research/experiments/analysis/x_delaymode_analyze.py`, CLI `--data-dir --output-dir
[--allow-partial]`. Deterministic outputs `x_delaymode_results.json` and `x_delaymode_tables.md` with provenance,
plan and ledger hashes, runner, revision, platform, exclusions, failures, missing units and every prediction
above. Bootstrap sensitivity uses 10000 paired resamples, seed 20261114.

- Mechanical smoke, excluded from every analysis: to be run after the freeze, first trials of the plan only,
  reading status, cleanup and gaps, not outcomes. Recorded here if run.
- Plan SHA-256 (indented JSON bytes without trailing newline): `a3292283f74d9553ebfe179356bcc62552e0807d8ff46adc0b5466b2113633ca`
- Unit tests, synthetic fixtures and the driver dry-run are mechanical verification, not campaign observations.
