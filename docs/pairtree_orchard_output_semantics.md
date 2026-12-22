# Pairtree and Orchard input and output contract

This contract pins Pairtree `13e33dd5e100f515dc411d6251c10c2aa4844da7`
and Orchard `5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e`; the image revisions
and IDs are recorded in `envs/{pairtree,orchard}/lock/image.json` and copied to
`manifests/pairtree_orchard_panel.json`. Links below refer to those exact sources.

## Shared inputs, clusters and parents

The `.ssm` columns are `id`, `name`, `var_reads`, `total_reads`, and
`var_read_prob`. The last three hold comma-separated vectors in sample order.
Pairtree parses counts as int32 and probability as float32, requires total reads
at least variant reads, probabilities in [0, 1], unique IDs, and equal vector
lengths ([inputparser.py:23–55][pt-input]). Its numeric variant ordering is
`int(V[1:])` ([common.py:18–22][pt-order]); the benchmark therefore writes
`s<int>` IDs and safe `name` codes. Orchard declares the same column names
([constants.py:42–49][or-constants]) and documents the same vector/sample order
([README:318–340][or-input]). The adapter validates the complete selected-sample
grid before export; it does not impute missing observations (change design,
“One shared input artifact”).

Pairtree requires `samples`, `clusters`, and `garbage` in `.params.json`.
Every nonempty supplied cluster is preserved: `use_pre_existing` returns the
same clusters and garbage after building one supervariant per cluster; clustered
and garbage IDs must be disjoint and cover all input variants
([bin/pairtree:96–118][pt-main], [clustermaker.py:11–26,108–123][pt-cluster]).
Orchard reads the supplied clusters, constructs their supervariants and returns
the unchanged params; results copy `params.clusters` directly
([extract.py:40–64][or-extract], [results.py:60–79][or-results]). Neither tree
reconstruction path merges or splits those supplied clusters. Orchard's optional
phylogeny-aware clustering is a separate later command, outside this adapter
([README:131–148][or-pac]).

The adapter writes `garbage: []`: all pre-run exclusions are omitted from `.ssm`
and clusters, retained as unresolved `excluded` in the fixed canonical universe,
and recorded in `exclusions.tsv` (change design, “One shared input artifact”).
Pairtree otherwise accepts explicit garbage covering the unclustered inputs;
Orchard's result serializer always emits empty garbage, regardless of its params
([clustermaker.py:11–26][pt-cluster], [results.py:76–79][or-results]). This is why
archived garbage policy must be compared separately from the benchmark export.

For K input clusters, `struct[i]` is the parent of node i + 1. Node 0 is an
artificial normal root carrying no mutations; input cluster k maps to node k + 1.
Pairtree explicitly inserts the empty root after creating the ordered
superclusters; its parents conversion omits root column 0
([bin/pairtree:124–126][pt-main], [clustermaker.py:108–123][pt-cluster],
[util.py:101–116][pt-parents]). Orchard creates the same ordered superclusters
and represents parent values as the parent index + 1, with 0 as the normal root
([extract.py:43–48][or-extract], [Branch.py:107–130][or-branch],
[README:384–386][or-output]). Multiple biological children of node 0 are valid;
`-p` is the optional monoprimary restriction ([parse_arguments.py:58–59][or-cli]).

## Tree weights, representatives and ordering

Pairtree deduplicates parents-vector hashes, verifies matching structures and
approximately matching fitted phi/likelihood, and increments `count`. With the
default posterior sorting it sorts by descending `log(count) + llh`, then writes
`prob = softmax(log(count) + llh)` ([tree_sampler.py:678–719][pt-posterior]).
The benchmark explicitly selects argmax `prob`, reports whether index 0 is that
argmax and whether it also maximizes `llh`, and labels weighted pair support
`pairtree_documented_tree_probability` (change design, “Representatives and native
support”). `count` is diagnostic and is not applied a second time. This quantity
must not be called the proportion of MCMC samples.

Orchard deduplicates returned parents-vector hashes and records search counts.
Its `prob` is `softmax(llh)`, without count weighting
([results.py:38–58,82–108][or-results]). The comment at line 97 says sorting is by
likelihood and parsimony, but the implementation uses only
`(-llh).argsort()`; `parsimony_scores` is computed at line 100 and never used.
Thus no independent parsimony tie-break is guaranteed at this pin. The benchmark
selects the first maximal `llh` in native output order, records ties explicitly,
and does not manufacture a parsimony ordering. This corrects the design's initial
description using the actual source. Support is labelled
`orchard_approximate_candidate_support`; it is approximate support over returned
candidates, not a posterior or an enumeration (change design, “Representatives
and native support”).

