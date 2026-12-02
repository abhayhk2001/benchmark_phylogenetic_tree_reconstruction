# Spec Delta

## Purpose

Figures, tables and a small reproduction example (protocol §21–§23).

## ADDED Requirements

### Requirement: Figures from summaries only
Each planned figure SHALL be produced by a function that reads only declared scored-summary files. It SHALL refuse when an input is missing. It SHALL NOT read run directories, truth or reference tables.

#### Scenario: Missing input
- **WHEN** Figure 3 is requested without a calibration summary
- **THEN** generation fails with a message naming the missing input

### Requirement: Deterministic output
Figure and table generation SHALL be byte-stable for identical inputs.

#### Scenario: Rerun
- **WHEN** a figure is generated twice from the same fixture
- **THEN** the files are identical

### Requirement: Honest labelling
Every plotted rate SHALL show its tumour-level interval and contributing-tumour count. Real-data support plots SHALL NOT be labelled calibration.

#### Scenario: D2 plot
- **WHEN** a D2 support plot is generated
- **THEN** its title and axis use "reference agreement"

### Requirement: Restricted-data guard
Release figure and table paths SHALL contain no D3 identifiers and no D3 row-level values.

#### Scenario: Guard
- **WHEN** a D3 per-tumour table is written to a release path
- **THEN** the guard test fails

### Requirement: Small reproduction example
A documented example SHALL run all five tools, scoring, one figure and one table on one redistributable D1 case and one D2 configuration. It SHALL verify deterministic outputs by checksum.

#### Scenario: End-to-end
- **WHEN** `examples/reproduce_small/run.sh` completes
- **THEN** every deterministic checksum matches and every stochastic tool reports completion
