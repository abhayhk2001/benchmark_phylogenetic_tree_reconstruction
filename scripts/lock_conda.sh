#!/usr/bin/env bash
# Solve the bioconda CONIPHER environment once inside the pinned micromamba base and
# write envs/conipher/lock/conda-explicit.txt (explicit URLs + md5). The Dockerfile
# installs only from that file, so rebuilding never re-solves.
# Usage: scripts/lock_conda.sh [conipher-version] [r-base-version]
# NOTE: every bioconda conipher build (2.1.0, 2.2.0) requires r-base >=4.0,<4.1, so the solve gives
# R 4.0.2 even though the CONIPHER README says R 4.1.3. Passing r-base=4.1.3 is unsatisfiable.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ver="${1:-2.2.0}"; rver="${2:-}"
env_dir="$ROOT/envs/conipher"
base="$(sed -n 's/^ARG BASE=//p' "$env_dir/Dockerfile" | head -1)"
docker run --rm --platform linux/amd64 -v "$env_dir:/env" "$base" bash -c \
  "micromamba create -q -y -n conipher -c conda-forge -c bioconda --strict-channel-priority conipher=$ver ${rver:+r-base=$rver} >/dev/null \
   && micromamba env export -n conipher --explicit > /env/lock/conda-explicit.txt"
echo "locked conipher=$ver ${rver:+r-base=$rver}: $(grep -c '^http' "$env_dir/lock/conda-explicit.txt") packages"
