# Spec Delta

## Purpose

Scores common mutation-pair tables against reference tables using the protocol's primary outcomes, with explicit coverage, stratification, and tumour-level uncertainty, so every later benchmark phase reuses one validated scorer.

## ADDED Requirements

### Requirement: Ancestral precision, recall and F1
Ancestral metrics SHALL be computed over ordered mutation pairs, using expected predicted ancestral mass, so that a representative table (0/1) and a support table (fractional) share one formula. Unresolved mass SHALL count as not predicted. If there are neither true nor predicted ancestral pairs, F1 SHALL be 1 with `empty_both = true`. In any other case where precision or recall is undefined, the value SHALL be null with a flag, never 0. Undefined reference pairs SHALL be excluded from both sides.

#### Scenario: Hand-computed fixture
- **WHEN** a fixture with known true and predicted ancestral pairs, including unresolved mass, is scored
- **THEN** precision, recall and F1 equal the hand-computed values

#### Scenario: Empty sets
- **WHEN** a case has no true ancestral pairs but some predicted ones
- **THEN** recall is null with `recall_undefined = true`, and precision is computed normally

### Requirement: Four-state pairwise Brier score
The Brier score SHALL be `Σ_k (p_k − y_k)²` over the four biological states. It SHALL be computed only over complete-case pairs (unresolved mass 0) whose reference is defined. It SHALL be reported with complete-case coverage and the count of partially unresolved pairs. Unresolved mass SHALL NOT be renormalized, imputed or assigned to a biological state. Native-support and resampling-support scores SHALL be reported separately.

#### Scenario: Partially unresolved pair
- **WHEN** a pair has 0.2 unresolved mass
- **THEN** it is excluded from the Brier mean and counted as partially unresolved

### Requirement: Accuracy versus coverage and calibration
For thresholds 0.50, 0.70, 0.90 and 0.95, the scorer SHALL report:

- the fraction of defined pairs whose maximum state mass is at least the threshold;
- accuracy among those pairs;
- the number of contributing tumours;
- mutation and pair retention.

Calibration SHALL use ten fixed equal-width bins on maximum state mass, giving mean support against observed accuracy. Real-data output SHALL be labelled reference agreement, not calibration.

#### Scenario: Threshold fixture
- **WHEN** a fixture with known supports and truths is scored
- **THEN** each threshold's coverage and accuracy equal the hand-computed values

### Requirement: Stratified, tumour-level aggregation
Every metric SHALL be reported for all pairs, cluster-forced pairs and inferred pairs. Metrics SHALL be computed within tumour before aggregation, and tumours SHALL be weighted equally. Confidence intervals SHALL come from a percentile bootstrap over independent tumours, with a recorded seed and resample count. Paired method differences SHALL use identical resampled tumours. With fewer than five tumours, intervals SHALL be `not_reported`. D2 SHALL be reported per patient and never pooled.

#### Scenario: Pairs are not independent units
- **WHEN** two tumours with very different pair counts are aggregated
- **THEN** each contributes equal weight, and the interval resamples tumours, not pairs

#### Scenario: Deterministic intervals
- **WHEN** the same inputs and seed are scored twice
- **THEN** all point estimates and intervals are byte-identical

### Requirement: No comparative reporting from qualification cases
Scoring of qualification artifacts SHALL be used only as an end-to-end smoke test, with outputs confined to ignored local paths. Tracked reports SHALL contain only fixture results and smoke-run completion counts, never per-method accuracy for qualification cases.

#### Scenario: Report guard
- **WHEN** the report guard test scans `reports/`
- **THEN** it finds no per-method metric value attributed to a qualification case
