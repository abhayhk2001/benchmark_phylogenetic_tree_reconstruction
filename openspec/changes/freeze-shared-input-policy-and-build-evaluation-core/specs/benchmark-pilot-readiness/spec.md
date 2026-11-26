# Spec Delta

## ADDED Requirements

### Requirement: Input-policy panel
A hashed input-policy manifest SHALL record:

- the SHA-256 of every frozen panel and of the qualification amendment panel;
- the primary policy and its labelled sensitivities;
- for each frozen case/mode, whether its canonical, partition or tool-input bytes change under the primary policy;
- the requalification outcomes for every changed case/mode, across all five tools.

Frozen manifests and existing artifacts SHALL NOT be edited. Requalification outcomes SHALL be additive and reported separately from the original and amendment counts.

#### Scenario: Frozen panels preserved
- **WHEN** the input-policy panel is checked
- **THEN** every recorded frozen-panel hash matches the file on disk, and no frozen manifest has changed

#### Scenario: Requalification accounting
- **WHEN** requalification completes on any host
- **THEN** every declared outcome has validated artifacts or a classified retained failure, and the report gives v2 counts beside, not merged with, the original and amendment counts

#### Scenario: Subclonal structure restored
- **WHEN** the CONIPHER_Noise LTXSIM001 oracle export is rebuilt under the primary policy
- **THEN** the report gives the number of retained truth clusters and the inferred coverage, and the `unsupported_cn` exclusion count is zero

### Requirement: Pilot input supersession
Native pilot jobs SHALL run on the inputs declared by the input-policy panel, keeping their frozen cases and variants. A pilot runner SHALL refuse to start when its input hash does not match the declared primary-policy artifact.

#### Scenario: Stale pilot input refused
- **WHEN** a pilot is started against a pre-policy bundle-1 artifact for a case whose inputs changed
- **THEN** the runner exits with an input-policy mismatch, and no execution record is created
