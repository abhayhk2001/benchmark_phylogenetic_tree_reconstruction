# PhyClone native summaries and support

These rules were checked against the locally pinned PhyClone source at commit
`27383246c1aff7b1d62c02662017bd61bfdfbc33` (0.8.0), including its HDF5 writer and
reader. `scripts/phyclone_trace.py` runs in the pinned `phyclone` image; native
table validation and pair export in `scripts/phyclone_native.py` use only Python's
standard library and `scripts/canonical.py` on the host.

## Stored samples and denominator

In [`run.py`](../envs/src/PhyClone/phyclone/run.py), `run_phyclone_chain` finishes
`_run_burnin` before `_run_main_sampler` creates its trace. The main sampler uses
`range(num_iters)` and saves iteration `i` when `i % thin == 0`. Therefore burn-in
is already absent: **do not discard another burn-in prefix**. For an untruncated
run, each chain has `len(range(0, num_iters, thin))` retained samples. The HDF5
chain attribute `num_iters` is this retained-row count, rather than the requested
number of MCMC updates.

The validator checks the declared seed, chain indices, retained iteration lists,
input mutation/cluster/sample mappings, finite trace diagnostics, and complete
mutation assignments. It aggregates HDF5 tree references and expands clusters to
permanent mutation IDs. Its denominator is the number of retained trace rows
across all chains, giving each stored sample equal weight. Per-chain retained
iterations and ranges of `log_p` and concentration `alpha` remain available as
diagnostics; these ranges alone do not establish convergence.

## Topology identity and native representatives

[`tree/base.py`](../envs/src/PhyClone/phyclone/tree/base.py),
`BaseTree.get_hash_id_obj`, defines tree identity as mutation/cluster clades **and
the outlier datapoint set**. Thus different lost/outlier assignments are not
deliberately merged. [`utils/save_hdf5.py`](../envs/src/PhyClone/phyclone/utils/save_hdf5.py)
deduplicates stored tree objects by this identity, retaining a tree reference for
every sampled iteration. The exporter checks that the integer hashes used by the
native topology report do not accidentally merge distinct stored references.

In [`process_trace/process_trace.py`](../envs/src/PhyClone/phyclone/process_trace/process_trace.py),
`create_topology_dataframe` groups trace rows by `tree_hash`, takes the highest
`log_p` representative of each group, and sets `count` to the group's number of
rows. It sorts the report by score, rather than frequency. Native reports omit
the hash column. The validator cross-checks their identities, selected chain and
iteration, scores, counts, archive Newicks, clone tables, and sample prevalence
tables against the trace. It reads tar members without extracting files.

The default native `map --map-type joint-likelihood` chooses the first maximum
`log_p` row, matching pandas `idxmax`. The exporter records that exact tree index,
including tie behavior. The HDF5 column named `log_p` stores `TraceEntry.log_p_one`;
it is a score, **not a normalized posterior probability**.

The default native `consensus --weight-type joint-likelihood` uses normalized
exponentials of topology representative scores multiplied by topology counts to
form clade weights. This is retained and explicitly labelled as the native
consensus rule. It is separate from the count-based relationship support below.
See [`process_trace/consensus.py`](../envs/src/PhyClone/phyclone/process_trace/consensus.py),
`clade_probabilities`; its clade threshold comparison is strictly greater than
the specified threshold.

## Mutation-pair export

`phyclone_native.summarize(native_dir, universe, clusters, excluded, run_id, mode,
output_dir)` validates the artifacts before writing `map_pairs.tsv.gz`,
`consensus_pairs.tsv.gz`, `native_support_pairs.tsv.gz`, and an aggregate
`summary.json`. It expects `map.*`, `consensus.*`, both
`*_sample_prevalence.tsv` files, `TOPOLOGY_TABLE.tsv`,
`SAMPLED_TOPOLOGIES.tar.gz`, and `trace_validation.json` in `native_dir`.

MAP and consensus each contribute one representative tree. Native support uses
the sampled-tree counts divided by the full retained-sample denominator; it does
not exponentiate `log_p`. The trace and summary label this
`unconditional_post_burnin_stored_sample_counts`; method-independent pair rows
use `unconditional_sample_counts`. A partially represented
ensemble retains its denominator, puts missing mass in `unresolved_run_failed`,
and is classified `incomplete_uncertainty_extraction`. It is never silently
renormalized over the represented subset.

The artificial node `root` is excluded from biological relationships. Native
clone `-1` is unresolved `lost_or_outlier`, including when both mutations are
outliers. A mutation excluded before inference remains in the fixed eligibility
universe, with its pairs unresolved `excluded`. Mutations supplied in the same
input cluster cannot split; these pairs are flagged `cluster_forced` and their
coverage is reported separately from inferred pairs. Native outputs that split
an input cluster, invent IDs, duplicate rows, omit samples, or assign mutations
to the artificial root fail validation.

`NativeOutputError.failure_class` is `invalid_output` for malformed native
artifacts and `incomplete_uncertainty_extraction` for incomplete uncertainty
representations. A partial but interpretable ensemble is exported with that
failure class in the returned summary; the caller retains and reports it.

## Verification

Run host fixtures with:

```sh
python3 -I -m unittest discover -s tests -p test_phyclone_native.py -v
```

The fixtures hand-check all four relationships, relabelled nodes, artificial
root exclusion, clone `-1`, cluster-forced pairs, an ensemble weighted 3:1 despite
an opposing score ordering, partial mass, denominators, and coverage. They also
reject malformed trees, inconsistent IDs/clusters, and incorrect native MAP or
topology-report selections.

The existing `mixing_small` example provides an image-level check:

```sh
python3 -I scripts/run_in_env.py --image phyclone \
  --run-id phyclone-trace-validation-example \
  --input scripts/phyclone_trace.py --input runs/phyclone-example-run/out \
  --input envs/src/PhyClone/examples/data --timeout 60 -- \
  python /inputs/phyclone_trace.py --trace /inputs/out/trace.h5 \
    --data /inputs/data/mixing_small.tsv \
    --clusters /inputs/data/mixing_small_clusters.tsv \
    --output /out/trace_validation.json \
    --chains 1 --num-iters 500 --thin 1 --seed 1
```

Use a new run ID or explicitly replace the previous check with `--force`. The
validated example has 500 retained samples and 66 mutation pairs (5 forced and
61 inferred). This is adapter evidence from Mac emulation, not a stability or capacity
pilot.
