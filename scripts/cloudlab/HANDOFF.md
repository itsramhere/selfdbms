# CloudLab handoff: runbook for the laptop session

This file is the complete instruction set for a Claude Code session running on
the author's laptop. That session reaches the CloudLab node over SSH and runs
campaigns B, A, D, E and C of `research/experiments/phase_i7/X_CLOUDLAB_PREREGISTRATION.md`
(FROZEN). The cloud session that wrote this file cannot reach the node; it picks
up the results from this branch and analyses them.

Branch: `research/x-cloudlab-4p3vrk`. Push only there. No pull request.

## 0. Rules for the session running this

- The preregistration is frozen. Do not edit any code, design table, script or
  analysis. If something on the node forces a departure from this runbook, stop,
  tell the author, and record it as the next entry (D3, D4, ...) in Section 11 of
  the preregistration before any data from the affected campaign is analysed.
- An approval file is written only after the author approves that campaign in
  chat, by name. The approval quotes their words. Scripts never write approvals.
- Never use `--allow-dirty` for a real campaign. Never commit, pull or edit
  anything in the node's checkout once setup has run: the binaries and
  `git_head` are bound into every approval.
- Calibration output may be read only for the feasibility numbers in
  `feasibility.json` (CPUs, hold share, flushes). Do not look at read ratios or
  q errors in calibration, and do not run any campaign analysis until a
  campaign has finished.
- Do not format a disk without the author's confirmation in chat (step 3).
- Campaigns run one at a time, nothing else running on the node, in the order
  B, A, D, E, C.
- No emojis in anything committed.

## 1. One-time setup (the author)

1. Add the laptop's SSH public key to the CloudLab account (account menu, Manage
   SSH Keys). If none exists: `ssh-keygen -t ed25519`, then paste the `.pub`.
2. Reserve one **c6620** at Utah for **24 hours** (single node; any Ubuntu
   22.04 or 24.04 profile, for example the default single-PC profile). Reason
   for the type: deviation D2 in the preregistration.
3. When the experiment is ready, copy the SSH command from the experiment's List
   View (it looks like `ssh USER@HOST.utah.cloudlab.us`) and give it to the
   laptop session.

## 2. Laptop

```bash
cd selfdbms                       # the author's local clone
git fetch origin research/x-cloudlab-4p3vrk
git checkout research/x-cloudlab-4p3vrk && git pull --ff-only
ssh USER@HOST 'hostname; uptime'  # must succeed before going on
```

Run every node command below through `ssh USER@HOST '...'` (or an interactive
SSH session). Long steps run under `nohup` or `run_campaign.sh`, so an SSH drop
does not stop them.

## 3. Node: checkout, hardware check, scratch disk

```bash
git clone -b research/x-cloudlab-4p3vrk https://github.com/itsramhere/selfdbms.git ~/selfdbms
cd ~/selfdbms && git log -1 --format=%H     # record this; it is git_head for every approval
lscpu | grep -E '^(Model name|Socket\(s\)|CPU\(s\)|Thread)'
lsblk -d -o NAME,TRAN,ROTA,MODEL,SIZE
lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINT
```

Check and report to the author:

- `Socket(s): 1` and `CPU(s)` at least 16. Two sockets is not fatal (the rules
  only need 16 CPUs) but contradicts the reason in D2: tell the author before
  going on.
- A disk with `TRAN nvme` that is local.

Choose the scratch filesystem:

- **An NVMe disk with no partitions and no mount point** (the usual case for a
  second disk): show the `lsblk` output to the author and ask before formatting.
  After a yes:
  ```bash
  sudo mkfs.ext4 -F /dev/nvmeXn1          # the unused disk only, never the root disk
  sudo mkdir -p /mydata && sudo mount /dev/nvmeXn1 /mydata && sudo chown "$USER" /mydata
  ```
- **Root filesystem already on NVMe and no other disk:** use a directory on it,
  e.g. `/var/tmp/i7` (needs at least 10 GB free: `df -h /var/tmp`).
- **No NVMe at all:** stop. Release the node; the author reserves another type
  that has local NVMe and at least 16 CPUs, and this is logged as a deviation.

Below, `SCRATCH` is `/mydata/i7` or the directory chosen.

## 4. Node: setup (about 15 minutes)

```bash
cd ~/selfdbms
scripts/cloudlab/setup_node.sh --data-dir SCRATCH --install-go --tune
git status --porcelain     # must print nothing
```

It stops by itself if the scratch disk is not NVMe or there are fewer than 16
CPUs, and if `go test -race ./...` fails. Any stop: report it, do not work around it.

## 5. Node: calibration (about 25 minutes)

Both grids write to the same directory so `feasibility.json` covers both.

```bash
cd ~/selfdbms
nohup bash -c 'scripts/cloudlab/calibrate.sh --bin _node/bin --data-dir SCRATCH/cal --out _node/calibration &&
  scripts/cloudlab/calibrate.sh --bin _node/bin --data-dir SCRATCH/cal --out _node/calibration --paced "183 366 549 732" --arms AMIN' \
  > ~/calibration.out 2>&1 &
# finished when ~/calibration.out ends with the second "summary:" line
cat _node/calibration/feasibility.json
```

Apply the frozen rules (preregistration Section 9) mechanically:

- `d_cpus.ok` false: stop; the node is not used for any campaign.
- `c_hold_share.run_c` false: campaign C is **not run**; it is reported as not
  run with the measured spread. Do not seek another node for C.
- `memtable_w8` is reported only; it decides nothing.

Tell the author the three values.

