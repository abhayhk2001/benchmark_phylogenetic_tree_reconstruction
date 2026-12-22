#!/usr/bin/env bash
# One-time cluster setup for the benchmark shards. It is idempotent, so rerun it after any failure.
#   STORE=/scratch/$USER/phylo-bench MODULES="anaconda3/2024.10" bash "$STORE/src/cluster/setup.sh"
# MODULES lists the Lmod modules that provide Python >= 3.11 and apptainer, if the system
# does not already have them on PATH. They are recorded in $STORE/modules, and every Slurm
# task loads them again, because a venv built from a module needs that module's libraries.
# pip needs internet, so run the venv step on a login node. Building the SIFs takes a few
# CPU-minutes and about 10 GB of temporary space. If the login node's limits stop it, rerun
# this script inside `srun -c 4 --mem 16G --pty bash`. Apptainer's build space and cache must
# be node-local: builds fail on Lustre /scratch. They default to /tmp (override with
# APPTAINER_TMPDIR / APPTAINER_CACHEDIR) and are removed afterwards.
# It creates:
#   $STORE/venv   Python venv with requirements-host.txt
#   $STORE/sif    phyclone.sif and conipher.sif, built from the pinned archives in
#                 $STORE/bundle/images, each with a sidecar that run_in_env.py checks
set -euo pipefail
: "${STORE:?set STORE to the cluster store, e.g. /scratch/\$USER/phylo-bench}"
umask 077              # the store may hold D3 (academic-use only): nothing in it is readable by others
chmod 700 "$STORE"     # the real control: other users cannot enter the store at all
SRC="$STORE/src"
if [ -n "${MODULES:-}" ]; then
  echo "$MODULES" > "$STORE/modules"
fi
if [ -s "$STORE/modules" ]; then
  # shellcheck disable=SC2046
  set +u; module load $(cat "$STORE/modules"); set -u   # Lmod can trip over nounset
fi
PYTHON=${PYTHON:-python3}
"$PYTHON" -c 'import sys; assert sys.version_info >= (3, 11), sys.version' \
  || { echo "need Python >= 3.11: set MODULES (see \`module avail python\`) or PYTHON" >&2; exit 1; }
command -v apptainer >/dev/null || command -v singularity >/dev/null \
  || { echo "apptainer not found: add its module to MODULES (see \`module avail apptainer\`)" >&2; exit 1; }

[ -x "$STORE/venv/bin/python" ] || "$PYTHON" -m venv "$STORE/venv"
# shellcheck disable=SC1091
source "$STORE/venv/bin/activate"
python -m pip install -q --upgrade pip
python -m pip install -q -r "$SRC/requirements-host.txt"

mkdir -p "$STORE/tmp" "$STORE/logs" "$STORE/lists"
# Node-local build space and cache, per job: Apptainer builds fail on Lustre.
scratch="/tmp/apptainer-$USER-${SLURM_JOB_ID:-$$}"
export APPTAINER_TMPDIR="${APPTAINER_TMPDIR:-$scratch/tmp}" APPTAINER_CACHEDIR="${APPTAINER_CACHEDIR:-$scratch/cache}"
export SINGULARITY_TMPDIR="$APPTAINER_TMPDIR" SINGULARITY_CACHEDIR="$APPTAINER_CACHEDIR"
mkdir -p "$APPTAINER_TMPDIR" "$APPTAINER_CACHEDIR"
trap 'rm -rf "$scratch"' EXIT
python -I "$SRC/scripts/cluster_run.py" images --store "$STORE"
echo "setup done. Next: STORE=$STORE PARTITION=... bash $SRC/cluster/submit.sh session0"
