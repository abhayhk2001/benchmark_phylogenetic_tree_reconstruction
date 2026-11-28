# Spec Delta

## ADDED Requirements

### Requirement: Fresh-generator canonical loading
Fresh Pearsim and CONIPHER-family tumours SHALL be loaded from the method-input root into canonical cases under input policy v2. They SHALL use the same observation schema, universe rules and eligibility reasons as archived cases of the same family. Evaluation records SHALL be built from the truth root only.

#### Scenario: Schema parity with archived family
- **WHEN** one fresh tumour per family and one archived tumour of the same family are loaded
- **THEN** their canonical observation fields, eligibility vocabulary and evaluation-record keys are identical

### Requirement: Estimator truth diagnostic
On a calibration block that is disjoint from every evaluation panel, the system SHALL report the agreement between estimated `m` and truth multiplicity and the CCF mean absolute error against truth CCF. These SHALL be reported for the primary and one-copy estimators, split by clonal versus subclonal and by `major_cn > 1`. A prespecified rule SHALL determine whether the result is escalated to the settings freeze. The diagnostic SHALL NOT modify the frozen input policy and SHALL NOT report any method output.

#### Scenario: Escalation
- **WHEN** the primary estimator's CCF error on subclonal amplified observations exceeds the one-copy estimator's
- **THEN** the report records an escalation finding for the settings freeze and leaves the policy unchanged
