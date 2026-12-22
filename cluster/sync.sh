#!/usr/bin/env bash
# Copy finished shards from the Campus Cluster to the Mac as soon as their receipts appear.
#   bash cluster/sync.sh          # loop until no shard job is queued and every receipt is copied
#   bash cluster/sync.sh --once   # one pass
# A shard counts as copied only when its archive's SHA-256 matches the receipt. The receipt is written
# locally last, so a local receipt always means a verified copy. Job logs are mirrored too.
# Needs the SSH master to $HOST (ssh -O check icc); if it is down, run `ssh -fN icc` and the loop resumes.
# Settings (env, with defaults):
#   HOST=icc  CLUSTER_USER=ahk8  REMOTE=/scratch/$CLUSTER_USER/phylo-bench  JOB_NAME=phylo-bench
#   LOCAL=<parent of benchmarking/>/runs-cluster  INTERVAL=300 (seconds between passes)
# The D3 store syncs separately into its own private copy:
#   REMOTE=/scratch/ahk8/phylo-bench-d3 JOB_NAME=phylo-bench-d3 LOCAL=<parent>/runs-cluster-d3 bash cluster/sync.sh
set -euo pipefail
umask 077  # copies may hold D3 shard outputs
HOST=${HOST:-icc}
CLUSTER_USER=${CLUSTER_USER:-ahk8}
REMOTE=${REMOTE:-/scratch/$CLUSTER_USER/phylo-bench}
JOB_NAME=${JOB_NAME:-phylo-bench}
LOCAL=${LOCAL:-$(cd "$(dirname "$0")/../.." && pwd)/runs-cluster}
INTERVAL=${INTERVAL:-300}
mkdir -p "$LOCAL/shards" "$LOCAL/logs"

field() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$1" "$2"; }

sync_once() {
  local new=0 r base tmp archive want got
  for r in $(ssh -o BatchMode=yes "$HOST" "cd $REMOTE/shards && ls *.receipt.json 2>/dev/null || true"); do
    [ -s "$LOCAL/shards/$r" ] && continue
    base=${r%.receipt.json}
    tmp=$(mktemp)
    scp -q -o BatchMode=yes "$HOST:$REMOTE/shards/$r" "$tmp"
    archive=$(field "$tmp" archive); want=$(field "$tmp" sha256)
    rsync -a --partial "$HOST:$REMOTE/shards/$archive" "$HOST:$REMOTE/shards/$base.started" "$LOCAL/shards/"
    if ssh -o BatchMode=yes "$HOST" "test -d $REMOTE/shards/stats-$base"; then
      rsync -a "$HOST:$REMOTE/shards/stats-$base" "$LOCAL/shards/"
    fi
    got=$(shasum -a 256 "$LOCAL/shards/$archive" | cut -d' ' -f1)
    if [ "$got" = "$want" ]; then
      mv "$tmp" "$LOCAL/shards/$r"; chmod 600 "$LOCAL/shards/$r"
      echo "$(date '+%H:%M') copied $base (sha256 ok)"; new=$((new + 1))
    else
      rm -f "$tmp"; echo "$(date '+%H:%M') MISMATCH $archive: will retry" >&2
    fi
  done
  if ssh -o BatchMode=yes "$HOST" "test -d $REMOTE/logs"; then
    rsync -a "$HOST:$REMOTE/logs/" "$LOCAL/logs/"
  fi
  echo "$(date '+%H:%M') pass done: $new new, $(ls "$LOCAL/shards"/*.receipt.json 2>/dev/null | wc -l | tr -d ' ') receipts local"
}

while :; do
  if ssh -O check "$HOST" 2>/dev/null; then
    sync_once
    [ "${1:-}" = --once ] && exit 0
    queued=$(ssh -o BatchMode=yes "$HOST" "squeue -h -u $CLUSTER_USER -n $JOB_NAME | wc -l")
    if [ "$queued" -eq 0 ]; then
      sync_once; echo "no $JOB_NAME jobs queued; done"; exit 0
    fi
  else
    echo "$(date '+%H:%M') SSH master down: run \`ssh -fN $HOST\` in another terminal" >&2
    [ "${1:-}" = --once ] && exit 1
  fi
  sleep "$INTERVAL"
done
