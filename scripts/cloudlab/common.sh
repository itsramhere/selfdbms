#!/usr/bin/env bash
# Shared helpers for the CloudLab scripts. Sourced, never executed.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

log() { printf '[%s] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2; }
die() { log "ERROR: $*"; exit 1; }

need() {
	local c
	for c in "$@"; do
		command -v "$c" >/dev/null 2>&1 || die "required command not found: $c"
	done
}

# fs_of PATH prints "FSTYPE SOURCE" for the mount that holds PATH.
fs_of() {
	findmnt --noheadings --output FSTYPE,SOURCE --target "$1" | head -n1
}

# check_scratch PATH refuses filesystems that would not measure the disk.
check_scratch() {
	local fstype source
	read -r fstype source < <(fs_of "$1")
	case "$fstype" in
	tmpfs | ramfs | overlay | squashfs | nfs | nfs4 | fuse.*)
		die "scratch $1 is on $fstype ($source); point --data-dir at a local disk filesystem"
		;;
	"") die "cannot identify the filesystem of $1" ;;
	esac
	printf '%s %s\n' "$fstype" "$source"
}

# backing_disk SOURCE prints the whole-disk name behind a partition or LV.
backing_disk() {
	local dev="$1" parent
	parent="$(lsblk -no PKNAME "$dev" 2>/dev/null | tail -n1)"
	while [ -n "$parent" ]; do
		dev="/dev/$parent"
		parent="$(lsblk -no PKNAME "$dev" 2>/dev/null | tail -n1)"
	done
	printf '%s\n' "$dev"
}

go_wanted() { awk '$1 == "go" { print $2; exit }' "$REPO_ROOT/go.mod"; }
