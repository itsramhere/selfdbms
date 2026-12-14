# Campaign C (X-memtable-v1 on CloudLab): review

The reviewer could not write a Markdown report, so its hand-back text is saved here. Its independent
recomputation (`scripts/verify_c.py`) reads raw trial files and the ledger and imports no repository
code.

## Verdicts

The independent recomputation and the committed outputs agree on every test to 12 or more digits.

| Test | Result |
|---|---|
| H-M1(a): shadow slope, 90% CI inside [0.80, 1.25] | 1.345, CI [0.794, 1.895]: not supported |
| H-M1(b): shadow minus same, CI above 0 | 4.833, CI [4.172, 5.494]: supported |
| H-M2: Page test and R183/R732 for `same`, sync off | L 299, exact p 4.89e-13; ratio 0.803, CI [0.786, 0.821]: supported |
| H-M3: shadow R183/R732 equivalent | 1.042, CI [1.024, 1.060], p_TOST 4e-5: equivalent |
| H-M4: Q equivalent to 1, Holm family of 8 | all 8 equivalent; largest Holm p 5.4e-4 |
| H-X: no flushes; shadow share; `same` share rising | 0 flushes; shadow memtable share exactly 0 in all 80 trials; `same` share 0.084, 0.163, 0.237, 0.302 |

## Rerun
- Byte-identical to the committed results JSON (after gunzip), tables and PNG.
- Plan SHA-256 equals the hash frozen in the protocol; 160 trials, all first-attempt successes.
- Analysis code unchanged between 3e5dddb and HEAD. C ran 20:20 to 21:45 UTC, outside the D3 windows.

## Checks of the first RESULTS.md
- Correct: the memtable explanation is not claimed because H-M1(a) fails (memtable protocol Section 5).
- To be stated per combination: "capacity times free share holds at all eight combinations"; the
  frozen output's `capacity_times_free_share_all` flag is false.
- Wide shadow-slope CI: the per-round range of ln(free share) is only 0.053 to 0.056 (shadow) and
  0.053 to 0.059 (same), against about 1.05 on Windows. That range predicts a per-round slope standard
  error of about 0.8; the ten shadow slopes have SD 0.95.
- Wrong source: the first RESULTS.md quoted Lease calibration hold shares. C ran Snapshot; its measured
  sync-on hold shares were 0.021, 0.044, 0.054 and 0.073 (spread 0.0525).
- Missing: the point estimate 1.34 is itself above 1.25, so a narrower CI would still fail.
- Missing descriptives: the `same` slope is -3.49 (CI [-3.95, -3.02]), against +0.78 on Windows, so the
  sign reversed; it is most of what makes H-M1(b) pass. Pooled within-rate slopes: 10.2 (same), 21.8
  (shadow).

## Preregistered descriptives
- Largest fsync 0.451 ms in the whole campaign; none at or above 25 ms.
- Q 0.985 to 1.027 across the eight combinations.
- Shadow over same capacity: 0.90, 0.85, 0.77 and 0.69 at 183, 366, 549 and 732 writes/s.
- Hold share against calibration: the 183 and 732 endpoints agree within 0.002; C is higher at 366
  and lower at 549, because hold per commit is not constant across rates.

## Earlier Windows results
X-memtable-v1 was never run on Windows (only a smoke run and an aborted start). Against
X-followup-v1 on Windows: memtable shares replicate closely; the rise in `same` capacity with rate is
similar (+26% here, +29% there); hold share is about 10 times lower and reads 3 to 9 times higher.

## Concerns
1. H-M4 cannot tell its model from "sync costs reads nothing": assuming sync-on reads equal sync-off
   reads also passes the same equivalence test at all 8 combinations (raw p 2e-5 to 4e-3).
2. Shadow reads fall about 4% with write rate even with sync off (CI excludes 1); a post hoc trend test
   gives p 2e-4.
3. The within-rate slopes (10.2 and 21.8) are not plausible as cause and effect: within a cell the SD
   of ln(free) is about 0.001, yet the two correlate at 0.92 to 0.94 in shadow 183 and 366.
4. Platform metadata in every trial is mislabelled ("NTFS", "1.2.0-windows", a Windows clock name)
   although the node ran Linux.
5. Memtable plus SSTable read counters exceed completed reads by 8 to 15%; the memtable share as
   defined is unaffected.

Post hoc ideas, not findings: a larger memtable of never-read shadow keys may slow every read, or the
writer may compete for CPU; a per-trial node speed state may be a common cause behind concern 3.
