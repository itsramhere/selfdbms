# CloudLab node log: campaigns B, A, D, E, C

Run of `scripts/cloudlab/HANDOFF.md` against the frozen `X_CLOUDLAB_PREREGISTRATION.md`, driven from
the author's laptop over SSH. All times UTC, 2026-12-13.

## Node

- Host `er097.utah.cloudlab.us` (internal name `node0.ramiyer-331487.lsmreadcost-pg0.utah.cloudlab.us`),
  Utah c6620 as reserved under deviation D2; booted 11:59.
- CPU: Intel Xeon Gold 5512U, 1 socket, 28 cores, 2 threads per core, 56 logical CPUs, 1 NUMA node.
- Memory: 125 GiB (134,545,874,944 bytes).
- OS: Ubuntu 24.04.5 LTS, Linux 6.8.0-149-generic. Go go1.26.3 (installed by `setup_node.sh --install-go`).
- Disks (`lsblk -d`): `nvme0n1` and `nvme1n1`, both Dell DC NVMe ISE 7450 MU U.2 800 GB, transport nvme,
  rotational 0. `nvme0n1` holds the OS (root ext3, 64 GB). `nvme1n1` had no partitions, filesystem or
  mount; after checking that (`wipefs -n`, `blkid`, `findmnt`) it was formatted ext4 and mounted at
  `/mydata`, with the author's authorization in chat. Scratch: `/mydata/i7` on `nvme1n1`.
- CPU state: governor `powersave` before, `performance` after `--tune`; SMT active; turbo on
  (`no_turbo` 0); THP `madvise`. Recorded in `node/…/_node/hw/cpu_state_{before,after}.txt`.
- `git_head` for setup, binaries and every approval: `3e5dddbd5d308badc993d1409ad482b0351db00d`. The node
  checkout was clean (`git status --porcelain` empty) after setup, after calibration and after the dry runs.
- Binaries (`_node/bin/SHA256SUMS`): `i7trial` 98fdb5c61836437023b48b9170f59779db2204ab0169ed99ce1f1b199446f323,
  `xcampaign` dbc6732d85f973a4e751c1b23dab85a33ab90d20c84008fbd3e5d4f861b08f91.

## Setup and calibration

- `setup_node.sh --data-dir /mydata/i7 --install-go --tune`: 12:11:10 to 12:11:57. NVMe and CPU checks
  passed; `go test -race -count=1 ./...` passed in all 12 packages; block and O_DIRECT smoke trials passed.
- Calibration, both grids into `_node/calibration`: 12:12:41 to 12:33:54.
- `feasibility.json`, applied mechanically (Section 9):
  - `d_cpus`: 56 logical CPUs against a minimum of 16, `ok` true. D runs.
  - `c_hold_share`: Lease hold share 0.0222 (183 writes/s), 0.0389 (366), 0.0596 (549), 0.0749 (732);
    spread 0.0527 against a minimum of 0.05, `run_c` true. C runs.
  - `memtable_w8`: at most 13 flushes per window; reported only.
- Only these feasibility values were read from calibration.

## Dry runs and approvals

All five dry runs at 12:34 planned the expected trial counts, all with runner_sha256 98fdb5c6…f323:

| Design | Campaign | Trials | plan_sha256 |
|---|---|---|---|
| cltrace | X-cltrace-v1 | 360 | 894f312f7e6ab92ba08dc1c05603b3e4f715b64c44f3818ce0d3efd17ed603be |
| clcoupling | X-clcoupling-v1 | 320 | 315e3ac556b0412bb7453f533d7141fa6387270fbdcdcfe0b2c35f9b0a8536c7 |
| clwriters | X-clwriters-v1 | 160 | efb528cdb72e0699ae974203502d81b86b120207aa985013beb49deb32ad79f6 |
| clnvme | X-clnvme-v1 | 80 | a83eb243049defb2ae4b25194deb04fe64a667d2478644cfaee56e2b92797cd7 |
| memtable | X-memtable-v1 | 160 | 8560df67fb5fae4f70f9a93ed8451e5ffa70983b049a3cfe318efd4fa8f5cad9 |

The author was shown the feasibility values, the trial counts, ETA, `git_head` and runner hash and asked
to approve the chain. Answer, quoted in every approval file: "Approve all five". Approvals are in the
node tarball under `approvals/`.

## Campaigns

One chain, run in the frozen order, each campaign starting only after the previous one finished with
nothing remaining (`chain.out` in the node tarball):

| Campaign | First trial start | Last trial end | Success | Failed | Retries |
|---|---|---|---|---|---|
| B X-cltrace-v1 | 12:35:41 | 15:17:13 | 360 | 0 | 0 |
| A X-clcoupling-v1 | 15:17:46 | 18:09:31 | 320 | 0 | 0 |
| D X-clwriters-v1 | 18:10:52 | 19:36:33 | 160 | 0 | 0 |
| E X-clnvme-v1 | 19:36:57 | 20:19:38 | 80 | 0 | 0 |
| C X-memtable-v1 | 20:20:02 | 21:45:44 | 160 | 0 | 0 |

No stop, failure, retry or resume. Results were packed by `collect.sh` at 21:45:49 (B) and 21:46:29
(others), after the chain process had exited.

## Other activity on the node during the campaigns

- Status checks over SSH about every 10 minutes (`kill -0`, `progress.json`, `tail`, `df`).
- One read-only copy of the finished campaign B's output directory off the node, 17:37:39 to 18:55:56,
  under `nice -n 19` and `ionice -c3`, reading only the system disk (`nvme0n1`; campaign scratch is on
  `nvme1n1`). It overlapped A's last 32 minutes and D's first 45 minutes.
- One similar copy of the finished campaign A's output directory (6 MB), a few seconds at about 19:00,
  during D.

## Files here

- `campaigns/`: one tarball per campaign as written by `collect.sh` (scratch `data/` excluded), named
  `<campaign id>_<collect.sh name>`. Exception: B's tarball is rebuilt without its 120 phase traces
  (`trials/*_phases.csv.gz`, about 1.5 GB), which stay on the author's laptop together with B's original
  `collect.sh` tarball. The other 1,089 files of B match `SHA256SUMS/cltrace_*.SHA256SUMS`, which still
  lists the traces with their hashes.
- `SHA256SUMS/`: every `.SHA256SUMS` from collection (one line per file inside each tarball), and
  `node_side_tarballs.sha256`, the hashes of the tarballs as they were on the node. The A, D, E and C
  tarballs and the node tarball here are those files unchanged; B's original tarball is listed there too.
- `node/node_node0.tar.gz`: `_node/hw`, `_node/calibration` (with `feasibility.json`), `platform.json`,
  `selftest.json`, `test_race.log`, `approvals/`, `chain.out`, `calibration.out`.

Unpack and verify, for example:

```bash
cd research/experiments/phase_i7/X_CLOUDLAB && mkdir -p unpacked
for t in campaigns/*.tar.gz; do tar -xzf "$t" -C unpacked; done
(cd unpacked/clcoupling && sha256sum -c --quiet ../../SHA256SUMS/clcoupling_*.SHA256SUMS)
(cd unpacked/cltrace && grep -v '_phases.csv.gz$' ../../SHA256SUMS/cltrace_*.SHA256SUMS | sha256sum -c --quiet)
```

Without the traces, B's H-CB2 and the repeat diagnostic cannot be recomputed from this folder; H-CB1 can.

## Protocol

No hypothesis, criterion, threshold, cell, round, code, script or analysis was changed, and no deviation
beyond D1 and D2 arose on the node.
