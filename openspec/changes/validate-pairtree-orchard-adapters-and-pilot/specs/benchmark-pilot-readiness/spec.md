# Spec Delta

## Purpose

Fixes the validation and pilot panel before any results are seen, gathers native-host resource and stability evidence, and states which readiness gates for the full benchmark are met and which remain open.

## ADDED Requirements

### Requirement: Pairtree/Orchard panel derived from the frozen source panel
The Pairtree/Orchard panel SHALL reference the frozen PhyClone panel and the bundle-1 partition artifacts by hash, and SHALL reuse their cases, sample selections, and strata unchanged. It adds per-tool seeds, configurations, expected outcomes, pilot variants, safety limits, and budgets.

#### Scenario: Expected outcomes enumerated
- **WHEN** the panel is written
- **THEN** it lists 26 validation outcomes per tool on the same case/mode grid as CONIPHER, with the noise-oracle case declared as an expected `unsupported_input`, and each outcome later has validated artifacts or a classified retained failure

#### Scenario: Source changed or undeclared request
- **WHEN** a referenced hash no longer matches, or a run names a case, mode, seed, or setting absent from the manifest
- **THEN** the check fails or the run is rejected, and no run starts

#### Scenario: Restricted identifiers
- **WHEN** a tracked manifest or report would contain a resolved D3 identifier
- **THEN** the check fails

### Requirement: Pairtree and Orchard pilot variants and resource envelope
Each pilot SHALL run on the representative and hard cases in estimated mode with a fixed, hashed partition, and SHALL use a declared envelope of CPUs, threads, memory, per-step safety limits, and allocated CPU-hours.

The Pairtree variants are five seed bundles × two tree-chain counts × two trees-per-chain efforts. The Orchard variants are five seed bundles × two beam widths, plus one same-seed repeat.

#### Scenario: Variants accounted
- **WHEN** a pilot ends
- **THEN** every declared inference and extraction job has a result or a classified failure, including cap hits and budget exhaustion

#### Scenario: CPU allocation follows chains
- **WHEN** a Pairtree variant uses four chains
- **THEN** it is allocated four CPUs and its allocated CPU-hours reflect that

### Requirement: Pairtree and Orchard stability and settings assessment
From native, non-emulated runs only, each pilot report SHALL give the stability and resource evidence listed in the scenarios. Each report SHALL recommend settings with limitations, or state why no recommendation can be made.

#### Scenario: Stability evidence
- **WHEN** native pilot runs exist
- **THEN** the report gives:
  - seed-to-seed representative identity, and relationship variation for forced and inferred pairs separately;
  - the increased-effort effect;
  - Pairtree per-chain acceptance rates as diagnostics;
  - Orchard same-seed reproducibility and candidate-set size;
  - failures, runtime, allocated and measured CPU-hours, and peak memory

#### Scenario: Effectively deterministic configuration
- **WHEN** distinct seeds give identical outputs
- **THEN** the configuration is reported as effectively deterministic, and no artificial seed repetition is requested for later experiments

#### Scenario: Emulated evidence only
- **WHEN** only emulated execution records exist
- **THEN** the timing and settings gates stay open, and no recommendation is made
