#!/usr/bin/env bash
# Prepare and verify a bare-metal Linux node for X trials.
#
#   setup_node.sh --data-dir /mnt/nvme/i7 [--out DIR] [--tune] [--install-go]
#                 [--skip-tests]
#
# It records the hardware, checks that the scratch directory is on a local
# NVMe disk and that the node has at least 16 logical CPUs, runs the race suite, builds the binaries, writes platform.json in the
# PlatformManifest schema and smoke-tests block and O_DIRECT reads. It never
# formats or mounts a disk and never writes an approval file.
#
# --tune sets the CPU frequency governor to performance (root). The state before
# and after is recorded either way; without --tune nothing is changed.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

DATA_DIR="" OUT="" TUNE=0 INSTALL_GO=0 SKIP_TESTS=0
while [ $# -gt 0 ]; do
	case "$1" in
	--data-dir) DATA_DIR="$2"; shift 2 ;;
	--out) OUT="$2"; shift 2 ;;
	--tune) TUNE=1; shift ;;
	--install-go) INSTALL_GO=1; shift ;;
	--skip-tests) SKIP_TESTS=1; shift ;;
	-h | --help) sed -n '2,14p' "$0"; exit 0 ;;
	*) die "unknown argument $1" ;;
	esac
done
[ -n "$DATA_DIR" ] || die "--data-dir is required"
OUT="${OUT:-$REPO_ROOT/_node}"
[ "$(uname -s)" = Linux ] || die "Linux only"
need findmnt lsblk awk sha256sum python3 git

mkdir -p "$OUT/hw" "$OUT/bin" "$DATA_DIR"
DATA_DIR="$(cd "$DATA_DIR" && pwd)"

# ---- Go toolchain ----
want="$(go_wanted)"
have="$(go env GOVERSION 2>/dev/null || true)"
if [ "$have" != "go$want" ]; then
	if [ "$INSTALL_GO" -ne 1 ]; then
		die "need go$want, found '${have:-none}'; rerun with --install-go"
	fi
	need curl tar sudo
	arch="$(uname -m)"; case "$arch" in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; esac
	log "installing go$want to /usr/local/go"
	curl -fsSL "https://go.dev/dl/go$want.linux-$arch.tar.gz" -o "$OUT/go.tgz"
	sudo rm -rf /usr/local/go && sudo tar -C /usr/local -xzf "$OUT/go.tgz" && rm -f "$OUT/go.tgz"
	export PATH="/usr/local/go/bin:$PATH"
	[ "$(go env GOVERSION)" = "go$want" ] || die "go install failed"
fi

# ---- scratch disk ----
read -r FSTYPE SOURCE < <(check_scratch "$DATA_DIR")
DISK="$(backing_disk "$SOURCE")"
disk_field() { lsblk -dno "$1" "$DISK" 2>/dev/null | head -n1 | sed 's/^ *//; s/ *$//; s/ /_/g'; }
DISK_MODEL="$(disk_field MODEL)"; DISK_MODEL="${DISK_MODEL:-unknown}"
DISK_ROTA="$(disk_field ROTA)"; DISK_ROTA="${DISK_ROTA:-unknown}"
DISK_TRAN="$(disk_field TRAN)"; DISK_TRAN="${DISK_TRAN:-unknown}"
log "scratch $DATA_DIR: $FSTYPE on $SOURCE (disk $DISK, model $DISK_MODEL, rotational=$DISK_ROTA, transport=$DISK_TRAN)"
[ "$DISK_ROTA" != 1 ] || log "WARNING: scratch disk is rotational"
# Preregistration section 8: local NVMe scratch, and section 9: at least 16 CPUs.
case "$DISK_TRAN:$(basename "$DISK")" in
nvme:* | *:nvme*) ;;
*) die "scratch disk $DISK is not NVMe (transport $DISK_TRAN); the frozen protocol needs local NVMe scratch" ;;
esac
[ "$(nproc)" -ge 16 ] || die "$(nproc) logical CPUs; the frozen protocol needs at least 16"

# ---- hardware record ----
cpu_state() {
	local tag="$1"
	{
		echo "governor: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || echo unavailable)"
		echo "smt_active: $(cat /sys/devices/system/cpu/smt/active 2>/dev/null || echo unavailable)"
		echo "no_turbo: $(cat /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null || echo unavailable)"
		echo "boost: $(cat /sys/devices/system/cpu/cpufreq/boost 2>/dev/null || echo unavailable)"
		echo "thp: $(cat /sys/kernel/mm/transparent_hugepage/enabled 2>/dev/null || echo unavailable)"
	} >"$OUT/hw/cpu_state_$tag.txt"
}
cpu_state before
uname -a >"$OUT/hw/uname.txt"
cat /proc/cmdline >"$OUT/hw/cmdline.txt"
lscpu >"$OUT/hw/lscpu.txt"
lsblk -J -o NAME,MODEL,SIZE,ROTA,TRAN,TYPE,MOUNTPOINT >"$OUT/hw/lsblk.json"
findmnt -J --target "$DATA_DIR" -o TARGET,SOURCE,FSTYPE,OPTIONS >"$OUT/hw/scratch_mount.json"
free -b >"$OUT/hw/free.txt"
command -v numactl >/dev/null && numactl -H >"$OUT/hw/numa.txt" || true
command -v nvme >/dev/null && sudo -n nvme list >"$OUT/hw/nvme.txt" 2>/dev/null || true
cat /etc/os-release >"$OUT/hw/os-release.txt" 2>/dev/null || true

