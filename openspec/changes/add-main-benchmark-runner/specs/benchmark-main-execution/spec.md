# Spec Delta

## Purpose

Main-benchmark execution under locked panels and frozen settings (protocol §11.3, §17, §22).

## ADDED Requirements

### Requirement: Settings manifest and freeze
`manifests/main_settings.json` SHALL hold per-tool settings, seed bundles, safety limits, B and the beta-binomial scope. Each numeric value SHALL cite its pilot evidence. Freezing SHALL set a dated flag and lock the hash. `check` SHALL fail on a missing citation or a hash mismatch.

#### Scenario: Missing citation
- **WHEN** a frozen setting has no pilot source
- **THEN** `main_settings.py check` fails

### Requirement: Double lock before execution
A main-phase run SHALL start only when its case is in the named locked panel and the settings manifest is frozen with a matching hash. Otherwise it SHALL refuse before creating any execution record.

#### Scenario: Unfrozen settings
- **WHEN** `run_pairtree.py main --panel primary_grid --case X` runs with an unfrozen manifest
- **THEN** it exits non-zero and no run directory is created

### Requirement: Seed bundles
Stochastic methods SHALL run five seed bundles on original inputs. Deterministic configurations SHALL run one.

#### Scenario: fastBE
- **WHEN** fastBE is planned for a case
- **THEN** one job is planned rather than five

### Requirement: Orchestrated accounting
`benchmark.py` SHALL plan every job for a panel, execute with bounded parallelism, reuse verified completed jobs, and report status counts by §17.3 failure class. Failed jobs SHALL be retained and never silently retried.

#### Scenario: Interrupted plan
- **WHEN** a plan is interrupted and rerun
- **THEN** completed jobs are reused after hash verification and the remainder run
