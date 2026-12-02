# Spec Delta

## Purpose

Reproducible biopsy-subset experiments (protocol §15, RQ5).

## ADDED Requirements

### Requirement: Subset manifest
For each eligible tumour and declared size k, the manifest SHALL enumerate all subsets when C(n, k) ≤ 20 and otherwise list 20 distinct subsets drawn with a seed from the `biopsy-subset` namespace. The manifest SHALL be hash-locked, and runners SHALL refuse a subset absent from it.

#### Scenario: Small tumour
- **WHEN** a tumour has 5 eligible biopsies and k = 2
- **THEN** all 10 subsets are listed

#### Scenario: Determinism
- **WHEN** the manifest is regenerated
- **THEN** it is byte-identical

### Requirement: Fixed universe in subset cases
A subset case SHALL keep its parent's mutation universe. A mutation with no measured observation in the retained samples SHALL be flagged `absent_in_subset`, and its pairs SHALL be unresolved.

#### Scenario: Private mutation
- **WHEN** a mutation is observed only in a sample that was not retained
- **THEN** it stays in the universe with `absent_in_subset` and its pairs count against coverage

### Requirement: Labelled preprocessing versions
Subset runs SHALL be labelled `common-cluster` or `available-data`. Available-data runs SHALL re-cluster using retained samples only and SHALL NOT read full-data partitions or published PhyloCCFs.

#### Scenario: Leakage guard
- **WHEN** the available-data writer is run under the leakage test
- **THEN** it opens no full-data partition file and no published CCF table

### Requirement: Single-biopsy compatibility
A single-biopsy smoke test SHALL run each method once. A method that cannot accept one sample SHALL be recorded as `unsupported_input`, separately from failed executions.

#### Scenario: Unsupported method
- **WHEN** a method rejects a one-sample input
- **THEN** its outcome is `unsupported_input`, not `run_failed`

### Requirement: Subset stability
For each pair and size k, stability SHALL be the fraction of subsets whose winning state equals the full-data state, with unresolved counted as 0. The resolved fraction SHALL be reported alongside. Summaries SHALL be computed within patient before cohort aggregation.

#### Scenario: Unresolved subset
- **WHEN** a pair is unresolved in 5 of 20 subsets and matches in the other 15
- **THEN** stability is 0.75 and the resolved fraction is 0.75
