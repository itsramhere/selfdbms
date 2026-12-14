# CloudLab handoff, session 2: campaigns H and F

Runbook for the Claude Code session on the author's laptop. It runs campaigns H (X-clident-v1) and F
(X-clmemhold-v1) of `research/experiments/phase_i7/X_CLOUDLAB2_PREREGISTRATION.md` (FROZEN) on a
fresh CloudLab node. Session 1's runbook, `HANDOFF.md`, still describes setup in more detail; where
this file says "as in HANDOFF.md step N", follow that step exactly.

Branch: `research/x-cloudlab-4p3vrk`. Push only there. No pull request.

## 0. Rules

All of HANDOFF.md step 0, plus:

- Nothing is copied off the node, and no other job runs on it, while a campaign is running (session
  1 had to log deviation D3 for one copy). Copy only after the chain has finished.
- There is no calibration in this session. Do not run `calibrate.sh`.
- Campaign order: H (`clident`) then F (`clmemhold`).

## 1. Reservation (the author)

The reservation for 2026-12-16 12:00 to 2026-12-17 04:00 (16 h) is enough: about 30 min setup, 4 h 30
min of campaigns, 30 min collection. The author confirmed the reservation is a c6620 (Utah), the type
the preregistration names, so no deviation arises from the node type. If the node that boots is
anything else, stop and tell the author before setup.

## 2. Laptop

```bash
cd selfdbms
git fetch origin research/x-cloudlab-4p3vrk
git checkout research/x-cloudlab-4p3vrk && git pull --ff-only
git log -1 --format=%H      # must contain X_CLOUDLAB2_PREREGISTRATION.md
ssh USER@HOST 'hostname; uptime'
```

## 3. Node: checkout, hardware, scratch disk

As in HANDOFF.md step 3 (clone this branch fresh; record `git log -1 --format=%H` as git_head; show
`lscpu` and `lsblk`; ask the author before formatting any disk). Report the node type, CPU model,
sockets, CPUs and the NVMe model.

## 4. Node: setup

As in HANDOFF.md step 4:

```bash
cd ~/selfdbms
scripts/cloudlab/setup_node.sh --data-dir SCRATCH --install-go --tune
git status --porcelain     # must print nothing
```

## 5. Node: dry runs and approvals

```bash
cd ~/selfdbms
for d in clident clmemhold; do
  scripts/cloudlab/run_campaign.sh --design $d --out ~/runs/$d --data-dir SCRATCH/$d --bin _node/bin
done
grep -H -E 'runner_sha256|plan_sha256|Total' ~/runs/*/dry_run.txt
```

Expected: clident 360 trials, plan_sha256
`638c57b28a4c576daccd805c31859dcce1b0f8cf46edd399bbc74f458f1e2dd4`; clmemhold 200 trials, plan_sha256
`047377b7936a9af33aa454c191fea53c2b0050f06fd83ba0180974a77c18dbc4`. A different plan hash means the
checkout is not the frozen one: stop and report.

Show the author, per campaign: campaign id, trial count, ETA, both hashes and git_head. Ask for
approval by campaign name. For each approved campaign write `~/approvals/<design>.json` as in
HANDOFF.md step 6, with campaign ids `X-clident-v1` (clident) and `X-clmemhold-v1` (clmemhold).

## 6. Node: run (about 4 h 30 min)

```bash
cd ~/selfdbms
DESIGNS="clident clmemhold"
nohup bash -c 'for d in '"$DESIGNS"'; do
  scripts/cloudlab/run_campaign.sh --design $d --out ~/runs/$d --data-dir SCRATCH/$d --bin _node/bin --approve ~/approvals/$d.json || exit 1
  sleep 5; while kill -0 "$(cat ~/runs/$d/driver.pid)" 2>/dev/null; do sleep 60; done
  python3 -c "import json,sys; p=json.load(open(sys.argv[1])); sys.exit(p[\"remaining\"]!=0)" ~/runs/$d/progress.json || { echo "$d incomplete"; exit 1; }
  echo "$d done $(date -u)"
done' > ~/chain.out 2>&1 &
```

Monitoring and stops: as in HANDOFF.md step 7. Status checks over SSH are fine; do not read trial
outcomes and do not copy anything until `chain.out` shows both campaigns done.

## 7. Collect and hand back

On the node, after the chain has finished:

```bash
cd ~/selfdbms
for d in clident clmemhold; do [ -d ~/runs/$d ] && scripts/cloudlab/collect.sh ~/runs/$d ~/collected; done
tar -czf ~/collected/node_$(hostname -s).tar.gz _node/hw _node/platform.json _node/selftest.json _node/test_race.log \
  -C ~ approvals chain.out
```

H traces every trial: its tarball holds 360 phase traces, several GB. Copy everything to the laptop
(`scp 'USER@HOST:collected/*' ~/cloudlab2_collected/`), then into the repository under
`research/experiments/phase_i7/X_CLOUDLAB2/`:

- `campaigns/`: the clmemhold tarball unchanged; the clident tarball rebuilt **without**
  `trials/*_phases.csv.gz` (as done for B in session 1), named with `_notraces`.
- `SHA256SUMS/`: every `.SHA256SUMS` from collection, plus `node_side_tarballs.sha256` (the
  `sha256sum` of each tarball as it was on the node).
- `node/`: the node tarball.
- `NODE_LOG.md`: as in session 1 (node, hardware, git_head, binaries, dry-run table, approvals with
  the author's words, campaign start and end times, any stop or retry, and any other activity on the
  node during the campaigns).

Commit and push on `research/x-cloudlab-4p3vrk`. Ask the author before uploading the full clident
tarball (with traces) anywhere; if they agree, attach it to a GitHub release on this repository so the
cloud session can verify and analyse the traces. Then tell the author the push is done.

## 8. Times

| Step | Time |
|---|---|
| Setup, race suite, build | about 15 min |
| H clident | about 2 h 40 min |
| F clmemhold | about 1 h 50 min |
| Collection and copy | about 30 min |
