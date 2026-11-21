#!/usr/bin/env bash
# Pearsim minimal seeded case (flags from make_simulated_data.sh, small K/S/T/M), plus a check
# that the pinned Pairtree experiment inputs are present in the image. G>0 because upstream
# simulator.py crashes for G=0 (vstack of an empty (0,0) garbage array) and
# --write-numpy fails (KeyError: seed); truth is still written to the .truth.pickle. Known issues.
source "$(dirname "$0")/../../scripts/example_common.sh"
wrap --image pearsim --run-id pearsim-example --seed 1 \
  --setting K=3 --setting S=3 --setting T=200 --setting M=30 --setting G=3 -- \
  sh -c 'python3 /opt/pearsim/make_simulated_data.py --seed 1 --write-clusters \
           -K 3 -S 3 -T 200 -M 30 -G 3 /out/sim.truth.pickle /out/sim.params.json /out/sim.ssm &&
         ls /opt/pairtree-experiments/inputs > /out/pairtree_experiments_inputs.txt'
o="$ROOT/runs/pearsim-example/out"
need "$o/sim.ssm" "$o/sim.params.json" "$o/sim.truth.pickle" "$o/pairtree_experiments_inputs.txt"
