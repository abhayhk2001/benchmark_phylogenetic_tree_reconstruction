#!/usr/bin/env bash
# Clone every pinned upstream source into envs/src/<name> at its pinned commit.
# Example inputs are mounted read-only from these checkouts, so they always
# match the commit baked into the corresponding image.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PINS="python3 -I $ROOT/scripts/pins.py"
mkdir -p "$ROOT/envs/src"
for name in $($PINS list-sources); do
  dir="$ROOT/envs/src/$name"
  repo="$($PINS repo "$name")"; commit="$($PINS commit "$name")"
  [ -d "$dir/.git" ] || git clone -q "$repo" "$dir"
  git -C "$dir" fetch -q origin "$commit" 2>/dev/null || git -C "$dir" fetch -q origin
  git -C "$dir" -c advice.detachedHead=false checkout -q "$commit"
  git -C "$dir" submodule update -q --init --recursive
  echo "$name $(git -C "$dir" rev-parse HEAD)"
done
