#!/usr/bin/env bash
# Run an xcampaign design on this node, detached and resumable.
#
#   run_campaign.sh --design D --out DIR --data-dir DIR --bin DIR
#                   [--approve FILE] [--master-seed N] [--trial-timeout 120s]
#                   [--allow-dirty]
#
# Without --approve it runs xcampaign -dry-run, which writes the immutable plan
# and platform preflight, and prints the runner and plan hashes. Review the
# plan, then write the approval JSON yourself (see the xcampaign README) and
# rerun with --approve. This script never writes or edits an approval.
#
# With --approve it starts xcampaign under setsid/nohup, so an SSH drop does not
# stop it; the PID is in DIR/driver.pid and output in DIR/driver.log. Rerunning
# the same command resumes from the ledger. Run collect.sh at any time to pull a
# hashed snapshot of the results.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

DESIGN="" OUT="" DATA_DIR="" BIN="" APPROVE="" MASTER="" TIMEOUT=120s DIRTY=0
while [ $# -gt 0 ]; do
	case "$1" in
	--design) DESIGN="$2"; shift 2 ;;
	--out) OUT="$2"; shift 2 ;;
	--data-dir) DATA_DIR="$2"; shift 2 ;;
	--bin) BIN="$2"; shift 2 ;;
	--approve) APPROVE="$2"; shift 2 ;;
	--master-seed) MASTER="$2"; shift 2 ;;
	--trial-timeout) TIMEOUT="$2"; shift 2 ;;
	--allow-dirty) DIRTY=1; shift ;; # recorded by xcampaign; not for real campaigns
	-h | --help) sed -n '2,16p' "$0"; exit 0 ;;
	*) die "unknown argument $1" ;;
	esac
done
[ -n "$DESIGN" ] && [ -n "$OUT" ] && [ -n "$DATA_DIR" ] && [ -n "$BIN" ] || die "--design, --out, --data-dir and --bin are required"
[ -x "$BIN/xcampaign" ] && [ -x "$BIN/i7trial" ] || die "--bin must hold xcampaign and i7trial (from setup_node.sh)"
mkdir -p "$DATA_DIR"
check_scratch "$DATA_DIR" >/dev/null
(cd "$BIN" && sha256sum --quiet -c SHA256SUMS) || die "binaries in $BIN changed since setup_node.sh"

args=(-design "$DESIGN" -runner "$BIN/i7trial" -out "$OUT" -data "$DATA_DIR" -trial-timeout "$TIMEOUT")
[ -z "$MASTER" ] || args+=(-master-seed "$MASTER")
[ "$DIRTY" -eq 0 ] || args+=(-allow-dirty)
cd "$REPO_ROOT"

if [ -z "$APPROVE" ]; then
	# xcampaign requires an empty -out, so its output is kept until it returns.
	dry="$("$BIN/xcampaign" "${args[@]}" -dry-run)" || die "dry run failed"
	printf '%s\n' "$dry" | tee "$OUT/dry_run.txt"
	log "dry run done. Review $OUT/plan.json, write an approval naming the hashes above, then rerun with --approve FILE"
	exit 0
fi
[ -s "$APPROVE" ] || die "approval file $APPROVE is missing or empty"
if [ -s "$OUT/driver.pid" ] && kill -0 "$(cat "$OUT/driver.pid")" 2>/dev/null; then
	die "a driver is already running (pid $(cat "$OUT/driver.pid"))"
fi
cp "$APPROVE" "$OUT/approval_used.json"
setsid nohup "$BIN/xcampaign" "${args[@]}" -approve "$APPROVE" >>"$OUT/driver.log" 2>&1 </dev/null &
echo $! >"$OUT/driver.pid"
log "started xcampaign $DESIGN (pid $!); follow with: tail -f $OUT/driver.log"
