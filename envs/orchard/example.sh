#!/usr/bin/env bash
# Orchard official example (README "Examples") with explicit -n/-i/-k/-f and seed, then
# identify the best tree by maximum log-likelihood (protocol 3.3; never by array index).
source "$(dirname "$0")/../../scripts/example_common.sh"
wrap --image orchard --run-id orchard-example --input "$SRC/orchard/examples/example1" --seed 123 \
  --setting num_cpu_cores=1 --setting num_instances=1 --setting beam_width=1 --setting branching_factor=20 -- \
  python3 /opt/orchard/bin/orchard /inputs/example1/example1.ssm /inputs/example1/example1.params.json \
    /out/example1.orchard.npz -n 1 -i 1 -k 1 -f 20 --seed 123
need "$ROOT/runs/orchard-example/out/example1.orchard.npz"
wrap --image orchard --run-id orchard-example-besttree --input "$ROOT/runs/orchard-example/out" \
  --input "$ROOT/envs/orchard/best_tree.py" -- \
  python3 /inputs/best_tree.py /inputs/out/example1.orchard.npz /out/best_tree.json
need "$ROOT/runs/orchard-example-besttree/out/best_tree.json"
cat "$ROOT/runs/orchard-example-besttree/out/best_tree.json"
