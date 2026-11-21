#!/usr/bin/env bash
# Resolve envs/<image>/requirements.in inside the image's pinned base and write
# envs/<image>/lock/requirements.txt (full `pip freeze`). Dockerfiles install the
# lock with --no-deps, so the lock file is the version pin.
# Usage: scripts/lock_python.sh <image> [pip-flags...]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
img="$1"; shift || true
env_dir="$ROOT/envs/$img"
base="$(sed -n 's/^ARG BASE=//p' "$env_dir/Dockerfile" | head -1)"
[ -n "$base" ] || { echo "no 'ARG BASE=' in $env_dir/Dockerfile" >&2; exit 1; }
pyprefix="$(sed -n 's/^ARG PYTHON_PREFIX=//p' "$env_dir/Dockerfile" | head -1)"
pip="${pyprefix:+$pyprefix/bin/}pip"
# Bases without Python (e.g. rocker/r-ver) declare PYTHON_PREFIX: bootstrap a venv as the Dockerfile does.
setup=""
[ -n "$pyprefix" ] && setup="apt-get update -qq >/dev/null && apt-get install -y -qq python3 python3-venv >/dev/null && python3 -m venv $pyprefix && "
docker run --rm --platform linux/amd64 -v "$env_dir:/env" "$base" sh -c \
  "$setup$pip install -q --no-cache-dir --upgrade pip==24.3.1 >/dev/null && $pip install -q --no-cache-dir $* -r /env/requirements.in && $pip freeze --all --exclude pip > /env/lock/requirements.txt"
echo "locked $img: $(wc -l < "$env_dir/lock/requirements.txt") packages"
