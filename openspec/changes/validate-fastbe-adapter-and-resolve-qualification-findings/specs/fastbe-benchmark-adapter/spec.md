# Spec Delta

## Purpose

Runs pinned fastBE under declared settings on the shared cluster frequency matrix, validates its native outputs, classifies failures, and exports its single best-fit tree as mutation-pair relationships comparable with the other four adapters.

## ADDED Requirements

### Requirement: fastBE declared configuration
Every fastBE run SHALL pass the root column (`-f`), thread count (`-t`) and output prefix (`-o`) explicitly, through the controlled execution wrapper, with the settings, allocation, pinned identity and input hashes recorded.

#### Scenario: Undeclared setting rejected
- **WHEN** a fastBE command lacks `-f` or `-t`, or carries a setting absent from the panel manifest
- **THEN** the runner refuses to start it and records nothing as a result

#### Scenario: Reuse requires identical inputs
- **WHEN** a prior run exists whose input hashes, settings, pinned identity or allocation differ from the request
- **THEN** the runner refuses to reuse it

### Requirement: fastBE root-column convention
The fastBE input SHALL place a synthetic root at column 0, with the value and frequency scale resolved from the pinned source and frozen in the fastBE panel before any qualification run. Cluster k SHALL map to column k + 1.

#### Scenario: Root decision frozen
- **WHEN** a fastBE export is written
- **THEN** its root value and scale equal the frozen panel decision, and `id_mapping.tsv` records every cluster-to-column mapping

#### Scenario: Archived convention differs
- **WHEN** the export is cross-checked against an archived input that uses a 0.0 VAF-scale dummy root
- **THEN** the difference is reported as explained by formula, not as an identity difference

### Requirement: fastBE native output validation
A fastBE run SHALL be validated only when it exits with status 0 and its tree and JSON outputs exist and form one rooted tree over the declared nodes.

#### Scenario: Valid tree
- **WHEN** the adjacency list covers nodes 0..K once each, rooted at column 0, with no cycles
- **THEN** the run is validated and mapped to a canonical tree whose root carries no mutations

#### Scenario: Malformed output
- **WHEN** the adjacency list contains a cycle, a duplicate edge, an unknown node, or omits a declared cluster
- **THEN** the run is classified `invalid_output` and its partial artifacts are retained

### Requirement: fastBE failure classification
fastBE failures SHALL use the same classes as the other adapters, and a non-zero exit SHALL be a failure even when output files exist.

#### Scenario: Timeout
- **WHEN** a fastBE run exceeds its declared cap
- **THEN** it is classified `timeout` with the limit and elapsed time recorded

#### Scenario: Non-zero exit with outputs
- **WHEN** fastBE exits non-zero but writes a tree
- **THEN** the run is a classified failure and the tree is never salvaged

### Requirement: fastBE singleton representative
The returned best-fit tree SHALL be exported as the representative through the shared pair table with normalization `fastbe_singleton_best_fit`, and no native-support table SHALL be written.

#### Scenario: Pair export
- **WHEN** a validated fastBE tree is exported
- **THEN** every universe pair has mass one, same-cluster pairs are `cluster_forced`, excluded mutations are unresolved `excluded`, and coverage is reported for forced and inferred pairs separately

#### Scenario: No artificial certainty
- **WHEN** reports summarize fastBE support
- **THEN** native support is stated as not applicable and the singleton is never scored as calibrated native support