## 6. Node: dry runs and approvals

Dry-run every campaign that will run (C only if `run_c` is true). Dry runs
launch no trials.

```bash
cd ~/selfdbms
for d in cltrace clcoupling clwriters clnvme memtable; do
  scripts/cloudlab/run_campaign.sh --design $d --out ~/runs/$d --data-dir SCRATCH/$d --bin _node/bin
done
grep -H -E 'runner_sha256|plan_sha256' ~/runs/*/dry_run.txt
```

Expected trial counts: cltrace 360, clcoupling 320, clwriters 160, clnvme 80,
memtable 160. If a dry run fails, report it.

Show the author, per campaign: campaign id, trial count, ETA, the two hashes,
and git_head. Ask for approval by campaign name. The author may approve all at
once. For each approved campaign write `~/approvals/<design>.json`:

```json
{"campaign_id": "X-cltrace-v1", "approved": true,
 "runner_sha256": "<from dry_run.txt>", "plan_sha256": "<from dry_run.txt>",
 "approved_by": "Author in chat, <date>: '<their exact words>'",
 "git_head": "<git log -1 --format=%H>", "host_power": "see platform.json"}
```

Campaign ids: cltrace `X-cltrace-v1`, clcoupling `X-clcoupling-v1`, clwriters
`X-clwriters-v1`, clnvme `X-clnvme-v1`, memtable `X-memtable-v1`.

## 7. Node: run (about 9 hours with C, 7 h 40 min without)

Once every campaign to be run is approved, start the chain. Each campaign starts
only after the previous one has finished with nothing remaining; otherwise the
chain stops.

```bash
cd ~/selfdbms
DESIGNS="cltrace clcoupling clwriters clnvme memtable"   # drop memtable if run_c is false
nohup bash -c 'for d in '"$DESIGNS"'; do
  scripts/cloudlab/run_campaign.sh --design $d --out ~/runs/$d --data-dir SCRATCH/$d --bin _node/bin --approve ~/approvals/$d.json || exit 1
  sleep 5; while kill -0 "$(cat ~/runs/$d/driver.pid)" 2>/dev/null; do sleep 60; done
  python3 -c "import json,sys; p=json.load(open(sys.argv[1])); sys.exit(p[\"remaining\"]!=0)" ~/runs/$d/progress.json || { echo "$d incomplete"; exit 1; }
  echo "$d done $(date -u)"
done' > ~/chain.out 2>&1 &
```

Monitoring: `cat ~/chain.out`, `cat ~/runs/<design>/progress.json`,
`tail ~/runs/<design>/driver.log`. Check every hour or so; do not read trial
outcomes. If the chain stops, show the author `chain.out`, `progress.json` and
the end of `driver.log`. Rerunning the same `run_campaign.sh --approve` command
resumes from the ledger.

If the reservation is running short, ask the author to extend it in the
CloudLab portal. Before it ends, always collect (step 8), even mid-campaign.

## 8. Collect and hand back

On the node, for each finished campaign and for calibration:

```bash
cd ~/selfdbms
for d in cltrace clcoupling clwriters clnvme memtable; do [ -d ~/runs/$d ] && scripts/cloudlab/collect.sh ~/runs/$d ~/collected; done
tar -czf ~/collected/node_$(hostname -s).tar.gz _node/hw _node/calibration _node/platform.json _node/selftest.json _node/test_race.log \
  -C ~ approvals chain.out calibration.out
```

On the laptop:

```bash
mkdir -p ~/cloudlab_collected && scp 'USER@HOST:collected/*' ~/cloudlab_collected/
```

Into the repository, under `research/experiments/phase_i7/X_CLOUDLAB/`:

- `node/`: the contents of `node_<host>.tar.gz`.
- `<campaign id>/`: each campaign tarball extracted, **without** `trials/*.gz`
  (B's traces, about 1 GB). Everything else is a few MB per campaign. Trial and
  driver logs match `*.log` in `.gitignore`: add them with `git add -f`.
- `SHA256SUMS/`: every `.SHA256SUMS` file from collection.
- `NODE_LOG.md`: node hostname, type, CPU and disk lines from step 3, git_head,
  the feasibility values, which campaigns ran, start and end times, any stop or
  retry, and anything the author said that affects the protocol.

Commit on `research/x-cloudlab-4p3vrk` and push:

```bash
git add research/experiments/phase_i7/X_CLOUDLAB
find research/experiments/phase_i7/X_CLOUDLAB -name '*.log' -exec git add -f {} +
git commit -m "data(cloudlab): campaign results from <host>"
git push -u origin research/x-cloudlab-4p3vrk
```

The full tarballs, traces included, stay in `~/cloudlab_collected`. The
repository is public; ask the author before uploading the tarballs anywhere. If
they agree, attach them to a draft GitHub release on this repository, which the
cloud session can download:

```bash
gh release create x-cloudlab-data --draft --target research/x-cloudlab-4p3vrk --title "X CloudLab raw data" --notes "Collected campaign tarballs and SHA256SUMS" ~/cloudlab_collected/*
```

Then tell the author the push is done. The cloud session verifies the hashes
and runs the frozen analysis.

## 9. Times

| Step | Time |
|---|---|
| Setup, race suite, build | about 15 min |
| Calibration, both grids | about 25 min |
| B cltrace | 2 h 39 min |
| A clcoupling | 2 h 53 min |
| D clwriters | 1 h 27 min |
| E clnvme | 43 min |
| C memtable (only if `run_c`) | 1 h 27 min |
| Collection | about 15 min |
