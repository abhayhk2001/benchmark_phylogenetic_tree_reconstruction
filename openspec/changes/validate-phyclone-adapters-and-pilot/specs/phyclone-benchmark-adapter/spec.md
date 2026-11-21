# Spec Delta

## Purpose

Converts canonical benchmark cases into checked PhyClone inputs, runs PhyClone under a declared and recorded configuration, validates its native outputs, and summarizes them as mutation-level relationships and native support.

## ADDED Requirements

### Requirement: Declared PhyClone configuration
Every PhyClone run SHALL use a declared configuration from the panel manifest. The configuration records the outlier/loss settings and the sources of `chrom` and `cellular_prevalence`. It also records density, precision, input error rate, particles, thinning, burn-in, iterations, chains, and seed. The primary configuration uses outlier/loss modelling.

#### Scenario: Settings recorded
- **WHEN** a PhyClone run finishes
- **THEN** its execution record lists every declared setting and the pinned PhyClone commit

#### Scenario: Naive check labelled
- **WHEN** PhyClone runs without outlier modelling
- **THEN** the run is labelled naive and its outputs are never pooled with primary-configuration outputs

#### Scenario: Oracle mode without truth CCFs
- **WHEN** the oracle-cluster mode needs cluster prevalence for loss modelling
- **THEN** the prevalence is derived from observations, or the run uses the global outlier-probability form and is labelled as such, and it never reads true frequencies

### Requirement: PhyClone input export
The adapter SHALL export PhyClone's documented data columns and a cluster file from canonical records using permanent mutation and sample identifiers. It SHALL also write a mapping from exported identifiers to canonical identifiers.

#### Scenario: Synthetic and HGSOC cross-check
- **WHEN** inputs are exported for one case from each primary synthetic family and for one HGSOC patient
- **THEN** required fields, identities, counts, copy numbers, and purity agree with the archived PhyClone inputs, and every difference is explained by a documented conversion rule or an intended cluster difference

#### Scenario: Pearsim conversion
- **WHEN** a Pearsim case is exported
- **THEN** the deterministic diploid, normal-copy-number, purity-1.0, synthetic-coordinate mapping is applied only after its read-probability assumption is checked, and a violation fails the export

### Requirement: Pre-run exclusion accounting
Before execution, the adapter SHALL flag every mutation PhyClone cannot use, namely those missing in any selected sample or with `major_cn == 0`, against the fixed eligibility universe.

#### Scenario: Missing sample or zero major copy number
- **WHEN** a mutation is missing in a selected sample or has `major_cn == 0`
- **THEN** it is recorded as excluded with that reason before the run, and all of its pairs are reported unresolved rather than removed from denominators

### Requirement: Native output validation
After a run, the adapter SHALL validate the trace, MAP and consensus trees and tables, and topology report. It checks sample and mutation mappings, tree structure, and artificial-root handling before any summary is produced.

#### Scenario: Valid outputs
- **WHEN** all native artifacts exist and map back to the exported identifiers
- **THEN** they are preserved with commands, settings, seeds, image identity, logs, and the execution record

#### Scenario: Invalid or missing outputs
- **WHEN** a native artifact is missing, malformed, or references unknown mutations or samples
- **THEN** the run is classified as invalid output, the case is retained in reports, and no reconstruction is inferred

### Requirement: Failure classification
Every unsuccessful PhyClone case SHALL be classified as unsupported input, preprocessing failure, invalid output, numerical failure, memory limit, timeout, incomplete uncertainty extraction, or stability concern, and retained in reports.

#### Scenario: Failed inference
- **WHEN** PhyClone exits non-zero, is killed for memory, or exceeds its safety limit
- **THEN** the failure class and execution record are kept and all of the case's pairs are unresolved with reason `run_failed`

### Requirement: Mutation relationships from PhyClone trees
The adapter SHALL convert the native MAP (the representative tree) and the consensus tree into the mutation-pair relationship table. The artificial root is excluded from biological states, and clone `-1` assignments are unresolved with reason `lost_or_outlier`.

#### Scenario: Relabelled nodes and artificial root
- **WHEN** a hand-checked tree is presented with permuted node labels and an artificial root
- **THEN** the exported pair states are identical to the expected states

#### Scenario: Representative chosen natively
- **WHEN** the representative tree is selected
- **THEN** it is PhyClone's native MAP and its choice does not depend on truth or reference data

### Requirement: Native support extraction
The adapter SHALL derive native relationship support from post-burn-in sampled topologies using the verified semantics of the pinned version. `log_p` SHALL NOT be treated as a normalized probability. Native support SHALL be labelled separately from seed variability and later resampling stability.

#### Scenario: Hand-checked ensemble
- **WHEN** a tiny ensemble with known topology counts is summarized
- **THEN** exported supports, unresolved mass, denominators, and any conditional normalization match hand-computed values and are labelled

#### Scenario: Cluster-forced pairs summarized separately
- **WHEN** support or stability is reported
- **THEN** `cluster_forced` pairs and inferred pairs are reported separately
