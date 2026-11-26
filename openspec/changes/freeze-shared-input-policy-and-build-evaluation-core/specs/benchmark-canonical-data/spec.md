# Spec Delta

## ADDED Requirements

### Requirement: Common integer copy-number projection
Under the primary input policy, a fractional allele-specific copy number SHALL be projected to the nearest integer per allele (`floor(x + 0.5)`), and the alleles reordered so that major ≥ minor. Every reconstruction tool SHALL receive the same projected values. Each projected observation SHALL record `cn_projection = nearest_integer` and its original values in provenance. Non-numeric or negative copy numbers SHALL still fail validation. A projected total of zero SHALL keep its existing exclusion reason.

#### Scenario: Fractional CN retained
- **WHEN** a CONIPHER-family observation has `COPY_NUMBER_A = 2.21` and `COPY_NUMBER_B = 1.79`
- **THEN** it is eligible with major 2 and minor 2, its provenance holds both original strings and the projection label, and it is not excluded as `unsupported_cn`

#### Scenario: Identical CN across tools
- **WHEN** the PhyClone, CONIPHER, Pairtree/Orchard and fastBE inputs for one case are exported under the primary policy
- **THEN** every exported or derived copy number equals the same projected canonical value

#### Scenario: Integer inputs unchanged
- **WHEN** a case with only integer copy numbers is loaded under the primary policy
- **THEN** its canonical observation bytes equal those under the previous policy, apart from the declared policy label in metadata

### Requirement: Multiplicity-aware observation estimator
Under the primary input policy, the shared estimator SHALL compute, for each eligible mutation/sample and from observations only:

- `mut_copy` with the existing formula;
- the mutant copy number `m = clamp(floor(mut_copy + 0.5), 1, major_cn)`;
- `ccf = min(1, mut_copy / m)`;
- `ω = min(1, m · purity / (purity · total_cn + (1 − purity) · normal_cn))`.

It SHALL record `m`, the clipped-CCF count and the clipped-ω count. It SHALL NOT read truth, fitted frequencies, archived `MUT_COPY`/CCF/ω, or tree-derived corrections, and SHALL be deterministic so that it can run inside count-bootstrap replicates.

#### Scenario: Hand-computed amplified mutation
- **WHEN** an observation has alt 236, depth 697, purity 0.28, major 3, minor 1, normal 2
- **THEN** `mut_copy`, `m`, `ccf` and `ω` equal the hand-computed values, and `m` is at most 3

#### Scenario: Zero alternate reads
- **WHEN** a measured observation has alt 0 and positive depth
- **THEN** `m = 1`, `ccf = 0` and `ω` uses `m = 1`

#### Scenario: Truth isolation
- **WHEN** only evaluation fields, such as truth `MUT_CN`, are perturbed
- **THEN** estimator outputs are byte-identical

### Requirement: Labelled input-policy sensitivities
The previous behaviours SHALL remain available as labelled sensitivities: `cn_policy = exclude_fractional` and `estimator = one_copy`. Both SHALL reproduce the earlier artifacts byte-for-byte. Every derived artifact SHALL record its CN policy and estimator label, and a primary-policy artifact SHALL never be mixed with a sensitivity artifact in one comparison.

#### Scenario: Earlier artifacts reproduced
- **WHEN** the CONIPHER-clean LTXSIM001 frequency inputs and comparator exports are regenerated with `exclude_fractional` and `one_copy`
- **THEN** their bytes and hashes equal the existing frozen artifacts

#### Scenario: Mixed policies refused
- **WHEN** a runner or scorer is given artifacts with different policy labels for one comparison
- **THEN** it refuses with a policy-mismatch error
