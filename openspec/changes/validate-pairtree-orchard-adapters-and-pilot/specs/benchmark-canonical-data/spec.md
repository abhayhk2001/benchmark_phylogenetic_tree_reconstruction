# Spec Delta

## Purpose

Provides a method-independent, validated representation of benchmark cases, covering observations, eligibility, provenance, separately held evaluation records, and labelled preprocessing, plus a common mutation-pair relationship table that every reconstruction adapter produces.

## ADDED Requirements

### Requirement: Observation-derived variant read probability
The shared estimator module SHALL provide a pure, deterministic variant read probability, ω = purity / (purity × tumour total copy number + (1 − purity) × normal copy number), under the same declared one-mutant-copy assumption. Unsupported observations get the same reasons as the frequency estimator. Existing derived-frequency artifacts stay byte-identical.

#### Scenario: Hand-calculated values
- **WHEN** diploid, low-purity, copy-number-altered, amplified, and non-diploid-normal fixtures are evaluated
- **THEN** ω matches the hand-calculated values, equals the alternate fraction divided by the derived mutation copy number wherever both are defined, and agrees with the existing clustervars sensitivity export

#### Scenario: Unsupported observation
- **WHEN** an observation is missing, has zero depth, missing purity, fractional or invalid copy number, or zero tumour copy number
- **THEN** no ω is produced, the reason is recorded, and no value is imputed or rounded

#### Scenario: Determinism and leakage
- **WHEN** ω is computed twice, or after evaluation-only or archived frequency fields are perturbed
- **THEN** the outputs are byte-identical

### Requirement: Shared Pairtree/Orchard input artifact
One hashed input artifact per case, mode, and partition bundle SHALL hold the variant table, the cluster parameters, the identifier mapping, and the pre-run exclusions. Pairtree and Orchard SHALL consume the identical bytes.

#### Scenario: Identity mapping
- **WHEN** canonical sample identifiers contain spaces or `:`, or mutation identifiers are not integer-suffixed
- **THEN** the export uses `s<int>` variant codes and declared sample codes, every code maps back to exactly one canonical identifier, and a collision fails the export without writing input

#### Scenario: Pre-run exclusions
- **WHEN** a mutation has an unsupported observation or is missing in any selected sample
- **THEN** it is not exported, the garbage list stays empty, the mutation stays in the universe as unresolved `excluded` with its reason, and its agreement with the PhyClone and CONIPHER exclusion sets is reported

#### Scenario: Selected biopsies and partitions only
- **WHEN** a case uses a sample subset or the oracle mode
- **THEN** only selected-sample observations are exported, and oracle mode reads only the true partition

#### Scenario: Same bytes for both tools
- **WHEN** Pairtree and Orchard run on one case, mode, and bundle
- **THEN** both execution records show the same input hashes

#### Scenario: Existing exports unchanged
- **WHEN** the new export is added
- **THEN** the PhyClone, CONIPHER, and clustervars sensitivity exports are byte-identical to their prior outputs

### Requirement: Weighted native-support pair rows
The shared pair-table module SHALL convert a set of trees carrying normalized non-negative weights into mutation-pair rows with a required, named normalization. It SHALL use the same state classification, exclusion handling, and unresolved accounting as count-based rows.

#### Scenario: Weighted mass
- **WHEN** trees with weights summing to one are converted
- **THEN** each pair's four states plus unresolved mass sum to one, and the states equal the hand-computed weighted sums

#### Scenario: Missing label or invalid weights
- **WHEN** the normalization is unnamed, or the weights are negative, non-finite, or do not sum to one within tolerance
- **THEN** conversion fails without writing rows

#### Scenario: Count-based rows unchanged
- **WHEN** existing PhyClone and CONIPHER pair fixtures are re-run
- **THEN** their outputs are byte-identical
