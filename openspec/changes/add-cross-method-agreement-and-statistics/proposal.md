# Proposal

## Why

Protocol §12.4 requires cross-method consensus: one vote per method per eligible mutation pair, with counts of 5/5 and 4/5 agreement and of discordant pairs, the pairs that combine strong within-method stability with cross-method agreement, and an optional equal-method stability summary. It also asks whether shared assumptions produce shared errors against simulated truth (RQ4). No code does any of this.

Protocol §18 and §5.5 add statistical requirements that `evaluate.py` does not yet meet:

- explicit balanced weights across generator families and strata;
- separate reporting by dataset, generator and difficulty stratum;
- multiplicity correction for prespecified hypothesis tests.

`evaluate.aggregate` currently weights tumours equally within one call and has no correction.

## What Changes

- **New `scripts/agreement.py`.**
  - Takes the five methods' pair tables for one case, either all representatives or all consensus selections, never mixed.
  - Computes each method's winning state per pair. Unresolved stays unresolved and casts no vote.
  - Writes a per-pair agreement table: the vote count for each state, the number of methods resolved, and the agreement class (`all_five`, `four_of_five`, `discordant`, `insufficient_votes`).
- **Stable-and-agreed set.** Pairs where the agreed state also has resampling support ≥ τ within each agreeing method. τ is a prespecified threshold (design D2).
- **Equal-method stability summary.** The mean of the five methods' resampling-support vectors with weight 1/5 each, labelled `equal_method_stability`. Pooling returned trees across methods is not allowed.
- **Shared-error analysis (D1 only).** For pairs whose agreed state is wrong against truth, count how many methods share the error, split by generator family and stratum. Scored per tumour and aggregated by tumour bootstrap.
- **Agreement as a support source.** The agreement fraction can be scored with the existing accuracy-coverage machinery under the label `method_agreement`. It is never described as a probability (§10).
- **`evaluate.py` statistics.**
  - A stratified aggregate with explicit weights declared in a manifest: equal weight per primary generator family, robustness strata reported only separately.
  - A Holm–Bonferroni correction over a prespecified hypothesis list.

## Capabilities

### New Capabilities

- `benchmark-cross-method-agreement`: per-pair method votes, agreement classes, stable-and-agreed set, equal-method stability summary and shared-error analysis.
- `benchmark-statistical-analysis`: balanced stratified aggregation and multiplicity correction.

### Modified Capabilities

None.

## Impact

- **Code:** new `scripts/agreement.py`; `scripts/evaluate.py` gains `aggregate_stratified` and `holm`; new tests and hand-computed fixtures.
- **Manifests:** new `manifests/analysis_plan.json` with the weights, τ, the hypothesis list and the α level. It is hash-locked before any main-phase scoring.
- **Dependencies:** consumes pair tables from existing runs and from `wire-bootstrap-and-consensus-execution`. Development uses fixtures and qualification outputs. Numbers from qualification stay in ignored smoke roots.
- **Out of scope:** figures (see `add-figures-tables-and-reproduction`) and D3 references (see `add-biopsy-subsampling-and-d3-cohort`).
