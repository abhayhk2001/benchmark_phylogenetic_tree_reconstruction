# Spec Delta

## Purpose

Fixes the validation and pilot panel before any results are seen, gathers native-host resource and stability evidence, and states which readiness gates for the full benchmark are met and which remain open.

## ADDED Requirements

### Requirement: Comparator panel derived from the frozen source panel
A comparator panel SHALL reference the frozen PhyClone panel by hash and reuse its cases, sample selections, strata, and bundle-1 shared partitions without editing or regenerating it. It adds only comparator seeds, applicable configurations, expected outcomes, pilot variants, safety limits, and budgets.

#### Scenario: Source panel changed
- **WHEN** the referenced panel's hash no longer matches
- **THEN** the comparator panel check fails and no comparator run starts

#### Scenario: Undeclared case or seed
- **WHEN** a run names a case, mode, or seed absent from the comparator manifest
- **THEN** it is rejected

#### Scenario: Expected outcomes enumerated
- **WHEN** the CONIPHER panel is written
- **THEN** it lists 26 validation outcomes, omitting PhyClone-only configurations, and each later has validated artifacts or a classified retained failure

#### Scenario: Restricted identifiers
- **WHEN** a tracked manifest or report would contain a resolved D3 identifier
- **THEN** the check fails

### Requirement: CONIPHER pilot variants and resource envelope
The CONIPHER pilot SHALL run, on the representative and hard cases: five original-input R seed bundles at the default alternative-search limit and at a declared increased limit, plus one same-seed repeat. All runs use a fixed partition and a declared envelope of CPUs, threads, memory, per-step safety limits, and allocated CPU-hours.

#### Scenario: Variants accounted
- **WHEN** the pilot ends
- **THEN** every declared inference and extraction job has a result or a classified failure, including cap hits and budget exhaustion

#### Scenario: Fixed shared partition
- **WHEN** CONIPHER seeds vary
- **THEN** the input partition is the same hashed artifact, so preprocessing variation is not attributed to tree building

### Requirement: CONIPHER stability and settings assessment
From native, non-emulated runs only, the pilot report SHALL give the stability and resource evidence listed in the scenarios, and recommend CONIPHER settings with limitations or state why no recommendation can be made.

#### Scenario: Stability reported
- **WHEN** native pilot runs exist
- **THEN** the report gives seed-to-seed default-tree identity and relationship variation (cluster-forced and inferred separately), the same-seed reproducibility result, alternative-set size and overlap, the increased-effort effect and whether the search limit was reached, merges and removals, runtime, allocated and measured CPU-hours, and peak memory

#### Scenario: Effectively deterministic
- **WHEN** different seeds yield identical native outputs on original inputs
- **THEN** the configuration is reported as effectively deterministic, and no artificial seed repetition is requested for later experiments

#### Scenario: Emulated evidence only
- **WHEN** only emulated runs exist
- **THEN** adapter correctness may pass, but the CONIPHER timing and settings gates are reported incomplete

#### Scenario: Distinct uncertainty quantities
- **WHEN** support or stability is reported
- **THEN** alternative-tree support, original-input seed variation, and future count-bootstrap stability are reported as distinct quantities, and full-benchmark B, tumours per cell, and other comparators' settings stay provisional
