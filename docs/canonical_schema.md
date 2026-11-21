# Canonical benchmark cases

`data/canonical/<panel-id>/` contains `metadata.json`, `observations.jsonl`, and
separate `evaluation/evaluation.json`. All are local, git-ignored data. Loaders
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
Fractional CN is never rounded. Missing CN/purity needs an explicit exclusion
reason. Missing observations carry null counts/depth. Measured alt=0 remains zero.
Duplicate observation keys and ambiguous identifier/segment joins are errors.

Truth trees, true partitions/frequencies, noise labels, and reference reconstructions
belong only in evaluation records. `canonical.input_bytes` uses an explicit allowlist
for both estimated clusterer and PhyClone inputs: mutation_id, sample_id, ref_counts,
alt_counts, major_cn, minor_cn, normal_cn, tumour_content (purity), chrom. Native
PhyClone retains permanent IDs; `id_mapping.tsv` documents those identity mappings.
Primary exporters never open evaluation records. Only `synthetic-oracle` reads the
true partition; it never reads true frequencies for prevalence or loss modelling.

Preprocessing modes are `estimated-pyclone-vi`, `synthetic-oracle`,
`archived-hgsoc-study`, and `clustervars-sensitivity`. Each derived directory has
an `artifact.json` labelling every file with its mode and SHA256, the selected
samples, upstream canonical hashes, clustering settings, execution record, and
cluster-prevalence source. Missing-sample and major-CN-zero exclusions occur before
clustering, are retained in `exclusions.json`, and remain in the universe.

Pair tables are TSV (optionally gzip), one row per unordered universe pair sorted
by permanent IDs. Columns `a_ancestor_b`, `b_ancestor_a`, `same_clone`, and
`separate_branches` plus `unresolved` sum to one. Unresolved mass is also split into
`unresolved_excluded`, `unresolved_lost_or_outlier`, `unresolved_run_failed`; the
semicolon-separated `unresolved_reason` names positive components. Rows identify
run, preprocessing mode, MAP/consensus/native-support identity, sample-count
denominator, and unconditional normalization. `cluster_forced` marks pairs supplied
in one indivisible input cluster. Summaries report resolved coverage over all pairs,
and separately over cluster-forced and inferred pairs. No biological state is
assigned to the artificial root or clone -1. Missing ensemble mass stays unresolved;
log likelihoods are never turned into posterior support by the adapter.
