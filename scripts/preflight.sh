#!/usr/bin/env bash
# Host and runtime contract check. Exits non-zero with actionable messages when the host
# cannot run the benchmark foundation. Baseline: Docker running linux/amd64 images on
# native x86-64 Linux. Apple Silicon runs them under emulation (development only).
# Usage: scripts/preflight.sh [--min-free-gb N] [--min-mem-gb N]
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MIN_MEM_GB=4
# Default disk requirement: 8x the selected download size (measured: 3.2 GB download -> 21 GB with extraction).
MIN_FREE_GB=$(python3 -I -c '
import json,sys
m=json.load(open(sys.argv[1]))
print(int(8*sum(a["size"] for a in m["assets"] if a["status"]=="selected")/1e9)+1)' "$ROOT/manifests/sources.json")
while [ $# -gt 0 ]; do
  case "$1" in
    --min-free-gb) MIN_FREE_GB="$2"; shift 2;;
    --min-mem-gb) MIN_MEM_GB="$2"; shift 2;;
    *) echo "unknown option $1" >&2; exit 2;;
  esac
done
fail=0; warn=0
ok()   { printf '  [ok]   %s\n' "$1"; }
bad()  { printf '  [FAIL] %s\n         -> %s\n' "$1" "$2"; fail=1; }
note() { printf '  [warn] %s\n         -> %s\n' "$1" "$2"; warn=1; }

echo "Preflight ($(date -u +%FT%TZ))"
host_os="$(uname -s)"; host_arch="$(uname -m)"
echo "  host: $host_os $host_arch"
command -v python3 >/dev/null && ok "python3 $(python3 -c 'import sys;print(sys.version.split()[0])')" \
  || bad "python3 not found" "install Python >= 3.9 (scripts use the standard library only)"

if ! command -v docker >/dev/null; then
  bad "docker CLI not found" "install Docker Engine (Linux) or Docker Desktop (macOS)"
elif ! docker info >/dev/null 2>&1; then
  bad "Docker daemon not reachable" "start Docker Desktop / 'sudo systemctl start docker', then re-run"
else
  d_arch="$(docker info --format '{{.Architecture}}')"; d_cpu="$(docker info --format '{{.NCPU}}')"
  d_mem_gb=$(( $(docker info --format '{{.MemTotal}}') / 1024 / 1024 / 1024 ))
  ok "docker daemon $(docker info --format '{{.ServerVersion}}') arch=$d_arch cpus=$d_cpu mem=${d_mem_gb}GiB"
  case "$d_arch" in
    x86_64|amd64) ok "native linux/amd64 execution (benchmark baseline)";;
    aarch64|arm64)
      if docker run --rm --platform linux/amd64 debian:bookworm-slim@sha256:734a72b3d6142a71993b4bc580ca01d8ca687f77a2c422d96a961d3376b179bc uname -m 2>/dev/null | grep -q x86_64; then
        note "linux/amd64 runs under emulation on $d_arch" "use for development/validation only; timings are flagged emulated and must not size the benchmark"
      else
        bad "cannot run linux/amd64 containers on $d_arch" "enable Rosetta/QEMU emulation in Docker Desktop (Settings > General > 'Use Rosetta')"
      fi;;
    *) bad "unsupported daemon architecture $d_arch" "use an x86-64 Linux host";;
  esac
  [ "$d_mem_gb" -ge "$MIN_MEM_GB" ] && ok "container memory ${d_mem_gb}GiB >= ${MIN_MEM_GB}GiB" \
    || bad "container memory ${d_mem_gb}GiB < ${MIN_MEM_GB}GiB" "raise Docker's memory limit or use a larger host"
fi

for d in data/raw data/extracted runs reports; do
  mkdir -p "$ROOT/$d" 2>/dev/null
  if t="$(mktemp "$ROOT/$d/.preflight.XXXXXX" 2>/dev/null)"; then rm -f "$t"; ok "writable $d/"
  else bad "$d/ not writable" "fix permissions on $ROOT/$d"; fi
done
free_gb=$(df -Pk "$ROOT" | awk 'NR==2{print int($4/1024/1024)}')
[ "$free_gb" -ge "$MIN_FREE_GB" ] && ok "free disk ${free_gb}GB >= ${MIN_FREE_GB}GB" \
  || bad "free disk ${free_gb}GB < ${MIN_FREE_GB}GB" "free space or point benchmarking/data at a larger volume"

if [ $fail -ne 0 ]; then echo "Preflight FAILED"; exit 1; fi
[ $warn -ne 0 ] && echo "Preflight passed with warnings" || echo "Preflight passed"
