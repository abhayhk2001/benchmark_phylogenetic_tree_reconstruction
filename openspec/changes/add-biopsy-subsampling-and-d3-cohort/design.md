# Design

## Context

- `load_d3.py` and `load_d3.R` already apply `data/canonical/D3-selection-rule.json`: raw counts; a unique overlapping SCNA segment; integer CN with `major_cn > 0`; one ACF per sample; regions with more than 50% supported loci. The loader stops after the first tumour in lexicographic order with at least four regions.
- `reports/d3_eligibility.md` records 169 patients with at least four eligible regions in one tumour.
- `canonical.write_case` and `read_case`, `derived_inputs`, `phyclone_preprocess` (PyClone-VI) and the five adapters operate on any canonical case.
- `reference_pairs.py` builds truth tables for D1 and `study_reference` tables for D2, with `evidence` and `reason` columns.

## Goals / Non-Goals

**Goals:**

- Subsets are reproducible from the manifest.
- Full-data information never leaks into available-data runs.
- No D3 identifier appears in tracked files.

**Non-Goals:**

- New eligibility rules for D3.
- Requesting the restricted raw sequencing data (EGA).
- Substituting another cohort (§7.6).

## Decisions

### D1. Subset sizes and the sampling rule

The sizes are k ∈ {2, 4, 8} plus every other k with 2 ≤ k < n where n ≥ 10, limited to k ∈ {2, 4, 8, 12, 16}. When C(n, k) ≤ 20, all subsets are enumerated in sorted sample order. Otherwise 20 distinct subsets are drawn with `numpy.random.default_rng(seed)`, where `seed = hash("biopsy-subset", case_id, k)`. The draw is rejection-free: a random permutation of all combinations when C(n, k) ≤ 10,000, and repeated sorted draws with deduplication otherwise. Seeds are disjoint from every other namespace, which is checked by test.

### D2. Universe and missing evidence

A subset case keeps the parent's mutation universe. A mutation with no measured observation in the retained samples gets `excluded_reason = absent_in_subset`. It stays in the universe and its pairs are unresolved. This keeps pair coverage comparable across k, so coverage is a reported outcome rather than a hidden filter.

### D3. Preprocessing versions

- `common-cluster`: the partition is the full-data `estimated-pyclone-vi` partition restricted to retained mutations. The metadata states that it uses information from biopsies that were not retained.
- `available-data`: PyClone-VI re-runs on the retained samples with the same settings and seed rule as the full-data run.

Only `common-cluster` may read full-data clusters. Both versions exclude TRACERx PhyloCCFs from preprocessing (§15.2). The leakage tests cover the subset writer and both preprocessing modes.

### D4. D3 panel scope — open decision for the user

Proposal: include all eligible tumours (about 169) for full-data runs. For subsampling, prespecify a stratified subset if the native pilot timing makes the full set infeasible. Strata: histology (LUAD, LUSC, other) × region count (4–5, ≥6). The draw is seeded and made before any comparative result is inspected. The exact number waits for the native pilot timing; the code takes it from the panel manifest.

### D5. References

- `published_reference`: from each tumour's default tree in `phylogenetic_trees.rds`, mapped to canonical mutation ids through the same key join as the loader. Mutations that cannot be mapped are reference-undefined, with reason `not_in_published_tree`.
- `full_data_<method>`: the method's full-data representative pair table, with its winning states as the reference.

All D3 references carry `kind = reference_hypothesis` and a `depends_on` field. The published reference has `depends_on = conipher`. The scorer labels results `reference_concordance`.

### D6. Stability metric

For a pair p, tumour t and size k, `stability = mean over subsets s of 1[winner_s(p) = winner_full(p)]`. Unresolved in s counts as 0, and `resolved_fraction` is reported alongside. The tumour value is the mean over pairs that are defined in the full data. Values are summarised within patient, then aggregated over patients by the existing tumour bootstrap.

## Risks / Trade-offs

- The run count grows as tumours × sizes × 20 × 5 methods × 2 versions. D4 keeps it bounded, and the panel manifest makes the count explicit before any run.
