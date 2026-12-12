#!/usr/bin/env bash
# Node calibration with adhoc trials. These are exploratory: their envelopes use
# the i7.adhoc.v1 schema, so no campaign ledger or analysis accepts them.
#
#   calibrate.sh --bin DIR --data-dir DIR [--out DIR] [--seed N] [--repeats N]
#                [--arms "A AMIN"] [--writers "1 2 4 8"] [--k "1 2"]
#                [--delays "0 20us 200us"] [--duration-ms N] [--warmup-ms N]
#                [--paced "183 366 549 732"]
#
# --paced switches to the Campaign C viability grid: one paced writer at each
# rate, 16 closed readers, zero delay, shadow-domain (disjoint) keys, arms from
# --arms. summary_cells.csv then reports the writer's hold share (mean commit
# lock hold x commits per second). X-memtable-v1's slope test needs hold share to
# vary materially across the rates; if it stays near zero on this disk, C is not
# informative here.
#
# Every grid point runs --repeats times with disjoint write keys and phase
# stats, in an order shuffled by --seed (deterministic, and not confounded with
# drift). summary.csv has one row per run and summary_cells.csv the cell means:
# saturated write rate, read rate, q and measured k, plus flushes in the window.
# feasibility.json applies the preregistered rules: CPUs for D, hold-share
# spread for C, and the flush count at 8 writers (reported only).
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

BIN="" DATA_DIR="" OUT="" SEED=20261212 REPEATS=2
ARMS="A AMIN" WRITERS="1 2 4 8" KS="1 2" DELAYS="0 20us 200us"
DURATION_MS=10000 WARMUP_MS=2000 READERS=4 PACED=""
while [ $# -gt 0 ]; do
	case "$1" in
	--bin) BIN="$2"; shift 2 ;;
	--data-dir) DATA_DIR="$2"; shift 2 ;;
	--out) OUT="$2"; shift 2 ;;
	--seed) SEED="$2"; shift 2 ;;
	--repeats) REPEATS="$2"; shift 2 ;;
	--arms) ARMS="$2"; shift 2 ;;
	--writers) WRITERS="$2"; shift 2 ;;
	--k) KS="$2"; shift 2 ;;
	--delays) DELAYS="$2"; shift 2 ;;
	--readers) READERS="$2"; shift 2 ;;
	--paced) PACED="$2"; shift 2 ;;
	--duration-ms) DURATION_MS="$2"; shift 2 ;;
	--warmup-ms) WARMUP_MS="$2"; shift 2 ;;
	-h | --help) sed -n '2,13p' "$0"; exit 0 ;;
	*) die "unknown argument $1" ;;
	esac
done
[ -n "$BIN" ] && [ -x "$BIN/i7trial" ] || die "--bin must hold i7trial (from setup_node.sh)"
[ -n "$DATA_DIR" ] || die "--data-dir is required"
need python3
mkdir -p "$DATA_DIR"
check_scratch "$DATA_DIR" >/dev/null
OUT="${OUT:-$REPO_ROOT/_node/calibration_$(date -u +%Y%m%dT%H%M%SZ)}"
mkdir -p "$OUT/runs"
PLATFORM="$(dirname "$BIN")/platform.json"
GIT_REV="$(git -C "$REPO_ROOT" rev-parse HEAD)"

# The run list is written before any trial so an interrupted calibration can be
# compared with what was planned.
if [ -n "$PACED" ]; then WRITERS="1" KS="2" DELAYS="0" READERS=16; fi
SEED="$SEED" REPEATS="$REPEATS" ARMS="$ARMS" WRITERS="$WRITERS" KS="$KS" DELAYS="$DELAYS" PACED="$PACED" python3 - >"$OUT/runlist.tsv" <<'PY'
import itertools, os, random
e = os.environ
# In paced mode the "delay" column carries the paced write rate.
levels = ['p' + r for r in e['PACED'].split()] if e['PACED'] else e['DELAYS'].split()
grid = list(itertools.product(e['ARMS'].split(), e['WRITERS'].split(), e['KS'].split(), levels, range(int(e['REPEATS']))))
random.Random(int(e['SEED'])).shuffle(grid)
for i, (arm, w, k, d, rep) in enumerate(grid):
    print(f'{i:04d}\t{arm}\t{w}\t{k}\t{d}\t{rep}')
PY
log "$(wc -l <"$OUT/runlist.tsv") calibration runs, ~$(( ($(wc -l <"$OUT/runlist.tsv") * (DURATION_MS + WARMUP_MS + 1500)) / 60000 )) min; output $OUT"

while IFS=$'\t' read -r idx arm w k d rep; do
	name="${idx}_${arm}_w${w}_k${k}_d${d}_r${rep}"
	[ -s "$OUT/runs/$name.json" ] && continue # resume
	inline=(); [ "$k" = 1 ] && inline=(-inline-flush-check)
	load=(-read-delay "$d")
	case "$d" in p*) load=(-paced-write-rate "${d#p}") ;; esac
	log "$name"
	"$BIN/i7trial" -adhoc -mode "$arm" -out "$OUT/runs/$name.json" -platform "$PLATFORM" -git-rev "$GIT_REV" \
		-data-dir "$DATA_DIR/cal_$name" -readers "$READERS" -writers "$w" -disjoint-write-keys -phase-stats \
		"${load[@]}" -seed "$((SEED + rep))" -duration-ms "$DURATION_MS" -warmup-ms "$WARMUP_MS" \
		"${inline[@]}" >>"$OUT/calibrate.log" 2>&1 || log "run $name failed; see its envelope"
done <"$OUT/runlist.tsv"

python3 "$(dirname "${BASH_SOURCE[0]}")/summarize_calibration.py" "$OUT"
log "summary: $OUT/summary.csv and $OUT/summary_cells.csv"
