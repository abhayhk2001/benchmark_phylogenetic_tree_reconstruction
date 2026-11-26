# Design

## Context

The motivation is in proposal.md (Why). This section covers only the current state.

**Reused from the active changes:**

- canonical cases under `data/canonical/<panel-id>/`, with separate `evaluation/evaluation.json` holding `truth_tree` as networkx node-link JSON with `nodes[].snvs` and `edges[].parent/child`;
- frozen bundle-1 partitions;
- the `scripts/canonical.py` pair-table contract (four states plus `unresolved`, split into `excluded`, `lost_or_outlier` and `run_failed`, with a `cluster_forced` flag and a normalization label);
- `scripts/derived_inputs.py` `estimate`/`omega` (one copy);
- the five exporters and runners;
- `manifests/qualification_amendments.json` as the pattern for an additive panel that hashes the frozen panels.

**Measured input facts** (saved artifacts, 2026-11-23):

| Case | Universe | `unsupported_cn` mutations | Clipped obs (one copy) | Truth `MUT_CN > 1` mutations |
|---|---:|---:|---:|---:|
| CONIPHER_Noise LTXSIM001 | 1,070 | 374, emptying 10 of 12 truth clusters | 1,769 / 3,210 | 522 |
| CONIPHER-clean LTXSIM001 | 972 | 182, subclone-skewed; clonal cluster 0 | 1,255 / 2,916 | 289 |
| CN-error LTXSIM001 (all levels) | 972 | 0, because the archive already uses integer CN | ~1,255 / 2,916 | — |
| FS-CRP loss | 600 | 0 | 1,496–1,655 / 4,800 | genotype `g_v` encodes multiplicity |
| HGSOC p2/p3/p9 | — | 0 | 37–56% of observations | — |
| Pearsim | — | 0, diploid with ω = 0.5 | 0–0.3% | 0 |

**Truth sources:**

- **Pearsim, CONIPHER family, CN-error:** `truth_tree` together with the truth `CLUSTER`.
- **FS-CRP:**
  - `ground_truth/tree.json`;
  - `loss_dict.json`, keyed by clone, with `lost_at` and `snvs`;
  - genotypes `g_v` in `data.tsv`.
- **HGSOC:**
  - `ground_truth/tree.json`;
  - `results.tsv`, which lists clusters for all 20,240 observations.

  The archive does not itself mark which mutations are single-cell supported. Task 4.2 must establish this.

## Goals / Non-Goals

**Goals:**

- Every tool receives the same integer CN and the same observation-only frequency/ω estimate.
- Earlier artifacts stay reproducible byte-for-byte under their old labels.
- One validated scorer serves every later phase.

**Non-Goals:**

- Inferring CN, purity or multiplicity jointly with the tree.
- Modelling subclonal CN mixtures.
- Any fitted or truth-informed input.
- Publishing comparative accuracy.

## Decisions

### D1. Integer projection, not exclusion, for fractional CN (primary)

The projection is `floor(x + 0.5)` per allele, after which the alleles are reordered so major ≥ minor.

| Outcome | Handling |
|---|---|
| Projected total is 0 | Existing `zero_total_cn` exclusion |
| Projected `major_cn` is 0 | Existing PhyClone `major_cn == 0` pre-run exclusion |
| Non-numeric or negative value | Validation error, as now |

Provenance records `cn_projection: nearest_integer` and the original strings. The labelled sensitivity `exclude_fractional` reproduces the current behaviour byte-for-byte.

**Why not the alternatives:**

- **Exclusion:** it removes whole subclones in a non-random way (Context table). That breaks §19 and turns a primary-family case into a single-cluster case.
- **Passing fractional CN only to CONIPHER:** the tools would then see different CN, which breaks §9.2's same-evidence rule, and PhyClone cannot accept it.
- **Rounding total CN only:** major/minor still have to be chosen for PhyClone.

The archive itself used integer CN for PhyClone. Protocol §9.2 forbids *silent* rounding. This projection is declared, labelled and reversible from provenance, so the protocol text is amended to say so.

### D2. Multiplicity-aware estimator (primary); one copy as sensitivity

Notation, for each mutation/sample:

- `p`: purity;
- `CN_t`: major + minor;
- `CN_n`: normal CN;
- `vaf`: alt / depth.

The estimator computes, in order:

1. `mut_copy = vaf · (p·CN_t + (1 − p)·CN_n) / p` (unchanged);
2. `m = clamp(floor(mut_copy + 0.5), 1, major_cn)`;
3. `ccf = min(1, mut_copy / m)`;
4. `ω = min(1, m·p / (p·CN_t + (1 − p)·CN_n))`.

Measured zero-alt observations give `m = 1` and `ccf = 0`. `m` is per mutation/sample, which follows TRACERx/CONIPHER practice. A mutation-level consensus `m` is rejected because it would couple samples and move the frequency estimate away from a pure per-observation function. Clipping counts are reported for `ccf` and `ω` separately.

**Why not the alternatives:**

- **One copy as primary:** CN-amplified mutations are systematically biased high, and only the comparators absorb that bias, because PhyClone enumerates genotypes internally.
- **Truth `MUT_CN`:** it leaks truth.
- **A fitted multiplicity model, such as tree-constrained correction:** §7.3 rules out tree-derived corrections.

**Downstream effect on each tool:**

