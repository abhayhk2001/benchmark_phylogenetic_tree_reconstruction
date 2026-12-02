# Spec Delta

## Purpose

Secondary metrics and execution diagnostics (protocol §14, §17.3).

## ADDED Requirements

### Requirement: Common read-count fit
Every method's representative SHALL be refit to the original observations with the single common sum-rule binomial fitter, on the same eligible records. Native objective values SHALL NOT be compared across methods.

#### Scenario: Same records
- **WHEN** five methods are scored on one case
- **THEN** all five fits use an identical mutation-sample set, and the set's size is reported

### Requirement: Truth-based secondary metrics
On D1, CCF MAE, V-measure against truth, and outlier precision and recall SHALL be computed per tumour from evaluation records only, with coverage reported. Methods without a needed output SHALL be marked `not_applicable`.

#### Scenario: Truth isolation
- **WHEN** the leakage test runs
- **THEN** only the scorer, not any adapter or runner, opens truth records

### Requirement: Frequency-compatibility diagnostic
The sum-rule violation mass of input frequencies under each representative SHALL be reported as a diagnostic, labelled as not establishing biological impossibility.

#### Scenario: Labelled diagnostic
- **WHEN** the diagnostic table is written
- **THEN** its metadata labels it `compatibility_diagnostic`

### Requirement: Seed stability
For stochastic methods on original inputs, the per-pair winner agreement across seed bundles and the count of distinct representative topologies SHALL be reported separately from resampling stability.

#### Scenario: Deterministic method
- **WHEN** a configuration is deterministic
- **THEN** no artificial seed repetition is run and seed stability is `not_applicable`

### Requirement: Execution summary
Every execution record SHALL be counted by its §17.3 failure class. Wall time, CPU-hours and peak process-tree RSS SHALL be summarised by tool, dataset, stratum and phase. Emulated records SHALL be excluded from sizing tables.

#### Scenario: Emulated record
- **WHEN** a record has `emulated: true`
- **THEN** it appears in failure counts but not in runtime sizing tables
