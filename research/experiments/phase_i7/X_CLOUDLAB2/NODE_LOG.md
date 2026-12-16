# CloudLab node log, session 2: campaigns H and F

Run of `scripts/cloudlab/HANDOFF2.md` against the frozen `X_CLOUDLAB2_PREREGISTRATION.md`, driven from
the author's laptop over SSH. All times UTC, 2026-12-16.

## Node

- Host `er075.utah.cloudlab.us` (internal name `node0.ramiyer-331723.lsmreadcost-pg0.utah.cloudlab.us`),
  type c6620 as reported by the node itself (`/var/emulab/boot/nodetype`); booted 06:38:43.
- CPU: Intel Xeon Gold 5512U, 1 socket, 28 cores, 2 threads per core, 56 logical CPUs, 1 NUMA node.
- Memory: 134,545,883,136 bytes (125 GiB).
- OS: Ubuntu 24.04.5 LTS, Linux 6.8.0-149-generic. Go go1.26.3 (installed by `setup_node.sh --install-go`).
- Disks: `nvme0n1` and `nvme1n1`, both Dell DC NVMe ISE 7450 MU U.2 800 GB, transport nvme, rotational 0.
  `nvme0n1` holds the OS (root ext3, 64 GB). `nvme1n1` had no partitions, filesystem or mount; after
  checking that (`wipefs -n`, `lsblk`, `findmnt`) it was formatted ext4 and mounted at `/mydata`, with the
  author's authorization in chat. Scratch: `/mydata/i7` on `nvme1n1`.
- CPU state: governor `powersave` before, `performance` after `--tune`; SMT active; turbo on
  (`no_turbo` 0); THP `madvise`. Recorded in the node tarball, `_node/hw/cpu_state_{before,after}.txt`.
- `git_head` for setup, binaries and both approvals: `1b57db96ebcab096bb001321843fde1814cb8e23`. The node
  checkout was clean (`git status --porcelain` empty) after setup, after the dry runs and after the chain.
- Binaries (`_node/bin/SHA256SUMS`, rechecked after the chain):
  `i7trial` e9c3260fdd5714388564f02a6f13d5bce8c6f8c79a3b2bf54bd2d445f7ca496f,
  `xcampaign` fc185c04dd292cfc31ddadd031f795cbf62c3428581ffb0af21e76b3810a5198.

An earlier experiment the same morning came up on `apt047.apt.emulab.net`, a c6220 (APT cluster, two
sockets, SATA disks). Its hardware was read over SSH and the node was rejected before any checkout or
setup. Nothing was run on it.

## Setup

`setup_node.sh --data-dir /mydata/i7 --install-go --tune`: 06:40:28 to 06:41:28. NVMe and CPU checks
passed; `go test -race -count=1 ./...` passed in all 12 packages; block and O_DIRECT smoke trials passed.
No calibration was run, as the protocol specifies.

## Dry runs and approvals

Both dry runs (06:41:48) planned the expected trial counts, with the plan hashes pinned in
Section 9 of the preregistration and runner_sha256
`e9c3260fdd5714388564f02a6f13d5bce8c6f8c79a3b2bf54bd2d445f7ca496f`:

| Design | Campaign | Trials | Driver ETA | plan_sha256 |
|---|---|---|---|---|
| clident | X-clident-v1 | 360 | 2 h 39 min | 638c57b28a4c576daccd805c31859dcce1b0f8cf46edd399bbc74f458f1e2dd4 |
| clmemhold | X-clmemhold-v1 | 200 | 1 h 54 min | 047377b7936a9af33aa454c191fea53c2b0050f06fd83ba0180974a77c18dbc4 |

The author was shown both campaign ids, trial counts, ETAs, all hashes and `git_head`, and chose the
answer "Approve X-clident-v1 and X-clmemhold-v1", quoted in both approval files (node tarball,
`approvals/`).

## Campaigns

One chain in the frozen order, the second campaign starting only after the first had finished with
nothing remaining (`chain.out` in the node tarball):

| Campaign | First trial start | Last trial end | Success | Failed | Retries |
|---|---|---|---|---|---|
| H X-clident-v1 | 06:44:23 | 09:40:06 | 360 | 0 | 0 |
| F X-clmemhold-v1 | 09:40:28 | 11:27:41 | 200 | 0 | 0 |

No stop, failure, retry or resume. Results were packed from 11:30:54, after the chain had exited (11:28:12).

## Other activity on the node during the campaigns

Only short SSH status checks, at most about every 10 minutes (`kill -0`, `chain.out`, the counts in
`progress.json`, the last line of `driver.log` once at the start, `df`). Nothing was copied off the node
and nothing else was run until the chain had finished.

## Files here

- `campaigns/`: the clmemhold tarball as written by `collect.sh`, and clident rebuilt without its 360
  phase traces (`trials/*_phases.csv.gz`, about 6 GB). Names are `<campaign id>_<collect.sh name>`.
- `SHA256SUMS/`: both `.SHA256SUMS` files from collection (one line per file; clident's still lists the
  traces) and `node_side_tarballs.sha256`, the hash of each tarball as it was on the node, including
  clident's full tarball.
- `node/node_node0.tar.gz`: `_node/hw`, `platform.json`, `selftest.json`, `test_race.log`, `approvals/`,
  `chain.out`.

Checked on the laptop against the node's hash lists: all 609 files of clmemhold and all 1,089
non-trace files of clident match.

Unpack and verify:

```bash
cd research/experiments/phase_i7/X_CLOUDLAB2 && mkdir -p unpacked
for t in campaigns/*.tar.gz; do tar -xzf "$t" -C unpacked; done
(cd unpacked/clmemhold && sha256sum -c --quiet ../../SHA256SUMS/clmemhold_*.SHA256SUMS)
(cd unpacked/clident && grep -v '_phases.csv.gz$' ../../SHA256SUMS/clident_*.SHA256SUMS | sha256sum -c --quiet)
```

Anything in the clident analysis that reads the phase traces needs the full tarball, which is not in the
repository.

## Protocol

No code, script, design or analysis was changed, and no departure from the runbook arose on the node.
