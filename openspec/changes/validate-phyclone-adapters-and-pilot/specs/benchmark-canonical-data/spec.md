# Spec Delta

## Purpose

Provides a method-independent, validated representation of benchmark cases, covering observations, eligibility, provenance, separately held evaluation records, and labelled preprocessing, plus a common mutation-pair relationship table that every reconstruction adapter produces.

## ADDED Requirements

### Requirement: Canonical observation records
Each case SHALL be represented as one record per mutation–sample observation plus case metadata. Records carry dataset, patient/tumour, sample and permanent mutation identifiers, coordinates, alternate/reference counts, depth, purity, major/minor/normal copy number, a measured/missing status, eligibility reasons, and field-level provenance.

#### Scenario: Complete record
- **WHEN** a case is loaded from any of D1, D2, or D3
- **THEN** every observation has all required fields or an explicit missing status, and every derived field names its source file and derivation rule

#### Scenario: Stable identifiers
- **WHEN** the same source case is loaded twice
- **THEN** mutation and sample identifiers and the record content are identical

### Requirement: Observation validation before inference
The system SHALL validate canonical records before any tool input is exported. Validation rejects a case with a case- and field-specific reason when it finds a duplicate key, a non-integer or negative count, `alt + ref != depth`, purity outside (0, 1], an unsupported or fractional copy-number state, incomplete sample coverage, or an ambiguous join.

#### Scenario: Invalid counts
- **WHEN** an observation has a negative count or `alt + ref` differs from depth
- **THEN** validation fails naming the case, mutation, sample, and field, and no tool input is written

#### Scenario: Duplicate observation key
- **WHEN** two observations share the same case, mutation, and sample identifiers
- **THEN** validation fails and reports both source rows

#### Scenario: Unsupported copy number
- **WHEN** a copy-number value is fractional or otherwise unsupported
- **THEN** the observation is rejected or excluded with that reason and the value is never rounded

#### Scenario: Ambiguous join
- **WHEN** a mutation matches more than one copy-number segment, or normalized identifiers collide
- **THEN** validation fails or excludes the affected observations with an explicit reason

### Requirement: Missing evidence is distinct from observed zero
Unmeasured observations SHALL be stored as missing and never as zero counts. Observed zero-alternate-read observations SHALL remain measured.

#### Scenario: Missing versus zero
- **WHEN** one mutation is unmeasured in a sample and another has zero alternate reads with positive depth
- **THEN** the first is flagged missing with no fabricated counts and the second is a measured observation with `alt = 0`

### Requirement: Fixed eligibility universe
Each case SHALL record a fixed eligibility universe of mutations and samples before any method runs. Later exclusions by preprocessing or a method SHALL be recorded against that universe and never shrink it.

#### Scenario: Downstream exclusion
- **WHEN** a method or preprocessing step drops mutations
- **THEN** the universe is unchanged and each dropped mutation carries its exclusion reason and stage

### Requirement: Separate evaluation records
Truth trees, true clusters, true frequencies, noise labels, published or reference trees, and tree-corrected CCFs SHALL be stored only in evaluation records, separate from observations. Primary input export SHALL draw only from an explicit observation-field allowlist.

#### Scenario: Leakage check
- **WHEN** only evaluation-only fields of a case are altered
- **THEN** the estimated-input tool exports and the clusterer inputs are byte-identical to those produced before the change

#### Scenario: Oracle mode
- **WHEN** true clusters are requested as input
- **THEN** they are supplied only in an explicitly named oracle mode whose outputs are labelled oracle and never mixed with estimated-input outputs

### Requirement: Labelled preprocessing modes
Every cluster assignment SHALL be stored as a named preprocessing artifact labelled with one of: estimated PyClone-VI, synthetic oracle, archived HGSOC study clusters, or `clustervars` sensitivity. Estimated preprocessing SHALL use only the selected biopsies.

#### Scenario: Mode recorded
- **WHEN** a tool input is built from a cluster assignment
- **THEN** the input and every downstream output carry the preprocessing mode and the artifact's hash

#### Scenario: Selected biopsies only
- **WHEN** estimated clustering runs on a sample subset
- **THEN** observations from unselected samples are absent from the clusterer input

### Requirement: Mutation-pair relationship table
Every reconstruction output SHALL be summarized as a table with one row per unordered eligible mutation pair in canonical order. Each row gives support for A ancestral to B, B ancestral to A, same clone, and separate branches. Each row also gives unresolved mass with a reason, a `cluster_forced` flag, and run, preprocessing-mode, and representative/ensemble identity.

#### Scenario: Mass and coverage
- **WHEN** a relationship table is written
- **THEN** for each pair the four supports plus unresolved mass sum to one within tolerance, and resolved coverage over the eligibility universe is reported

#### Scenario: Unresolved is not a relationship
- **WHEN** a pair involves an excluded mutation, a lost/outlier assignment, or a failed run
- **THEN** its mass is unresolved with reason `excluded`, `lost_or_outlier`, or `run_failed`, and it is not counted as separate branches or any other biological state

#### Scenario: Cluster-forced pair
- **WHEN** both mutations of a pair were supplied in the same input cluster to a method that cannot split clusters
- **THEN** the pair is flagged `cluster_forced`
