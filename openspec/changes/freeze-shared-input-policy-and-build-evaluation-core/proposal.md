# Proposal

## Why

All five adapters are qualified on emulation, and the four active changes are blocked only on native x86-64 pilots and the licence replies. Two gaps are not host-bound, and both must close before native compute is spent.

**1. The open input-policy decisions are distorting the qualification inputs.** Protocol §20 gate 5 left two questions open: one-copy versus multiplicity-aware estimation, and fractional-CN handling. Measured on the saved artifacts:

- **The fractional-CN exclusion removes subclonal structure, not random noise.** In CONIPHER_Noise LTXSIM001 it excludes 374 of 1,070 mutations (`unsupported_cn`). That removes every member of 10 of the 12 truth clusters. Only the clonal cluster (654 of 854 retained) and one other survive.
  - Once truth noise is excluded, the oracle input has a single cluster. Inferred coverage is therefore 0 in both modes, for all five tools.
  - The change that reported this called the 0.0000 "a real single-cluster collapse, not an adapter defect". That holds for the coverage arithmetic. The collapse itself is caused by our eligibility rule.
  - In CONIPHER-clean LTXSIM001, a primary-family case and the representative pilot case, 182 of 972 mutations are excluded. Subclones are hit hardest (for example, 13 of 23 in cluster 24), and the clonal cluster loses none.
  - The archived PhyClone inputs for the same cases keep these mutations, with allele-specific CN rounded to integers (2.21/1.79 → 2/2). The archived CONIPHER inputs keep the fractional values.
  - This is the filtering bias that protocol §19 warns against.
- **The one-copy estimator is wrong for a large share of mutations, and only comparators pay for it.**
  - Truth `MUT_CN > 1` holds for 49% of mutations in CONIPHER_Noise LTXSIM001 and 30% in CONIPHER-clean LTXSIM001. These cases have ploidy around 4.6 and purity 0.28.
  - Under the one-copy formula, 31–56% of observations are clipped at CCF 1 in the CONIPHER-family, CN-error, FS-CRP and HGSOC cases. Part of this is sampling noise around CCF 1 for clonal mutations; the remainder is systematic over-estimation where `m > 1`.
  - PhyClone takes major/minor CN and handles genotype multiplicity internally. CONIPHER (`MUT_COPY`, CCF), Pairtree/Orchard (ω) and fastBE (CCF matrix) consume our estimate. The shared estimator therefore puts the comparators at a disadvantage, which the focal-method fairness rule (§1.4) does not allow.

The pilot's representative case is CONIPHER-clean LTXSIM001, which both decisions affect. Running the 134 native pilot jobs first would mean timing inputs that are about to change.

**2. No evaluation layer exists.** The truth tree is loaded into evaluation records, but nothing converts it into mutation-pair truth or scores a pair table. §13 (ancestral P/R/F1, pairwise Brier, accuracy versus coverage, calibration) and the D2 restricted-reference rules (§6.3) are prerequisites for Phases 4–5. They can be built and validated on fixtures now, independently of the host.

## What Changes

- **Common integer CN projection.**
  - Fractional allele-specific CN becomes `floor(x + 0.5)` per allele, followed by a major ≥ minor reorder.
  - The projection is explicit and labelled `cn_projection = nearest_integer`, and the original values are kept in provenance.
  - One projection feeds every tool, so all methods receive identical CN.
  - Rows still fail validation on non-numeric, negative or zero-total CN.
  - The current exclusion rule is kept as the labelled sensitivity `cn_policy = exclude_fractional`.
- **Multiplicity-aware estimator.**
  - Each mutation/sample gets `m = clamp(round(mut_copy), 1, major_cn)`, `ccf = min(1, mut_copy / m)` and `ω = m·p / (p·CN_t + (1 − p)·CN_n)`.
  - The value of `m` is recorded per mutation/sample.
  - The one-copy estimator stays byte-identical and becomes the labelled sensitivity `estimator = one_copy`. It matches the archived benchmark's convention.
  - Both estimators remain pure functions of observations, so the same code runs inside count-bootstrap replicates.
