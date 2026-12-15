#!/usr/bin/env bash
# One-time cluster setup for the course runs. It is idempotent, so rerun it after any failure.
#   STORE=/scratch/.../bio-course MODULES="python/3.12 apptainer" bash "$STORE/src/cluster/setup.sh"
# MODULES lists the Lmod modules that provide Python >= 3.11 and apptainer, if the system
# does not already have them on PATH. They are recorded in $STORE/modules, and every Slurm
# task loads them again, because a venv built from a module needs that module's libraries.
# pip needs internet, so run the venv step on a login node. Building the SIFs takes a few
# CPU-minutes and about 10 GB of temporary space. If the login node's limits stop it, rerun
# this script inside `srun -c 4 --mem 16G --pty bash`.
# It creates:
#   $STORE/venv   Python venv with requirements-host.txt
#   $STORE/sif    phyclone.sif and conipher.sif, built from the pinned archives in
#                 $STORE/bundle/images, each with a sidecar that run_in_env.py checks
set -euo pipefail
: "${STORE:?set STORE to the course store, e.g. /scratch/users/\$USER/bio-course}"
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

mkdir -p "$STORE/tmp" "$STORE/logs" "$STORE/lists" "$STORE/apptainer-cache"
# Keep Apptainer's build space and cache off the small home quota and the login node's /tmp.
export APPTAINER_TMPDIR="$STORE/tmp" APPTAINER_CACHEDIR="$STORE/apptainer-cache"
export SINGULARITY_TMPDIR="$APPTAINER_TMPDIR" SINGULARITY_CACHEDIR="$APPTAINER_CACHEDIR"
python -I "$SRC/scripts/cluster_course.py" images --store "$STORE"
echo "setup done. Next: STORE=$STORE PARTITION=... bash $SRC/cluster/submit.sh session0"
