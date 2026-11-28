# Spec Delta

## Purpose

Locks the evaluation panels for the main benchmark before any method runs on them, using design factors and identifiers only, and keeps qualification-exposed tumours out of held-out evaluation.

## ADDED Requirements

### Requirement: Hashed panel lock
A single panel manifest SHALL record:

- the primary-grid panels;
- the uncertainty panel;
- the robustness-stratum panels;
- the D2 panel;
- the hashes of the grid manifest and of every qualification, amendment and input-policy manifest.

Any runner invoked for a main-benchmark phase SHALL refuse a case that is absent from the locked panel, or a lock whose hash does not match.

#### Scenario: Unlisted case
- **WHEN** a main-benchmark run names a tumour that is not in the locked panel
- **THEN** the runner refuses before creating an execution record

### Requirement: Outcome-blind selection
Panel selection SHALL use only design factors, slot indices and sorted identifiers. It SHALL NOT read method outputs, reference tables, archived pass/fail status or accuracy.

#### Scenario: Selection inputs
- **WHEN** the panel builder is run under the leakage test
- **THEN** it opens no path under `runs/`, `data/reference/` or archived `program_outputs/`

### Requirement: Balanced uncertainty panel
The uncertainty panel SHALL contain 120 fresh D1 tumours, 60 per primary family, across seven declared cells: the anchor, clones 5 and 20, samples 2 and 8, and depth 100× and 1000×. Per-cell counts SHALL be balanced to within one. The manifest SHALL record which cells are excluded (samples 16, linear, broad and 40 clones) and why. If a declared cell is `unsupported` for a family, its count SHALL be redistributed over that family's remaining declared cells by the declared cell order before the lock, and the redistribution SHALL be recorded. It SHALL also contain all three D2 patients with paired assay configurations. Its tumours SHALL be nested in every admissible primary-grid prefix.

#### Scenario: Unsupported declared cell
- **WHEN** the clone-5 cell is `unsupported` for a family
- **THEN** that family still contributes 60 tumours, drawn from its six remaining declared cells and balanced to within one, and the manifest records the redistribution

#### Scenario: Prefix nesting
- **WHEN** N is later fixed at any value from 20 to 30
- **THEN** every uncertainty-panel tumour is in that primary prefix

### Requirement: Qualification-lineage exclusion
A held-out robustness-stratum panel SHALL exclude every tumour lineage that appears in a qualification, amendment or input-policy panel, and every lineage derived from one. All perturbation levels of a selected lineage SHALL be included together.

#### Scenario: Copy-number-error lineage
- **WHEN** CONIPHER no-noise LTXSIM001 was a qualification case
- **THEN** no Copy_Number_Error LTXSIM001 level and no CONIPHER_Noise LTXSIM001 is in any held-out panel
