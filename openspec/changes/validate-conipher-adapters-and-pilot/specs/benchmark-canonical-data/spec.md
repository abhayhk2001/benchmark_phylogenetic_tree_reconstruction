# Spec Delta

## Purpose

Provides a method-independent, validated representation of benchmark cases, covering observations, eligibility, provenance, separately held evaluation records, and labelled preprocessing, plus a common mutation-pair relationship table that every reconstruction adapter produces.

## ADDED Requirements

### Requirement: Observation-derived frequency inputs
One shared estimator SHALL derive observed mutation copy number and CCF from counts, purity, and copy number alone, under a declared one-mutant-copy assumption. It is deterministic so it can be re-run inside count-bootstrap replicates. Estimates are stored apart from canonical records, and adapters use only this estimator for derived frequency inputs.

#### Scenario: Hand-calculated values
- **WHEN** diploid, low-purity, copy-number-altered, amplified, and high-depth fixtures are estimated
- **THEN** observed copy number equals VAF × (purity × tumour CN + (1 − purity) × normal CN) / purity without rounding, and CCF equals that value capped at one

#### Scenario: Zero alternate reads
- **WHEN** a measured observation has zero alternate reads and positive depth
- **THEN** observed copy number and CCF are both zero

#### Scenario: Unsupported observation
- **WHEN** an observation is missing, has zero depth, lacks purity, has unsupported or fractional copy number, or has zero tumour copy number
- **THEN** no estimate is produced, the reason is recorded, and no value is imputed or rounded

#### Scenario: Deterministic and isolated
- **WHEN** the estimator is applied twice to the same observations
- **THEN** the outputs are byte-identical, and the canonical records and existing PhyClone and clusterer exports are unchanged

#### Scenario: Clipping disclosed
- **WHEN** observed copy number exceeds one
- **THEN** the clipped observation count is reported per case

### Requirement: Derived-input leakage control
Derived frequency inputs SHALL draw only from observation fields and never from evaluation records, archived method inputs' frequency or multiplicity columns, or tree-corrected values.

#### Scenario: Evaluation and archived fields perturbed
- **WHEN** only true frequencies, noise labels, reference trees, or archived `MUT_COPY`/`CCF` columns of a case are altered
- **THEN** the derived estimates and every tool export built from them are byte-identical, including oracle-mode exports apart from the true partition

### Requirement: Pair-table normalization label
Every mutation-pair relationship row SHALL name the normalization used for its support. Adding a new label SHALL leave rows written under an existing label unchanged.

#### Scenario: Existing rows unchanged
- **WHEN** PhyClone pair tables are regenerated after the label becomes configurable
- **THEN** they carry `unconditional_sample_counts` and are byte-identical to before

#### Scenario: Unweighted alternative support
- **WHEN** support is a fraction over unique alternative trees
- **THEN** rows carry `unweighted_unique_alternative_tree_fraction` and the number of unique alternatives as the denominator