The Orchard README contradicts itself: it says descending log-likelihood and then
says index 0 has the lowest log-likelihood (the best tree)
([README:382][or-output]). Source computes descending log-likelihood, and
`envs/orchard/best_tree.py` already uses explicit argmax. Neither adapter relies
on array index to identify its representative.

## CLI defaults and the declared benchmark settings

Pairtree defaults below come from [bin/pairtree:19–48,68–85][pt-main] and
[hyperparams.py:18–22][pt-hyperparams].

| Pairtree argument | Pinned default | Benchmark validation |
|---|---|---|
| `--seed` | None, then randomly selected | 7001 (bundles through 7005) |
| `--parallel` | Host logical CPU count | 1 |
| `--tree-chains` | `max(1, parallel)` | 1 |
| `--trees-per-chain` | 3000 | 3000 |
| `--burnin` | 1/3 | 0.3333333333 |
| `--thinned-frac` | 1 | 1 |
| `--phi-fitter` | projection | projection |
| `--phi-iterations` | 10000 | 10000 |
| `--disable-posterior-sort` | Absent: sorting on | Absent: sorting on |
| `--gamma`, `--zeta`, `--iota` | 0.7 each | 0.7 each |
| `--verbose`, `--only-build-tensor` | False | False |
| `--params`, `.ssm`, result path | Required | Frozen shared artifact and local output |

Orchard defaults come from [parse_arguments.py:25–85,106–117][or-cli]; the model
literal `sbs` is defined in [model_types.py:11–24][or-model].

| Orchard argument | Pinned default | Benchmark validation |
|---|---|---|
| `-s` / `--seed` | None, then randomly selected | 8001 (bundles through 8005) |
| `-n` / `--num-cpu-cores` | Host CPU count, clamped to available CPUs | 1 |
| `-i` / `--num-instances` | None, then `max(1, poolsize)` | 1 |
| `-k` / `--beam-width` | 1 | 1 |
| `-e` / `--expansion-factor` | 1 | 1 |
| `-f` / `--branching-factor` | 20 | 20 |
| `-x` / `--max-placements` | 10 | 10 |
| `-w` / `--node-order` | F_SUM_NODE_ORDER, literal `fsum` | `fsum` |
| `-m` / `--model` | sbs | sbs |
| `-p`, `-z`, `-r`, `-d` | False | False |
| `.ssm`, params, result path | Required | Same frozen input bytes as Pairtree |

The README parameter table calls the node-order default `f_sum_node_order`, but
the actual choices are `fsum`, `random`, and `diverse`
([constants.py:63–66][or-constants], [parse_arguments.py:69–74][or-cli]). The
manifest and command use the valid literal `fsum`, preserving the intended F-sum
ordering. Pairtree pilot variants change chains/allocated CPUs to {1, 4} and
trees per chain to {3000, 6000}; Orchard changes beam width to {1, 10}. These jobs,
caps and seed bundles are frozen in `manifests/pairtree_orchard_panel.json`.

## RNG, parallelism and observed official outputs

Pairtree seeds both NumPy and Python RNGs in the main process and assigns each
chain `seed + chain_index + 1`; merged results retain chain submission order
([bin/pairtree:79–85][pt-main], [tree_sampler.py:602–607,658–674][pt-chains]).
Its CLI promises same-seed reproducibility, but its deduplication code explicitly
says projection fitting is not entirely deterministic and accepts phi differences
within `atol=1e-5` ([bin/pairtree:26–27][pt-main],
[tree_sampler.py:685–695][pt-posterior]). Reproducibility is therefore measured
under fixed allocations, settings, images and thread environment, not assumed
across parallel configurations.

Orchard initializes each instance with a `default_rng((seed + i + 1) % MAX_SEED)`
and uses that generator for node order and search. It gathers futures and finally
sorts Branch objects by score
([instance.py:95–131,145–159][or-parallel], [Branch.py:62–84][or-branch]).
Fixing `-n 1 -i 1` removes host-dependent instance counts; the same-seed example
repeat is recorded by `run_orchard.py example-parity`. Same-seed identity and
variation across distinct seeds are different checks, and neither is future
count-bootstrap stability (change design, “Panel and pilot”).

Direct archive inspection is saved locally in
`runs/pairtree_orchard_contract_inspection.json`; it reads JSON members and only
the numeric `.npy` headers/data, without loading object pickles. Observations from
the frozen official examples are:

