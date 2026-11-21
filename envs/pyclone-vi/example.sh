#!/usr/bin/env bash
# PyClone-VI README example on the supplied TRACERx file (reduced restarts for a quick check).
source "$(dirname "$0")/../../scripts/example_common.sh"
wrap --image pyclone-vi --run-id pyclone-vi-example --input "$SRC/pyclone-vi/examples/tracerx.tsv" --seed 1 \
  --setting num_clusters=40 --setting density=beta-binomial --setting num_restarts=2 -- \
  sh -c 'pyclone-vi fit -i /inputs/tracerx.tsv -o /out/tracerx.h5 -c 40 -d beta-binomial -r 2 --seed 1 &&
         pyclone-vi write-results-file -i /out/tracerx.h5 -o /out/tracerx_results.tsv'
need "$ROOT/runs/pyclone-vi-example/out/tracerx.h5" "$ROOT/runs/pyclone-vi-example/out/tracerx_results.tsv"
