# Spec Delta

## Purpose

TRACERx421 (D3) at cohort scale under its academic-use restrictions (protocol §7, §22).

## ADDED Requirements

### Requirement: Cohort loading
The D3 loader SHALL apply the existing selection rule to every tumour and write each eligible tumour as a v2 canonical case. It SHALL record the count of excluded tumours and regions by reason before any method runs. It SHALL fail on identifier collisions or non-unique segment joins rather than impute values.

#### Scenario: Ambiguous segment
- **WHEN** a mutation overlaps two SCNA segments
- **THEN** loading fails for that tumour with a recorded reason, and no value is imputed

### Requirement: Restricted identifiers
D3 identifiers, case tables, references and run outputs SHALL stay in ignored local paths. Tracked manifests and reports SHALL contain only hashes and aggregate counts.

#### Scenario: Report guard
- **WHEN** any file under `reports/` or `manifests/` is scanned
- **THEN** it contains no TRACERx patient, tumour or region identifier

### Requirement: D3 panel lock
A `d3` panel SHALL list the hashed case keys of the included tumours. Main-phase runners SHALL refuse D3 cases not in it. Any subset of tumours SHALL be drawn by prespecified strata with a recorded seed before comparative results exist.

#### Scenario: Unlisted tumour
- **WHEN** a runner is given an eligible D3 tumour absent from the panel
- **THEN** it refuses before creating an execution record

### Requirement: Reference hypotheses
D3 reference tables SHALL be `published_reference` (from the published CONIPHER-derived trees, `depends_on = conipher`) or `full_data_<method>`. Every D3 reference SHALL carry `kind = reference_hypothesis`. Scores against D3 references SHALL be labelled `reference_concordance` and SHALL NOT be labelled accuracy.

#### Scenario: Unmapped mutation
- **WHEN** a canonical mutation is missing from the published tree
- **THEN** its pairs are reference-undefined with reason `not_in_published_tree`
