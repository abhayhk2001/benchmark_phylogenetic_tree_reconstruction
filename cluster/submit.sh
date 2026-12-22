#!/usr/bin/env bash
# Submit every shard in GROUP that has no current receipt, as one Slurm array.
#   STORE=... PARTITION=... [ACCOUNT=...] [WALLTIME=04:00:00] [MAX_PARALLEL=16] [JOB_NAME=...] \
#     [SHARDS="shard ..."] bash "$STORE/src/cluster/submit.sh" session0|eval|pilot-conipher|pilot-phyclone|d3|score [sbatch args]
# GROUP sets the CPUs. SHARDS, if given, replaces the pending list (use it for the canary).
# JOB_NAME defaults to phylo-bench, or phylo-bench-d3 when STORE holds a D3 bundle, so that
# cluster/sync.sh can wait on each store's jobs separately.
# Rerunning the same command resubmits the unfinished shards: a new attempt resumes in the
# shard's checkout. Check `squeue -u $USER` first, because a shard that is still running
# shows as pending; its new task would exit at once, refused by the shard lock.
set -euo pipefail
: "${STORE:?}" "${PARTITION:?set PARTITION (see sinfo)}"
group=${1:?group}; shift
WALLTIME=${WALLTIME:-04:00:00}
if "$STORE/venv/bin/python" -I -c 'import json, sys; sys.exit(not json.load(open(sys.argv[1])).get("d3"))' \
    "$STORE/bundle/bundle_manifest.json"; then
  JOB_NAME=${JOB_NAME:-phylo-bench-d3}
else
  JOB_NAME=${JOB_NAME:-phylo-bench}
fi
SRC="$STORE/src"
mkdir -p "$STORE/lists" "$STORE/logs"
list="$STORE/lists/$group-$(date +%Y%m%dT%H%M%S).txt"  # never reuse: queued tasks read it later
if [ -n "${SHARDS:-}" ]; then           # canary or hand-picked shards, e.g. SHARDS=eval-D2-p2_wgs-p2
  printf '%s\n' $SHARDS > "$list"
elif [ "$group" = score ]; then
  echo score > "$list"
else
  "$STORE/venv/bin/python" -I "$SRC/scripts/cluster_run.py" status --store "$STORE" --group "$group" --pending > "$list"
fi
n=$(grep -c . "$list" || true)
[ "$n" -gt 0 ] || { echo "nothing pending in $group"; rm -f "$list"; exit 0; }
case "$group" in
  pilot-phyclone) cpus=4 ;;   # 4-chain variants; 1-chain variants pin 1 of the 4
  session0)       cpus=2 ;;   # makes the cpuset pinning check meaningful
  *)              cpus=1 ;;
esac
args=(--array="1-$n%${MAX_PARALLEL:-16}" --job-name="$JOB_NAME" --cpus-per-task="$cpus" --time="$WALLTIME" --partition="$PARTITION"
      --output="$STORE/logs/%x-$group-%A_%a.out" --export="ALL,STORE=$STORE,LIST=$list")
[ -n "${ACCOUNT:-}" ] && args+=(--account="$ACCOUNT")
echo "submitting $n $group shard(s) from $list"
sbatch "${args[@]}" "$@" "$SRC/cluster/shard.sbatch"