| Tool | Input taken from the estimate |
|---|---|
| CONIPHER | `MUT_COPY` = `mut_copy`, `CCF_OBS` = `CCF_PHYLO` = `ccf` |
| Pairtree/Orchard | ω |
| fastBE | cluster mean of `ccf` |

### D3. Input-policy panel and new artifact roots

`manifests/input_policy_v2.json` records:

- the SHA-256 of every frozen panel and of the amendment panel;
- the policy `{cn_projection: nearest_integer, estimator: multiplicity_aware}`;
- the two labelled sensitivities;
- for each frozen case/mode, whether canonical, partition or tool inputs change.

v2 data is written to `data/canonical-v2/` and `data/derived-v2/`. Old roots are never rewritten.

Estimated-mode partitions are re-clustered only where the set of eligible mutations changes. Oracle partitions are rebuilt from truth for the newly retained mutations. The panel lists the requalification outcomes:

- every frozen case/mode whose tool input bytes change;
- the CONIPHER_Noise and CN-error amendment cases.

These are executed for all five tools under the harmonized 900 s / 300 s caps.

### D4. Pilot supersession

Pilot cases and variants stay as declared in their frozen panels. Only the input artifact is swapped, to v2.

The input-policy panel records the supersession. Each runner's `pilot` command gains `--input-policy v2` and refuses to start if the input hash does not match the v2 panel. The four active changes keep their unchecked native tasks; a short note in each tasks.md points them to v2.

### D5. Reference tables are evaluation-only

`scripts/reference_pairs.py` reads only `evaluation/` records and ground-truth files. It writes `data/reference/<panel-id>/<reference-id>/pairs.tsv.gz` with the same row keys and ordering as method pair tables, plus a `state` column:

- `a_ancestor_b`, `b_ancestor_a`, `same_clone` or `separate_branches`;
- `undefined`, which carries an `undefined_reason`:
  - `truth_noise`: truth clone −1 or no node;
  - `mutation_loss`: the pair involves a mutation lost on the path that decides the relation;
  - `not_in_reference`: D2 mutations outside the supported subset.

No exporter may import the module. The existing leakage test is extended to check this.

For D2, each reference relationship also carries `evidence = directed | co_occurrence_only`. Co-occurrence-only pairs are scored only for the same-lineage versus separate-branches distinction, never for direction (§6.3).

### D6. Scoring semantics

The inputs are a method pair table and a reference table over the same fixed universe. Pairs whose reference state is `undefined` are counted and dropped from every metric's denominator. They still count in method-side coverage.

| Metric | Definition |
|---|---|
| Ancestral P/R/F1 | Over ordered pairs `(a, b)` with mass on "a ancestor of b". Predicted mass is the expected count (`sum a_ancestor_b` mass), so representative 0/1 tables and support tables share one formula. Unresolved mass counts as not predicted. Empty cases: no true and no predicted pairs gives F1 = 1 and `empty_both: true`; otherwise an undefined precision or recall is null with a flag, and never 0. |
| Brier (four states) | `Σ_k (p_k − y_k)²` over complete-case pairs (`unresolved == 0`). Reported with complete-case coverage and the count of partially unresolved pairs. There is no renormalization or imputation. |
| Accuracy vs coverage | At t ∈ {0.50, 0.70, 0.90, 0.95}, a pair is supported if its maximum state mass ≥ t. The table reports supported fraction over defined pairs, accuracy (argmax = truth) among supported pairs, and contributing tumours. |
| Calibration | Ten fixed equal-width bins on the maximum state mass, giving mean support against observed accuracy. |
| Stratification | Every metric is computed for all pairs, cluster-forced pairs and inferred pairs. |

Aggregation and intervals:

- Metrics are first computed within each tumour and then averaged across tumours with equal weight.
- Intervals come from a tumour-level percentile bootstrap: 2,000 resamples, seed fixed in the manifest.
- Paired method differences use the same resampled tumours.
- D2 is never pooled across patients (§18).

### D7. No-peeking guard

`evaluate.py` writes comparative summaries only under `runs/`, which is git-ignored. Report generators in this change emit only metric-correctness evidence: fixture results and smoke-run completion counts. A unit test fails if `reports/` contains a per-method accuracy value for a qualification case.

## Risks / Trade-offs

- **Nearest-integer rounding misstates subclonal CN** (for example, 1.5 → 2) → The `exclude_fractional` sensitivity stays available, and per-case counts of projected observations are reported. Subclonal-CN modelling is out of scope for every tool's input.
- **Per-sample `m` can flip between samples near half-integers** → The number of mutations with sample-inconsistent `m` is reported. This is accepted as observation-level noise.
- **Under the TRACERx simulator, ω can exceed 1 before the cap** → Clipped-ω counts are reported, and the cap matches Pairtree's validation.
- **Requalification changes reported coverage for earlier outcomes** → v2 outcomes are additive and labelled. Original and amendment counts are unchanged.
- **HGSOC may lack a machine-readable supported subset** → Task 4.2 stops and records the limitation. D2 is then labelled `study_reference` concordance, not validation (§6.4), and the protocol is amended.
- **Bootstrap over a few tumours gives wide or degenerate intervals** → Intervals are reported with the tumour count. Fewer than five tumours triggers `interval: not_reported`.

## Migration Plan

1. Land D1 and D2 behind explicit policy arguments, keeping the defaults byte-identical.
2. Generate the v2 panel and roots.
3. Requalify on emulation.
4. Re-point the pilots.

Rollback means selecting policy v1. Nothing old is deleted.
