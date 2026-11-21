#!/usr/bin/env bash
# PhyClone README workflow on the supplied mixing_small example: run (1 chain, fixed seed),
# then MAP, consensus, and topology-report summaries.
source "$(dirname "$0")/../../scripts/example_common.sh"
wrap --image phyclone --run-id phyclone-example-run --input "$SRC/PhyClone/examples/data" --seed 1 \
  --setting num_chains=1 --setting burnin=100 --setting num_iters=500 -- \
  phyclone run -i /inputs/data/mixing_small.tsv -c /inputs/data/mixing_small_clusters.tsv \
    -o /out/trace.h5 --num-chains 1 -b 100 -n 500 --seed 1
need "$ROOT/runs/phyclone-example-run/out/trace.h5"
wrap --image phyclone --run-id phyclone-example-summaries --input "$ROOT/runs/phyclone-example-run/out" -- \
  sh -c 'phyclone map -i /inputs/out/trace.h5 -t /out/map.nwk -o /out/map.tsv -s /out/map_sample_prevalence.tsv &&
         phyclone consensus -i /inputs/out/trace.h5 -t /out/consensus.nwk -o /out/consensus.tsv -s /out/consensus_sample_prevalence.tsv &&
         phyclone topology-report -i /inputs/out/trace.h5 -o /out/TOPOLOGY_TABLE.tsv -t /out/SAMPLED_TOPOLOGIES.tar.gz'
o="$ROOT/runs/phyclone-example-summaries/out"
need "$o/map.nwk" "$o/map.tsv" "$o/consensus.nwk" "$o/consensus.tsv" "$o/TOPOLOGY_TABLE.tsv" "$o/SAMPLED_TOPOLOGIES.tar.gz"
