# Spec Delta

## Purpose

Fixes the validation and pilot panel before any results are seen, gathers native-host resource and stability evidence, and states which readiness gates for the full benchmark are met and which remain open.

## ADDED Requirements

### Requirement: Prespecified panel
The validation/pilot panel SHALL be fixed in a manifest by identifiers and metadata before reconstruction accuracy or archived pass/fail status is examined. The manifest records case hashes, selected samples, stratum labels, preprocessing modes, seed bundles, chain and iteration variants, and the run budget.

#### Scenario: No performance-based selection
- **WHEN** panel cases, samples, or seeds are chosen
- **THEN** the selection follows recorded rules over identifiers and metadata only, and the manifest is not edited after results are examined without a recorded reason

#### Scenario: Stratum labelling
- **WHEN** D1 cases are added
- **THEN** Pearsim/Pairtree and CONIPHER-clean are labelled primary clean families, CONIPHER-noise, copy-number-error, and FS-CRP loss are labelled model-violation strata, and the FS-CRP stratum is labelled PhyClone-originated and never pooled with primary results

#### Scenario: HGSOC nesting
- **WHEN** D2 cases are added
- **THEN** all six assay configurations appear nested within patients 2, 3, and 9 and are summarized as three patients

### Requirement: Rule-based D3 selection with local identifiers
The D3 tumour SHALL be chosen by a deterministic rule fixed in the manifest. The rule states the QC criteria and requires at least four eligible regions. The resolved identifier and any derived tables SHALL be stored only in git-ignored locations, and public reports SHALL be aggregate only.

#### Scenario: Rule resolves a tumour
- **WHEN** the rule is applied to the loaded D3 tables
- **THEN** it selects the same tumour on every run and records only aggregate counts in reports

### Requirement: Hard-case construction
The pilot SHALL include a case with 30–40 biological clones and eight samples. It is constructed by a recorded rule, or its absence is documented.

#### Scenario: Subset of a larger case
- **WHEN** the hard case is a prespecified eight-sample subset of an archived case
- **THEN** the clone count excluding the root, the clones with zero prevalence in the subset, and the root convention are verified and recorded

#### Scenario: Case cannot be constructed
- **WHEN** no qualifying case can be built
- **THEN** the hard-case gate is reported as not passed and no easier case is substituted

### Requirement: Native-host evidence gate
Resource and inference-setting evidence SHALL come only from runs whose execution records show `emulated: false` on x86-64 Linux.

#### Scenario: Emulated run only
- **WHEN** only emulated runs are available
- **THEN** adapter-correctness evidence may pass, but the native capacity and inference-setting gates are reported incomplete

### Requirement: Search-stability assessment
The pilot SHALL run the declared seed bundles and the chain and iteration variants on representative and hard cases. It records runtime, CPU effort, peak memory, failures, MAP and relationship variation, and available convergence diagnostics.

#### Scenario: Stability reported
- **WHEN** the pilot completes
- **THEN** the report gives seed and chain variation of the MAP and relationships separately for cluster-forced and inferred pairs, plus the effect of increased effort, and recommends PhyClone settings with limitations

### Requirement: Full-benchmark settings stay provisional
The pilot SHALL NOT freeze full-benchmark B, tumour counts per cell, or comparator settings from PhyClone evidence alone.

#### Scenario: Readiness report
- **WHEN** the pilot report is written
- **THEN** it distinguishes adapter correctness, inference stability, and full-benchmark readiness, and lists B = 100 and 20–30 tumours per cell as provisional pending comparator pilots
