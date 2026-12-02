# Proposal

## Why

Protocol §12.3 requires choosing a single common representative as an *existing* reconstructed tree that best agrees with the ensemble's pairwise support. The rule must be fixed in advance and its fit checked against the original evidence. Building a tree by voting on edges is forbidden. The candidate pool, score, handling of unresolved pairs, tie-break and validation are not defined, and nothing aggregates replicate representatives into resampling support. RQ3 (consensus versus a single reported tree) needs both. The user decided the rule on 2026-11-30, and this change records it with its reasons and with the unresolved-pair alternatives kept for later.

## What Changes

- **Resampling-support table.** For each method and case, the §11.2 representative tree from every count replicate enters the existing `canonical.pair_rows` with `count = 1` and `denominator = B`. Failed replicates stay as `run_failed` mass. Normalisation is labelled `count_bootstrap_replicates`.
- **Consensus selection rule** (per method only):
  - **Pool:** the B replicate representatives, plus the method's native candidates on the original input, plus the original-input representative.
  - **Score:** the sum over pairs of the support for the tree's own relation. Support is conditional on the replicates where that pair is resolved.
  - **Tie-break:** original-input representative first, then native order, then replicate index.
- **Original-evidence validation.** One common, method-independent fitter refits every pool tree to the original counts using binomial likelihood under the tree sum rule. The chosen tree's fit is reported next to the native representative's. The chosen tree is **flagged, never rejected**, when it ranks below the pool median.
- **Deferred sensitivities recorded:** three alternative treatments of unresolved pairs, kept for later analysis.
- **Comparable output.** The chosen tree is written as a single-tree pair table, so the existing `evaluate.py` metrics compare representative and consensus summaries the same way (§12.3).
- **Protocol §12.3** records the rule, the reasons and the deferred alternatives.

## Capabilities

### New Capabilities

- `benchmark-consensus-selection`: resampling-support aggregation, the prespecified selection of an existing consensus tree, the common original-evidence fit check, and the deferred unresolved-pair sensitivities.

### Modified Capabilities

None.

## Impact

- **Code:**
  - new `scripts/consensus.py` (aggregation, pool, score, tie-break, fitter, outputs);
  - `tests/test_consensus.py` with hand-computed fixtures.
  - The existing `canonical.pair_rows`, `canonical.validate_tree`, the adapters' native candidate extraction and `evaluate.score_pairs` are reused.
- **Docs:** `docs/consensus_selection.md` and protocol §12.3.
- **Dependencies:**
  - It consumes run outputs from `add-count-bootstrap-resampler`, but it is developed and tested on fixtures and on that change's emulated smoke outputs.
  - Production needs the locked uncertainty panel.
- **Out of scope:**
  - Cross-method consensus, which stays as pair-level votes (§12.4).
  - Native consensus outputs, such as PhyClone's, which are evaluated separately within their method (§12.3).
  - Publishing comparative accuracy from qualification or smoke cases (no-peeking rule).
