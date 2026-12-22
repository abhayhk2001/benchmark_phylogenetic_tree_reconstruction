#!/bin/bash
# One array task runs one benchmark shard. Submit it through cluster/submit.sh, which sets
# STORE, LIST, the account, partition, walltime and CPUs. Line N of $LIST is the shard
# for array index N.
#SBATCH --job-name=phylo-bench
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --mem=8G
set -euo pipefail
umask 077  # run outputs may hold D3 data
: "${STORE:?}" "${LIST:?}"
SHARD=$(sed -n "${SLURM_ARRAY_TASK_ID:-1}p" "$LIST")
[ -n "$SHARD" ] || { echo "no shard on line ${SLURM_ARRAY_TASK_ID:-1} of $LIST" >&2; exit 1; }
# shellcheck disable=SC2046
if [ -s "$STORE/modules" ]; then set +u; module load $(cat "$STORE/modules"); set -u; fi  # recorded by setup.sh
# shellcheck disable=SC1091
source "$STORE/venv/bin/activate"
echo "shard=$SHARD job=${SLURM_JOB_ID:-} node=$(hostname) cpus=${SLURM_CPUS_PER_TASK:-?}"
exec python -I "$STORE/src/scripts/cluster_run.py" run --shard "$SHARD" --store "$STORE" \
  ${ATTEMPT:+--attempt "$ATTEMPT"}
