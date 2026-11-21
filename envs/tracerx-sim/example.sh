#!/usr/bin/env bash
# TRACERx simulation tool notebook example (1 simulation, sample_group_boundaries=None) via the
# seeded script; run twice with the same seed and require identical outputs.
source "$(dirname "$0")/../../scripts/example_common.sh"
for rep in a b; do
  wrap --image tracerx-sim --run-id tracerx-sim-example-$rep --seed 1 \
    --setting n_sims_per_sample_group=1 --setting sample_group_boundaries=None -- \
    python3 /opt/tracerx-sim/scripts/simulate_seeded.py --seed 1 --n-sims 1 --out /out/sims
done
a="$ROOT/runs/tracerx-sim-example-a/out/sims"; b="$ROOT/runs/tracerx-sim-example-b/out/sims"
[ -n "$(find "$a" -type f | head -1)" ] || { echo "no simulation output" >&2; exit 1; }
diff -r "$a" "$b" >/dev/null && echo "  seeded reruns identical ($(find "$a" -type f | wc -l | tr -d ' ') files)" \
  || { echo "seeded reruns differ" >&2; diff -rq "$a" "$b" >&2; exit 1; }