- **Input-policy panel and requalification.**
  - A new hashed manifest declares the policy (`input-policy-v2`). It records which frozen-panel case/mode inputs change and re-derives them under a new artifact root. Frozen panels and existing artifacts are never edited.
  - Affected outcomes are re-run on emulation for all five tools, as additive outcomes.
  - The native pilot tasks in the four active changes are re-pointed to v2 inputs.
- **Reference relationships.** Evaluation-only code produces mutation-pair truth tables:
  - **D1:** from truth trees, with an explicit `undefined` state for truth-noise/clone −1 mutations and for mutation-loss pairs that have no single historical interpretation.
  - **D2:** from the HGSOC reference, restricted to reference-supported mutations, with each relationship labelled directed or co-occurrence-only.
- **Evaluation metrics.** One library scores any pair table against a reference table over the fixed universe. It computes:
  - ancestral precision, recall and F1, with defined empty-set behaviour;
  - the four-state pairwise Brier score as complete-case plus coverage;
  - accuracy versus coverage at 0.50, 0.70, 0.90 and 0.95;
  - prespecified calibration bins.

  Results are stratified by cluster-forced and inferred pairs. They are aggregated within tumour, with tumour-level bootstrap intervals and paired method differences. Tests cover it with hand-computed fixtures.
- **No-peeking rule.** Metric code runs on qualification artifacts only as an end-to-end smoke test, with outputs held locally. Reports never publish comparative accuracy from qualification cases.

## Capabilities

### New Capabilities

- `benchmark-reference-relationships`: evaluation-only mutation-pair reference tables (D1 simulated truth, D2 restricted reference), the `undefined` state, and separation from method inputs.
- `benchmark-evaluation-metrics`: scoring of pair tables against reference tables: ancestral P/R/F1, Brier, accuracy–coverage, calibration, stratification, tumour-level aggregation and intervals.

### Modified Capabilities

None in `openspec/specs/`. ADDED-only deltas extend two capabilities introduced by the active, unarchived changes:

- `benchmark-canonical-data`:
  - ADDED common integer CN projection;
  - ADDED multiplicity-aware frequency and read-probability estimator;
  - ADDED labelled input-policy sensitivities.
- `benchmark-pilot-readiness`:
  - ADDED input-policy panel;
  - ADDED pilot input supersession.

Requirement names are new, so the deltas sync in any archive order.

## Impact

- **Code:**
  - `scripts/load_cases.py` (CN projection with provenance);
  - `scripts/derived_inputs.py` (new estimator function; `estimate`/`omega` unchanged);
  - the exporters in `conipher_adapter.py`, `morris_adapter.py`, `fastbe_adapter.py` and `phyclone_preprocess.py` (a policy argument; the default path stays byte-identical);
  - new `scripts/input_policy_panel.py`, `scripts/reference_pairs.py` and `scripts/evaluate.py`, with tests and fixtures;
  - new docs `docs/input_policy.md` and `docs/evaluation_metrics.md`, plus report `reports/input_policy_amendment.md`.
- **Data:** v2 canonical/derived artifacts sit under new git-ignored roots. Restricted D3 data stays local.
- **Protocol:** §9.2, §13 and Phase 1 gate 5 are updated from measured evidence.
- **Dependencies:** the four active changes stay active. Their native tasks execute on v2 inputs once this change's panel exists. Archive this change after them.
- **Out of scope:**
  - native pilots and the settings freeze (existing changes);
  - B and tumours per cell;
  - fresh simulation grid and the pearsim `G=0` fix;
  - count bootstrap, biopsy subsetting, the D3 cohort export;
  - cross-method consensus and representative-versus-consensus selection (§12.3);
  - the recommended-workflow experiment;
  - figures.
