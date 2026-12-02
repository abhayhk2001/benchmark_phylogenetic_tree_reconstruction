# Spec Delta

## Purpose

Aggregates count-bootstrap representatives into resampling support and selects, by a prespecified rule, an existing reconstructed tree as each method's consensus representative (protocol §12.3), with a common original-evidence fit check.

## ADDED Requirements

### Requirement: Resampling-support aggregation
For each method and case, the system SHALL aggregate the §11.2 representative tree from each of the B count replicates, with equal weight 1/B, into a four-state pair table labelled `count_bootstrap_replicates`. Failed replicates SHALL contribute `run_failed` unresolved mass.

#### Scenario: Failed replicate
- **WHEN** 1 of 4 replicates failed and the other 3 place mutations a and b in the same clone
- **THEN** `same_clone = 0.75` and `unresolved_run_failed = 0.25`

### Requirement: Consensus candidate pool
The candidate pool SHALL contain the method's B replicate representatives, its native candidates on the original input, and its original-input representative. It SHALL never contain a tree built by combining edges or relations across trees. It SHALL never contain another method's trees.

#### Scenario: Singleton-output method
- **WHEN** the method is fastBE
- **THEN** the pool contains the replicate representatives and the original best-fit tree only

### Requirement: Conditional pairwise-support score
Each candidate T SHALL be scored as the sum, over pairs T resolves, of the support for T's relation divided by that pair's resolved fraction. Pairs that are fully unresolved, or that T leaves unresolved, SHALL contribute 0. The highest score SHALL be selected. Ties SHALL go to the original-input representative, then native order, then the lowest replicate index. The rule SHALL be labelled `unresolved_rule = conditional_resolved`.

#### Scenario: Hand-computed selection
- **WHEN** the fixture ensemble and pool from `tests/fixtures/consensus/` are scored
- **THEN** the selected tree and every score equal the hand-computed values

#### Scenario: Tie
- **WHEN** a replicate representative and the original-input representative have equal scores
- **THEN** the original-input representative is selected

### Requirement: Original-evidence fit check
Every pool tree SHALL be refit to the original counts with one common binomial sum-rule fitter, over the mutations that every pool tree resolves. The selection record SHALL report the consensus and native-representative log-likelihoods and the consensus rank. It SHALL set `fit_flag = below_pool_median` when the consensus ranks below the pool median, or `not_assessable` when the common set is empty. The flag SHALL NOT change the selection.

#### Scenario: Poor fit
- **WHEN** the selected tree ranks below the pool median
- **THEN** it remains selected and `fit_flag = below_pool_median`

### Requirement: Comparable consensus output
The selected tree SHALL be written as a single-tree pair table that the existing scorer accepts. Representative and consensus summaries SHALL be scored by the same metrics.

#### Scenario: Scoring
- **WHEN** `evaluate.score_pairs` is run on the consensus table and on the representative table of the same case
- **THEN** both succeed with identical universes and denominators

### Requirement: Deferred unresolved-pair sensitivities
The documentation SHALL record three labelled alternatives to the primary rule, to be analysed later without selection by outcomes: zero support (`unconditional`), threshold drop at unresolved fraction > 0.5 (`drop_above_0.5`), and resolved-fraction weighting (`weight_resolved`).

#### Scenario: Recorded alternatives
- **WHEN** `docs/consensus_selection.md` and protocol §12.3 are read
- **THEN** all three alternatives and the primary rule label appear