| Field | Pairtree `runs/pairtree-example/out/example.results.npz` | Orchard `runs/orchard-example/out/example1.orchard.npz` |
|---|---|---|
| `struct` shape | (3, 3) | (1, 10) |
| `phi` shape | (3, 4, 3) | (1, 11, 3) |
| `count` | [682, 680, 638] | [1] |
| `prob` | approximately [0.341, 0.340, 0.319] | [1.0] |
| `llh` | approximately −37.74250567054 for all three | [−46.87050279985] |
| `clusters` lengths | [19, 7, 4] | Ten singleton clusters |
| `garbage` | [] | [] |
| `seed` | 1 | 123 |
| `accept_rate` | [0.7729243081] | Not emitted |

Pairtree's observed maximal `prob` is at index 0; its maximal `llh` is at index
2 because the nearly equal likelihoods differ in their last floating-point
digits (recorded numeric fields). The files store `clusters`, `garbage`, seed and
Pairtree acceptance as JSON archive members, with numeric arrays as `.npy`
members (recorded archive fields). Extraction must understand the native archive
layout rather than assume a homogeneous `numpy.load` mapping.

## Dependency and evidence limits

This change reuses canonical cases and frozen bundle-1 partitions introduced by
the active [PhyClone change](../openspec/changes/validate-phyclone-adapters-and-pilot/)
and extended by the active [CONIPHER change](../openspec/changes/validate-conipher-adapters-and-pilot/).
Its proposal and design require preserving both earlier changes and archiving
after them. The panel copies the PhyClone source selections and hashes; archived
tool inputs or outputs never select cases, partitions or search settings (change
design, “Cross-check framing”). Both official example execution records report
emulation. They provide correctness evidence only: task 4.3 and 4.4 require native
Linux x86-64 records from the cluster (`emulated: false`) and remain open until such records exist.

[pt-main]: https://github.com/morrislab/pairtree/blob/13e33dd5e100f515dc411d6251c10c2aa4844da7/bin/pairtree#L19-L166
[pt-input]: https://github.com/morrislab/pairtree/blob/13e33dd5e100f515dc411d6251c10c2aa4844da7/lib/inputparser.py#L23-L77
[pt-order]: https://github.com/morrislab/pairtree/blob/13e33dd5e100f515dc411d6251c10c2aa4844da7/lib/common.py#L18-L22
[pt-cluster]: https://github.com/morrislab/pairtree/blob/13e33dd5e100f515dc411d6251c10c2aa4844da7/lib/clustermaker.py#L11-L123
[pt-parents]: https://github.com/morrislab/pairtree/blob/13e33dd5e100f515dc411d6251c10c2aa4844da7/lib/util.py#L101-L116
[pt-posterior]: https://github.com/morrislab/pairtree/blob/13e33dd5e100f515dc411d6251c10c2aa4844da7/lib/tree_sampler.py#L678-L719
[pt-chains]: https://github.com/morrislab/pairtree/blob/13e33dd5e100f515dc411d6251c10c2aa4844da7/lib/tree_sampler.py#L602-L674
[pt-hyperparams]: https://github.com/morrislab/pairtree/blob/13e33dd5e100f515dc411d6251c10c2aa4844da7/lib/hyperparams.py#L18-L22
[or-cli]: https://github.com/morrislab/orchard/blob/5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e/lib/orchard/input/parse_arguments.py#L25-L117
[or-constants]: https://github.com/morrislab/orchard/blob/5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e/lib/orchard/constants.py#L13-L66
[or-model]: https://github.com/morrislab/orchard/blob/5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e/lib/orchard/models/model_types.py#L11-L24
[or-extract]: https://github.com/morrislab/orchard/blob/5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e/lib/orchard/input/extract.py#L40-L64
[or-results]: https://github.com/morrislab/orchard/blob/5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e/lib/orchard/result/results.py#L38-L117
[or-branch]: https://github.com/morrislab/orchard/blob/5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e/lib/orchard/branch/Branch.py#L62-L130
[or-parallel]: https://github.com/morrislab/orchard/blob/5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e/lib/orchard/parallel/instance.py#L95-L159
[or-input]: https://github.com/morrislab/orchard/blob/5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e/README.md#L318-L340
[or-output]: https://github.com/morrislab/orchard/blob/5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e/README.md#L382-L392
[or-pac]: https://github.com/morrislab/orchard/blob/5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e/README.md#L131-L148
