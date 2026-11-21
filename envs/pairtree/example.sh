#!/usr/bin/env bash
# Pairtree official example (README "Examples"), single chain / single process, fixed seed.
source "$(dirname "$0")/../../scripts/example_common.sh"
wrap --image pairtree --run-id pairtree-example --input "$SRC/pairtree/example" --seed 1 \
  --setting parallel=1 --setting tree_chains=1 -- \
  pairtree --seed 1 --parallel 1 --tree-chains 1 --params /inputs/example/example.params.json \
    /inputs/example/example.ssm /out/example.results.npz
need "$ROOT/runs/pairtree-example/out/example.results.npz"
