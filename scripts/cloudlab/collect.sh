#!/usr/bin/env bash
# Pack a results directory into a hashed tarball, excluding scratch data.
#
#   collect.sh DIR [DEST]
#
# DEST defaults to DIR's parent. Safe to run while a campaign is still going:
# the ledger is append-only, so a snapshot holds a prefix of it.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
[ $# -ge 1 ] || die "usage: collect.sh DIR [DEST]"
SRC="$(cd "$1" && pwd)"
DEST="${2:-$(dirname "$SRC")}"
mkdir -p "$DEST"
name="$(basename "$SRC")_$(hostname -s)_$(date -u +%Y%m%dT%H%M%SZ)"
(cd "$SRC" && find . -type f -not -path './data/*' -not -name '*.tmp' -print0 | sort -z | xargs -0 sha256sum) >"$DEST/$name.SHA256SUMS"
tar -C "$(dirname "$SRC")" --exclude="$(basename "$SRC")/data" -czf "$DEST/$name.tar.gz" "$(basename "$SRC")"
log "wrote $DEST/$name.tar.gz ($(du -h "$DEST/$name.tar.gz" | cut -f1)) and $name.SHA256SUMS"
log "copy off the node with: scp <node>:$DEST/$name.* ."
