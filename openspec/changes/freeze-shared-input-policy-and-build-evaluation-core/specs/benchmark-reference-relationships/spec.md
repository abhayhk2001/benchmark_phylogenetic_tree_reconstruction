# Spec Delta

## Purpose

Provides evaluation-only mutation-pair reference tables, derived from simulated truth or documented real-data references, that are aligned to the fixed eligibility universe and kept separate from every method input.

## ADDED Requirements

### Requirement: Reference pair table
For each case and reference source, a reference table SHALL contain one row per unordered fixed-universe mutation pair, with the same keys and ordering as method pair tables. Each row SHALL have a `state` of `a_ancestor_b`, `b_ancestor_a`, `same_clone`, `separate_branches` or `undefined`, and an `undefined_reason` when the state is `undefined`. The artificial root SHALL never carry mutations.

#### Scenario: Hand-checked tree
- **WHEN** a fixture tree with a root, a linear chain, a branch point and a multi-mutation clone is converted
- **THEN** every pair state equals the hand-derived state

#### Scenario: Universe alignment
- **WHEN** a reference table and a method pair table for the same case are joined
- **THEN** their row keys are identical, including pairs that involve excluded mutations

### Requirement: Undefined reference relationships
A pair SHALL be `undefined` when either mutation has truth clone −1 or no tree node (`truth_noise`). It SHALL also be `undefined` when it involves a mutation that the documented loss record shows lost on a path that decides the relationship (`mutation_loss`), or a real-data mutation outside the supported reference subset (`not_in_reference`). The reason for each undefined pair SHALL be recorded and counted.

#### Scenario: Truth-noise mutation
- **WHEN** a CONIPHER_Noise mutation has truth clone −1
- **THEN** all its pairs are `undefined` with reason `truth_noise`

#### Scenario: Lost mutation
- **WHEN** an FS-CRP mutation appears in `loss_dict.json` for a clone on the path that decides a pair
- **THEN** that pair is `undefined` with reason `mutation_loss`, and pairs not decided by that path keep their tree state

### Requirement: Restricted real-data reference
D2 reference tables SHALL include only relationships supported by the documented reference. Each SHALL be labelled `evidence = directed` or `evidence = co_occurrence_only`. Co-occurrence-only pairs SHALL NOT be scored for direction. If the archive and the publication do not identify the supported subset, the reference SHALL be labelled `study_reference`, and the limitation SHALL be recorded instead of assuming support.

#### Scenario: Co-occurrence only
- **WHEN** a D2 pair is supported only by single-cell co-occurrence
- **THEN** it is labelled `co_occurrence_only`, and directional metrics exclude it

### Requirement: Reference isolation
Reference construction SHALL read only evaluation records and ground-truth files. No input exporter, clusterer or runner SHALL read reference tables or import their construction code.

#### Scenario: Leakage check
- **WHEN** the leakage test scans exporter, clusterer and runner modules
- **THEN** none imports reference construction or opens a reference path
