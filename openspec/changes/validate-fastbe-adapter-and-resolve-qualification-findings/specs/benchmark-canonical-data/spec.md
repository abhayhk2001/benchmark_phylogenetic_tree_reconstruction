# Spec Delta

## Purpose

Provides a method-independent, validated representation of benchmark cases, covering observations, eligibility, provenance, separately held evaluation records, and labelled preprocessing, plus a common mutation-pair relationship table that every reconstruction adapter produces.

## ADDED Requirements

### Requirement: Shared cluster frequency matrix
One deterministic function SHALL derive a sample × cluster frequency matrix from the shared estimator's outputs and a declared partition only. Each cell is the unweighted mean observed CCF of the cluster's eligible members in that sample. It SHALL leave the estimator and every existing export byte-identical.

#### Scenario: Hand-calculated matrix
- **WHEN** a fixture with known member CCFs, including clipped members, is converted
- **THEN** each cell equals the hand-computed mean, and the clipped count is reported

#### Scenario: Cluster emptied by exclusion
- **WHEN** every member of a cluster is excluded
- **THEN** the cluster is dropped from the matrix, recorded as dropped, and its mutations stay unresolved `excluded` in the fixed universe

#### Scenario: Deterministic and isolated
- **WHEN** the function runs twice on the same inputs, or only evaluation fields are perturbed
- **THEN** the matrices are byte-identical

### Requirement: Oracle exclusion of truth-noise mutations
In synthetic-oracle mode only, mutations whose evaluation truth clone is `-1` SHALL be pre-run exclusions with the reason `oracle_truth_noise`. No other mode SHALL read the noise label.

#### Scenario: Noise-oracle export builds
- **WHEN** the CONIPHER_Noise synthetic-oracle export is prepared
- **THEN** its truth-noise mutations are unresolved `excluded` with reason `oracle_truth_noise`, the remaining mutations carry their true clusters, and the export no longer fails as `unsupported_input`

#### Scenario: Other modes unchanged
- **WHEN** estimated, clustervars-sensitivity or archived-study exports are regenerated
- **THEN** they are byte-identical to before

### Requirement: Inferred-pair coverage definition
Pair-table coverage SHALL be reported against the fixed universe, separately for cluster-forced and inferred pairs. The denominator of each SHALL be documented and checked by fixture.

#### Scenario: All retained mutations in one cluster
- **WHEN** every retained mutation of a case falls in one input cluster
- **THEN** inferred coverage is reported with a zero-or-undefined denominator flag rather than an unexplained 0.0000

#### Scenario: Regression fixture
- **WHEN** the CONIPHER_Noise estimated-mode coverage is recomputed by hand
- **THEN** it equals the reported value, or the defect is fixed and the affected reports are regenerated
