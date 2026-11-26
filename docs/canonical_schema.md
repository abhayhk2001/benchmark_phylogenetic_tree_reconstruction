# Canonical benchmark cases

`data/canonical/<panel-id>/` and `data/canonical-v2/<panel-id>/` contain
`metadata.json`, `observations.jsonl`, and separate `evaluation/evaluation.json`.
All are local, git-ignored data. Loaders
are `scripts/load_cases.py` (D1/D2) and `scripts/load_d3.py` (D3). Validation and
the common pair-table contract live in `scripts/canonical.py`.

The immutable eligibility universe in metadata lists permanent mutation IDs and
selected samples before preprocessing. Each mutation has exactly one observation
for every selected sample, including explicit missing observations. Downstream
exclusions have a stage and reasons; they never shrink pair denominators.

An observation carries dataset, case, patient, tumour, mutation and sample IDs;
chromosome, position and optional reference/alternate alleles; alternate/reference
counts and depth; purity; major/minor/normal copy number; measured/missing status;
eligibility reasons; and source file/row provenance. Metadata `field_provenance`
maps each field to its source and derivation rule. Counts and copy numbers are
nonnegative integers, major >= minor, alt + ref = depth, purity is in (0,1].
The primary CN policy explicitly projects each fractional tumour allele copy
number to the nearest integer, rounding ties up, then orders the alleles by
size. A projected row records `cn_projection = nearest_integer` and the
original allele strings in its provenance. Metadata `field_provenance.cn_policy`
labels the rule. `exclude_fractional` retains the historical exclusion behavior.
Missing CN/purity needs an explicit exclusion reason. Missing observations carry
null counts/depth. Measured alt=0 remains zero. See [input policy](input_policy.md).
Duplicate observation keys and ambiguous identifier/segment joins are errors.

Truth trees, true partitions/frequencies, noise labels, and reference reconstructions
belong only in evaluation records. In v2, `reference_context` in the evaluation
record carries the fixed mutation IDs and case identity for building pair tables.
`canonical.input_bytes` uses an explicit allowlist
for both estimated clusterer and PhyClone inputs: mutation_id, sample_id, ref_counts,
alt_counts, major_cn, minor_cn, normal_cn, tumour_content (purity), chrom. Native
PhyClone retains permanent IDs; `id_mapping.tsv` documents those identity mappings.
Primary exporters never open evaluation records. Only `synthetic-oracle` reads the
true partition; it never reads true frequencies for prevalence or loss modelling.
In this mode alone, eligible mutations assigned to truth clone `-1` are pre-run
exclusions with reason `oracle_truth_noise`. This deliberately reveals oracle
noise labels as part of the true partition. Their observations and clusters are
omitted from reconstruction inputs, but every pair involving them stays unresolved
`excluded` against the fixed universe. Estimated, clustervars and archived-study
exports never consult this label. Comparator exporters validate and consume the
hashed shared `exclusions.json`; they do not reopen evaluation records.

Preprocessing modes are `estimated-pyclone-vi`, `synthetic-oracle`,
`archived-hgsoc-study`, and `clustervars-sensitivity`. Each derived directory has
an `artifact.json` labelling every file with its mode and SHA256, the selected
samples, upstream canonical hashes, clustering settings, execution record, and
cluster-prevalence source. Missing-sample and major-CN-zero exclusions occur before
clustering, are retained in `exclusions.json`, and remain in the universe.

