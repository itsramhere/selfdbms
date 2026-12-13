# CloudLab node scripts

Scripts for running X trials on a bare-metal Linux node. They wrap the existing
`i7trial` and `xcampaign` binaries and change none of their checks: campaign
execution still needs an approval bound to the runner and plan hashes, and the
scripts never write one.

| Script | Purpose |
|---|---|
| `setup_node.sh` | Record hardware, verify the scratch disk, run `go test -race ./...`, build and hash the binaries, write `platform.json`, smoke-test block and O_DIRECT reads |
| `calibrate.sh` | Adhoc trials over arms, writers, k and delay, in a seeded shuffled order; writes `summary.csv`, `summary_cells.csv` and `feasibility.json` (the preregistered CPU, hold-share and flush rules) |
| `run_campaign.sh` | `xcampaign` dry run, then (with `--approve`) a detached, resumable campaign |
| `collect.sh` | Hashed tarball of a results directory, excluding scratch data |
| `HANDOFF.md` | Step-by-step runbook for running all five campaigns on a node and handing results back |

## Order of use

```bash
# 1. Mount the node's local NVMe or SSD yourself; the scripts never format or mount.
sudo mkdir -p /mnt/nvme && sudo mount /dev/nvme0n1p1 /mnt/nvme && sudo chown "$USER" /mnt/nvme

# 2. Prepare. --install-go fetches the go.mod toolchain if missing; --tune sets
#    the performance governor (state before and after is recorded either way).
scripts/cloudlab/setup_node.sh --data-dir /mnt/nvme/i7 --install-go --tune

# 3. Calibrate. Defaults: A and AMIN, 1/2/4/8 writers, k=1 and 2, delays 0/20us/200us,
#    two repeats of 10 s windows (about 40 minutes).
scripts/cloudlab/calibrate.sh --bin _node/bin --data-dir /mnt/nvme/i7

# 4. Campaign: dry run, review plan.json, write the approval, then run.
scripts/cloudlab/run_campaign.sh --design lowdose --out ~/runs/lowdose --data-dir /mnt/nvme/i7/lowdose --bin _node/bin
scripts/cloudlab/run_campaign.sh --design lowdose --out ~/runs/lowdose --data-dir /mnt/nvme/i7/lowdose --bin _node/bin --approve approval.json

# 5. Snapshot results at any time, and before the node's reservation ends.
scripts/cloudlab/collect.sh ~/runs/lowdose ~/collected
```

Rerunning step 4 with the same arguments resumes from the ledger. Run the
campaign from a clean checkout; `--allow-dirty` exists for testing and is
recorded in `platform.json`.

## Checks and refusals

- The scratch directory must be on a local disk filesystem: tmpfs, ramfs,
  overlay, squashfs, NFS and FUSE are refused. The backing disk's model,
  transport and rotational flag are recorded; a rotational disk only warns
  (virtio disks report rotational).
- `run_campaign.sh` refuses binaries whose hashes differ from `setup_node.sh`'s
  `SHA256SUMS`, and refuses to start a second driver for the same output.
- Calibration envelopes use the `i7.adhoc.v1` schema, which no campaign ledger
  or analysis accepts.

## Recorded node state

`_node/hw/` holds `lscpu`, `lsblk`, the scratch mount, memory, NUMA, NVMe list,
kernel command line, and `cpu_state_before.txt` / `cpu_state_after.txt`
(governor, SMT, turbo or boost, transparent huge pages). Only the governor is
ever changed, and only with `--tune`. SMT and turbo are recorded, not changed.
