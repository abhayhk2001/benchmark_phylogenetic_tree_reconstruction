#!/usr/bin/env bash
# Pairtree clustervars (preprocessing sensitivity clusterer, protocol 9.4) on the Pairtree example.
source "$(dirname "$0")/../../scripts/example_common.sh"
wrap --image pairtree --run-id clustervars-example --input "$SRC/pairtree/example" --seed 1 \
  --setting parallel=1 --setting chains=1 -- \
  clustervars --seed 1 --parallel 1 --chains 1 /inputs/example/example.ssm \
    /inputs/example/example.params.json /out/example.clustered.params.json
need "$ROOT/runs/clustervars-example/out/example.clustered.params.json"