Observation-derived frequency inputs are a separate hashed artifact under
`data/derived/<panel-id>/frequency-inputs/`, prepared with
`python3 -I scripts/derived_inputs.py --case PANEL_ID`. `frequencies.tsv` records
each mutation/sample's unrounded, unclipped `mut_copy = (alt_counts / depth) *
(purity * (major_cn + minor_cn) + (1 - purity) * normal_cn) / purity` and
`ccf_obs = ccf_phylo = min(1, mut_copy)`. The declared assumption is one mutant
copy per affected cancer cell; multiplicity is not inferred. Zero alternate reads
with positive depth give exactly zero. Values above one are clipped only for CCF,
and `artifact.json` reports the clipped observation count for the case.

Missing observations, zero depth, missing purity, unsupported/missing/fractional CN,
and zero tumour total CN produce null estimates with reasons `missing_sample`,
`zero_depth`, `missing_purity`, `unsupported_cn`, and `zero_total_cn`, respectively.
The CONIPHER exporter combines these with common pre-run exclusions at mutation
level across selected samples; the fixed universe remains unchanged. Invalid
counts or purity fail validation. The artifact hashes `frequencies.tsv` and the
explicit observation-only estimator input projection; neither evaluation records
nor archived `MUT_COPY`/CCF columns are read. Repeated inputs produce identical
bytes, and changed artifacts are retained rather than overwritten. Canonical
records and the existing PhyClone and clusterer exports are unchanged. The same
pure estimator can be rerun on count-bootstrap observations.

`derived_inputs.omega(observation)` returns `{"omega": value, "reason": null}`
for the observation-only variant read probability
`purity / (purity * (major_cn + minor_cn) + (1 - purity) * normal_cn)`.
It assumes one mutant copy per affected cancer cell and has the same five
unsupported reasons and validation as `estimate`; unsupported values are null.
Where VAF and MUT_COPY are nonzero, `omega = VAF / MUT_COPY`. No RNG, fitted
frequency, archived omega, truth frequency, or multiplicity estimate is read.

Pairtree and Orchard share `scripts/morris_adapter.py` and exactly the same
hashed input directory, `data/derived/<panel-id>/<mode>/bundle-1/morris/`.
`inputs.ssm` contains counts and omega in selected-sample order. Its variant
`id` and `name` are safe `s<int>` codes in sorted canonical mutation order;
sample codes are `S1`, `S2`, ... in selected order. `id_mapping.tsv` reverses
mutation, sample and cluster codes and records native node numbers. The supplied
partition alone determines `inputs.params.json` clusters: native node 0 is the
empty artificial root and cluster index k maps to node k+1. Clusters emptied by
pre-run exclusions are dropped; `garbage` is always `[]`. `exclusions.tsv` and
`artifact.json` retain exclusions against the fixed canonical universe, count
clipped observations, compare PhyClone/CONIPHER exclusion sets, and hash every
export plus the canonical and frozen partition artifacts. Primary and oracle
exports read the frozen partition without reopening evaluation records. The
original noise-oracle qualification remains a historical unsupported record;
the separately declared amendment excludes truth noise and supplies a usable
partition. Existing frequency, PhyClone,
CONIPHER and clustervars sensitivity exports are unchanged.

Pair tables are TSV (optionally gzip), one row per unordered universe pair sorted
by permanent IDs. Columns `a_ancestor_b`, `b_ancestor_a`, `same_clone`, and
`separate_branches` plus `unresolved` sum to one. Unresolved mass is also split into
`unresolved_excluded`, `unresolved_lost_or_outlier`, `unresolved_run_failed`; the
semicolon-separated `unresolved_reason` names positive components. Rows identify
run, preprocessing mode, representative/native-support identity, denominator,
and normalization label. The default `unconditional_sample_counts` preserves
existing PhyClone rows byte-for-byte. CONIPHER's unique alternative set uses
`unweighted_unique_alternative_tree_fraction`, with one count per distinct tree
and the number of unique alternatives as denominator; it is not posterior support.
`weighted_pair_rows` accepts finite nonnegative tree weights summing to one within
1e-9 and requires a normalization label. Accepted floating-point normalization
drift is divided out. Pairtree uses `pairtree_documented_tree_probability`
(`prob = softmax(log(count) + llh)`); Orchard uses
`orchard_approximate_candidate_support` (`prob = softmax(llh)`). The adapter uses
the native probabilities and does not fit a new support distribution. Invalid
weights give `incomplete_uncertainty_extraction` while retaining the valid
representative. Seed variation and future count-bootstrap stability remain
separate quantities.
`cluster_forced` marks pairs supplied
in one indivisible input cluster. Summaries report resolved coverage over all pairs,
and separately over cluster-forced and inferred pairs. No biological state is
assigned to the artificial root or clone -1. Missing ensemble mass stays unresolved;
log likelihoods are never turned into posterior support by the adapter.

For `N` universe mutations, total coverage is
`sum(1 - unresolved) / choose(N, 2)`. Forced coverage uses only rows whose
`cluster_forced` flag is true: its denominator is their number, and its numerator
is their resolved mass. Inferred coverage uses every remaining universe pair:
`sum(1 - unresolved over non-forced rows) / (choose(N, 2) - forced_pairs)`.
These denominators retain pre-run exclusions. A zero denominator gives JSON null
coverage and `inferred_denominator_zero: true`. `inferred_retained_pairs` counts
non-forced pairs with some mass beyond `unresolved_excluded`;
`inferred_retained_denominator_zero: true` flags the absence of any such pair,
including a one-cluster export whose remaining universe pairs are all excluded.
It explains that situation without changing the fixed-universe coverage value.
These summary fields do not change pair-table columns or row bytes.

The CONIPHER_Noise estimated-mode qualification has 1,070 universe mutations,
374 pre-run exclusions, and 696 retained mutations, all in one input cluster.
Direct streaming recomputation of all nine saved representative/support tables
(PhyClone MAP, consensus and native support; CONIPHER default and alternatives;
Pairtree and Orchard representative and native support) gives identical counts:
`choose(1070, 2) = 571915` total pairs, `choose(696, 2) = 241860` forced pairs,
and `571915 - 241860 = 330055` inferred pairs. Every forced pair is resolved and
every inferred pair has unresolved `excluded` mass one. Thus forced coverage is
1, inferred coverage is `0 / 330055 = 0`, and total coverage is
`241860 / 571915 = 0.42289501062220786`. The retained inferred denominator is
zero. This is the specified coverage definition and a real single-cluster
collapse, not an adapter or scoring defect; the shared estimated partition
causes the same result in all four tools. Local evidence with hashes and counts
is `runs/noise_inferred_coverage_diagnosis.json`; all original pair tables and
qualification records were retained unchanged.
