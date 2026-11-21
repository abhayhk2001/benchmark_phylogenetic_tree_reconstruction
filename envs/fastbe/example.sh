#!/usr/bin/env bash
# fastBE README example: search on the supplied frequency matrix. Column 0 is the root
# (README: the first column is the mutation off the root; -f defaults to 0).
source "$(dirname "$0")/../../scripts/example_common.sh"
wrap --image fastbe --run-id fastbe-example --input "$SRC/fastBE/examples" \
  --setting threads=1 --setting assigned_root=0 -- \
  fastbe search /inputs/examples/sim_obs_frequency_matrix.txt -o /out/sim -t 1 -f 0
need "$ROOT/runs/fastbe-example/out/sim_tree.txt" "$ROOT/runs/fastbe-example/out/sim_results.json"
