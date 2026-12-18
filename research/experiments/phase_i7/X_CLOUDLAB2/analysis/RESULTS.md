# CloudLab session 2: results of campaigns H and F

Protocol: `../../X_CLOUDLAB2_PREREGISTRATION.md` (frozen at `c5ae029`, before any trial). Node and run:
`../NODE_LOG.md` (c6620 `er075`, 2026-12-16, git_head `1b57db9`). Analysis:
`research/experiments/analysis/x_cloudlab2_analyze.py`, unchanged since the freeze.

## Integrity

- The committed tarballs match the node-side hashes; every file of clmemhold (609) and every non-trace
  file of clident matches the node's lists.
- The full clident tarball (release `x-cloudlab2-data`, four parts) rejoins to sha256
  `4a802b38...15cb`, the node-side hash; all 1,449 files, including the 360 phase traces, match.
- Each analysis was run twice with byte-identical output: `clident.json` sha256
  `e5a9382fe2a7ce87ab50899ac6daf94131d02e4ddab7f4a71f843b6cce6d5f72`, `clmemhold.json` (stored gzipped)
  sha256 `8fd4062359b17720351d84a9098e080bcb5543c7b1e1034b229ce4c3fdc761f3`.
- H 360/360 and F 200/200 trials succeeded; no failure, retry, missing trial or dropped unit; no
  deviation.

## H, X-clident-v1 (CoarseLock, d = 20 and 200 us)

| Test | Verdict | Values |
|---|---|---|
| H-I1 reads per reader per window in [0.90, 1.10], both locks | supported, 8/8 | 1.001 to 1.009 |
| H-I2 distinct share in [0.90, 1.10] under phase-fair | supported, 4/4 | 0.997 to 0.999 |
| H-I3 phase-fair minus Go distinct share > 0 | supported, 4/4 | +0.172 to +0.276 |
| H-I4 Go: repeats with writer pending >= 0.90, after a no-block read >= 0.80 | supported, 4/4 | pending 0.966 to 0.994; after short read 0.940 to 0.9999 (short reads are about 0.30 of all reads) |

Under Go's lock the distinct share was 0.804, 0.825, 0.721 and 0.737 (r4 d20, r4 d200, r16 d20, r16
d200), replicating campaign B (0.804, 0.826, 0.721, 0.737). All three planned paper claims hold:
the count form, identity restored by a lock that cannot be stolen from, and permit stealing after
short reads as the cause of repeats.

Exploratory (no verdicts):
- d = 0: q is above 2 under both locks (r4: 2.009 Go, 2.037 phase-fair; r16: 2.075, 2.114) although
  phase-fair brings the distinct share to 0.999 and 0.995. Session 1's H-CA1 failure at r16 d0 is
  therefore not stealing; re-entry during the writer's free period, named as the rival in the
  protocol, is consistent with this but was not tested.
- Lease: phase-fair removes nearly all repeats (repeat share 0.002 to 0.008 at d = 20 and 200) but
  leaves q almost unchanged at r = 4 (1.191 vs 1.190; 0.257 vs 0.258) and raises it at r16 d20 (1.285
  to 1.405). Stealing is not the reason for the Lease model's misfit.
- Phase-fair over Go throughput: neutral at d = 200; at r = 16 and d = 0 or 20 it costs 5 to 13% of
  reads and 4 to 22% of writes.

## F, X-clmemhold-v1 (Snapshot)

| Test | Verdict | Values |
|---|---|---|
| H-F1 slope of log R on log free share at fixed rate in [0.80, 1.25] | supported, 4/4 | 1.013, 0.985, 1.017, 0.974 (183 same, 183 shadow, 732 same, 732 shadow); 90% CIs within [0.943, 1.059] |
| H-F2 shadow C732/C183 equivalent to 1 | supported | 0.972, 90% CI [0.960, 0.984], p_TOST 7e-7 |
| H-F3 (C732/C183) same over shadow > 1 | supported | 1.290, 90% CI of log [0.236, 0.273] |
| H-F4 Q = R_sync / (C free_sync) equivalent to 1 | supported, 4/4 | 0.977 to 1.010 |
| H-X manipulation | supported | no flushes; hold share rises strictly with delay, by 0.452 to 0.453; shadow memtable share 0; same 0.084 (183) vs 0.302 (732) |

All three planned paper claims hold: reads scale with free share at a fixed rate; the memtable
explanation; sync costs reads only through its hold. As stated in the protocol, the rival "sync costs
reads nothing" (R_sync / R_d0000) is also equivalent at all four combinations (0.940 to 0.985), because
the sync hold share here is only 0.02 to 0.07; F cannot tell the two apart.

## Against session 1's weaknesses

| Session 1 | Now |
|---|---|
| H-CB2: one read per reader per acquisition only on average | Explained and tested: Go's RWMutex lets a reader that finishes a no-block read take a released reader's place; a phase-fair lock restores one read per reader per window |
| H-M1: memtable explanation not confirmed | Confirmed (H-F1 to H-F3) |
| Lease q model misfit | Open; deferred (protocol Section 11). H shows stealing is not its cause |
| H-CA1 r16 d0: q above k | Open; not stealing (H exploratory) |
