# Spec Delta

## Purpose

Balanced, stratified aggregation and multiplicity control (protocol §5.5, §18).

## ADDED Requirements

### Requirement: Locked analysis plan
Weights, the stability threshold τ, the hypothesis list and α SHALL be read from `manifests/analysis_plan.json`. A main-phase scoring command SHALL refuse to run if the plan is missing or its hash differs from the recorded lock.

#### Scenario: Edited plan
- **WHEN** a weight in the plan is edited after locking
- **THEN** main-phase scoring refuses with a hash mismatch

### Requirement: Balanced generator weights
The primary D1 aggregate SHALL weight each primary generator family equally, with equal tumour weights within a family. The bootstrap SHALL resample tumours within each family. Robustness strata SHALL NOT enter the primary aggregate.

#### Scenario: Unequal family sizes
- **WHEN** one family has 60 tumours and the other 30
- **THEN** each family still contributes weight 1/2 to the aggregate

### Requirement: Separate reporting
Results SHALL be reported per dataset, per generator family and per difficulty stratum before any aggregate is computed.

#### Scenario: Robustness stratum
- **WHEN** FS-CRP_Loss results are summarised
- **THEN** they appear only in their own labelled table, marked PhyClone-originated

### Requirement: Multiplicity correction
P-values for the prespecified hypotheses SHALL be Holm-adjusted at the plan's α. Comparisons outside the list SHALL report effect sizes and intervals without p-values.

#### Scenario: Holm order
- **WHEN** three raw p-values 0.01, 0.02 and 0.04 are adjusted
- **THEN** the adjusted values are 0.03, 0.04 and 0.04