if [ "$TUNE" -eq 1 ]; then
	log "setting governor to performance"
	for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
		[ -e "$g" ] && echo performance | sudo tee "$g" >/dev/null
	done
fi
cpu_state after

# ---- race suite ----
cd "$REPO_ROOT"
if [ "$SKIP_TESTS" -ne 1 ]; then
	log "running go test -race ./... (log: $OUT/test_race.log)"
	if ! go test -race -count=1 ./... >"$OUT/test_race.log" 2>&1; then
		grep -E '^(--- FAIL|FAIL)' "$OUT/test_race.log" >&2 || true
		die "race suite failed; see $OUT/test_race.log"
	fi
fi

# ---- binaries ----
GIT_REV="$(git rev-parse HEAD)"
DIRTY=false; [ -z "$(git status --porcelain)" ] || DIRTY=true
go build -trimpath -o "$OUT/bin/i7trial" ./research/experiments/phase_i7/cmd/i7trial
go build -trimpath -o "$OUT/bin/xcampaign" ./research/experiments/phase_i7/cmd/xcampaign
(cd "$OUT/bin" && sha256sum i7trial xcampaign >SHA256SUMS)
"$OUT/bin/i7trial" -selftest >"$OUT/selftest.json"

# ---- platform manifest ----
FSTYPE="$FSTYPE" SOURCE="$SOURCE" DISK_MODEL="$DISK_MODEL" DISK_TRAN="$DISK_TRAN" DISK_ROTA="$DISK_ROTA" \
GIT_REV="$GIT_REV" DIRTY="$DIRTY" DATA_DIR="$DATA_DIR" OUT="$OUT" python3 - <<'PY'
import json, os, re, subprocess
e = os.environ
lscpu = dict(l.split(':', 1) for l in open(f"{e['OUT']}/hw/lscpu.txt") if ':' in l)
lscpu = {k.strip(): v.strip() for k, v in lscpu.items()}
mem = {l.split(':')[0]: int(l.split()[1]) * 1024 for l in open('/proc/meminfo') if l.split()[2:3] == ['kB']}
st = os.statvfs(e['DATA_DIR'])
sockets, cores = int(lscpu.get('Socket(s)', 1)), int(lscpu.get('Core(s) per socket', 0))
gov = open(f"{e['OUT']}/hw/cpu_state_after.txt").read().split('\n')[0].split(': ')[1]
os_name = dict(l.strip().split('=', 1) for l in open('/etc/os-release') if '=' in l).get('PRETTY_NAME', '').strip('"')
manifest = dict(
    os='linux', os_version=subprocess.check_output(['uname', '-srv'], text=True).strip() + ' | ' + os_name,
    cpu_model=lscpu.get('Model name', 'unknown'), physical_cores=sockets * cores,
    logical_cores=int(lscpu.get('CPU(s)', 0)), total_ram_bytes=mem.get('MemTotal', 0),
    free_ram_bytes=mem.get('MemAvailable', 0), filesystem=e['FSTYPE'], disk_model=e['DISK_MODEL'],
    disk_bus_type=e['DISK_TRAN'], disk_media_type='HDD' if e['DISK_ROTA'] == '1' else 'SSD',
    volume_free_bytes=st.f_bavail * st.f_frsize, affinity_requested='', affinity_actual='',
    power_scheme='governor=' + gov, defender_realtime=None, go_version=subprocess.check_output(['go', 'env', 'GOVERSION'], text=True).strip(),
    git_revision=e['GIT_REV'], git_dirty=e['DIRTY'] == 'true', worktree_fingerprint='')
json.dump(manifest, open(f"{e['OUT']}/platform.json", 'w'), indent=2)
PY

# ---- smoke: block and direct reads on the scratch disk ----
for path in block direct; do
	extra=(); [ "$path" = direct ] && extra=(-direct-io)
	"$OUT/bin/i7trial" -adhoc -mode AMIN -out "$OUT/smoke_$path.json" -platform "$OUT/platform.json" \
		-git-rev "$GIT_REV" -data-dir "$DATA_DIR/smoke_$path" -duration-ms 1000 -warmup-ms 200 \
		-writers 2 -disjoint-write-keys -phase-stats "${extra[@]}" >&2 ||
		die "$path-read smoke trial failed; see $OUT/smoke_$path.json"
done

log "node ready: binaries in $OUT/bin, platform manifest $OUT/platform.json"
log "next: scripts/cloudlab/calibrate.sh --bin $OUT/bin --data-dir $DATA_DIR"
