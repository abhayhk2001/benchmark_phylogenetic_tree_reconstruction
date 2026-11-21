#!/usr/bin/env bash
# CONIPHER tree building only (README "Running tree building only") on the packaged clustered
# toy input inst/extdata/input_table.tsv; seeds R's RNG for the bootstrap step.
source "$(dirname "$0")/../../scripts/example_common.sh"
wrap --image conipher --run-id conipher-example --input "$SRC/CONIPHER/inst/extdata" --seed 1 \
  --setting use_boot=TRUE --setting multi_trees=TRUE -- \
  Rscript -e 'set.seed(1); suppressPackageStartupMessages(library(CONIPHER));
              conipher_treebuilding(input_tsv_loc="/inputs/extdata/input_table.tsv", out_dir="/out/", prefix="CRUK")'
need "$(find "$ROOT/runs/conipher-example/out" -name 'CRUKTOY001.tree.RDS' | head -1)"
