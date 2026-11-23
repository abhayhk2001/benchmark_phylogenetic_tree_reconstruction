# Spec Delta

## Purpose

Defines the prespecified panels, native-host evidence gates, stability assessments, and provisional settings that must be satisfied before full-benchmark settings are frozen.

## ADDED Requirements

### Requirement: fastBE panel derived from the frozen source panel
The fastBE panel SHALL copy its selections, strata and bundle-1 partitions from `phyclone_panel.json` by SHA-256, and SHALL declare 26 validation outcomes, settings, caps, budgets and the frozen root and scale decision.

#### Scenario: Source panel changed
- **WHEN** the recorded `phyclone_panel.json` hash does not match the file
- **THEN** the panel check fails and no fastBE run starts

### Requirement: fastBE pilot variants and resource envelope
The fastBE pilot SHALL run the representative and hard cases × threads {1, 4} × 3 same-input repeats on native x86-64 Linux, within a declared 3,600-second cap, 6 GiB of memory and a 30 CPU-hour budget.

#### Scenario: Emulated evidence
- **WHEN** only execution records with `emulated: true` exist
- **THEN** the pilot gate stays unmet and no settings recommendation is made

#### Scenario: Determinism reported
- **WHEN** native repeats complete
- **THEN** the report states whether trees and relationships are identical across repeats and thread counts, with forced and inferred pairs reported separately

### Requirement: Qualification amendment panel
Amendments to qualification SHALL be declared in a separate hashed manifest that records the hash of every frozen panel and never edits them. It covers noise-oracle reruns, positive-perturbation robustness cases, and harmonized-cap reruns.

#### Scenario: Frozen panels untouched
- **WHEN** the amendment check runs
- **THEN** every recorded frozen-panel hash matches its file

#### Scenario: Positive perturbation selected by rule
- **WHEN** positive-perturbation cases are selected
- **THEN** each is the first case by sorted ID at each positive level present in the inventory, and absent levels are recorded without substitution

#### Scenario: Separate reporting
- **WHEN** amendment outcomes are reported
- **THEN** they appear in their own table and are never pooled with the original qualification counts

### Requirement: Harmonized validation caps
From this change on, validation inference SHALL use a 900-second cap and extraction a 300-second cap for every tool. Earlier records SHALL keep their original cap label.

#### Scenario: PhyClone timeout rerun
- **WHEN** a PhyClone outcome that timed out under the 300-second cap is rerun
- **THEN** it runs under the 900-second cap, and both records are retained with their cap labels
