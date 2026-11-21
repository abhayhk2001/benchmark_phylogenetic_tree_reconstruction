# Spec Delta

## Purpose

Converts canonical benchmark cases into checked CONIPHER tree-building inputs, runs CONIPHER under a declared and recorded configuration, validates its native outputs, and summarizes them as mutation-level relationships with labelled alternative-tree support.

## ADDED Requirements

### Requirement: Declared CONIPHER configuration
Every CONIPHER run SHALL be tree-building only, with external clusters, and SHALL use a configuration declared in the CONIPHER panel manifest. The configuration covers every tree-building setting, the alternative-search limit, the R seed, and the execution path. The primary configuration uses the pinned public defaults, passed explicitly.

#### Scenario: Settings recorded
- **WHEN** a CONIPHER run finishes
- **THEN** its execution record lists every declared setting, the R seed, R version and RNG kind, the execution path, the pinned CONIPHER commit, and the image identity

#### Scenario: Increased-effort variant labelled
- **WHEN** a run uses a non-default alternative-search limit
- **THEN** it is labelled as an increased-effort variant, is never pooled with primary-configuration outputs, and is admitted only after its execution path has been shown to reproduce the primary path's trees, assignments, and merges at the default limit

#### Scenario: Integrated clustering not used
- **WHEN** a CONIPHER input is prepared
- **THEN** clusters come only from a labelled shared preprocessing artifact and CONIPHER's integrated clustering is not run

### Requirement: CONIPHER input export
The adapter SHALL export CONIPHER's required and coerced columns from canonical records and the shared derived-frequency artifact. It SHALL use prefix-safe native case, sample, and mutation codes and write a mapping that reverses every native code to its permanent canonical identifier.

#### Scenario: Identifiers that native parsing would alter
- **WHEN** canonical sample identifiers contain spaces or `:`, or canonical alleles are absent
- **THEN** the export uses declared native codes and identifier-only allele placeholders, and every native mutation, sample, and cluster code maps back to exactly one canonical identifier

#### Scenario: Collision or prefix mismatch
- **WHEN** two mutations would share a native mutation key, a native field contains `:` or whitespace, or a sample code lacks the case prefix
- **THEN** the export fails naming the case and the offending identifiers, and no input is written

#### Scenario: Columns the pinned path does not consume
- **WHEN** only the exported purity, ploidy, or allele-specific copy-number column values are changed
- **THEN** the native trees and final mutation assignments are unchanged, and ploidy is never filled from a locus copy number

#### Scenario: Selected biopsies only
- **WHEN** a case uses a sample subset
- **THEN** only observations from the selected samples are exported

### Requirement: Archived CONIPHER input cross-check
The adapter SHALL compare its export with the archived CONIPHER inputs for one case per primary clean synthetic family and one HGSOC patient. Each comparison is labelled as independent or as a round-trip of the file the canonical case was loaded from.

#### Scenario: Cross-check reported
- **WHEN** the cross-check runs
- **THEN** raw counts, copy number, purity, and identity agree after the declared normalization, derived-field differences are each explained by the declared estimator, and archived clusters, CCFs, outputs, and pass/fail status select no input or setting

#### Scenario: No archived input
- **WHEN** a panel stratum has no archived CONIPHER input
- **THEN** the report states that no cross-check was possible and no agreement is claimed

### Requirement: CONIPHER pre-run exclusion accounting
Before execution, the adapter SHALL flag against the fixed eligibility universe every mutation it does not export: estimator-unsupported mutations and mutations missing in any selected sample.

#### Scenario: Excluded before the run
- **WHEN** a mutation is not exported
- **THEN** it is recorded with its reason and stage, its pairs are unresolved `excluded`, and the agreement with the PhyClone pre-run exclusion set is reported

### Requirement: CONIPHER native output validation
A run SHALL be successful only if it exits with status zero and its native RDS exists, contains the required tree, cluster-assignment, merge, removal, and parameter fields, and maps back to exported identifiers.

#### Scenario: Non-zero exit with an RDS present
- **WHEN** CONIPHER writes its RDS and then exits non-zero
- **THEN** the run is a failure, the partial artifacts are retained, and no reconstruction is inferred from them

#### Scenario: Invalid or missing output
- **WHEN** the RDS or a required field is missing, a tree contains a cycle or duplicated node, or a tree references an unknown cluster
- **THEN** the run is classified `invalid_output`, the case is retained in reports, and all its pairs are unresolved `run_failed`

#### Scenario: Valid edge cases
- **WHEN** a valid run has a single cluster, or a biological trunk cluster that carries mutations
- **THEN** the output is accepted and the trunk is treated as a biological clone

### Requirement: CONIPHER failure classification
Every unsuccessful CONIPHER case SHALL be classified as unsupported input, preprocessing failure, no valid reconstruction, numerical failure, memory limit, timeout, invalid output, incomplete uncertainty extraction, or stability concern, and retained in reports.

#### Scenario: Native refusal
- **WHEN** CONIPHER stops because its largest cluster is below the minimum cluster size
- **THEN** the case is classified `unsupported_input` with the native message retained

#### Scenario: Resource limit
- **WHEN** a run exceeds its declared safety limit or memory limit
- **THEN** the failure class and execution record are kept, and the limit is not relaxed without a recorded manifest revision

#### Scenario: Run reuse refused
- **WHEN** a prior run's settings, input hashes, pinned identity, or allocation differ from the requested run
- **THEN** the prior run is not reused

### Requirement: Final mutation and cluster mapping
The adapter SHALL derive each exported mutation's final native cluster from the RDS per-mutation cluster table, after merges and copy-number removals. Merges, removals, and tree membership are cross-checked. Label-substitution text outputs are never used.

#### Scenario: Chained merges and overlapping labels
- **WHEN** clusters merge in a chain or a merged label is a substring of another label
- **THEN** each mutation maps to its correct final cluster

#### Scenario: Native removal
- **WHEN** a mutation's cluster is removed for copy number, falls below the minimum cluster size, or is absent from the default tree
- **THEN** the mutation stays in the universe and its pairs are unresolved `excluded` at stage `conipher-native`, never assigned a biological state

### Requirement: Mutation relationships from the CONIPHER default tree
The adapter SHALL convert CONIPHER's native default tree into the mutation-pair relationship table, using parent-to-child edge orientation and treating the trunk cluster as a biological clone.

#### Scenario: Representative chosen natively
- **WHEN** another alternative tree has a lower sum-condition error or a higher edge-probability score
- **THEN** the representative is still the native default tree, and no truth or reference field influences the choice

#### Scenario: Hand-checked relationships
- **WHEN** a hand-built default tree with relabelled clusters is converted
- **THEN** all four biological states match the expected states, and trunk mutations are ancestral to every other retained mutation

### Requirement: Alternative-tree support
The adapter SHALL export a separately labelled, unweighted fraction of relationships over the unique native alternative trees, with the number of unique alternatives as the denominator. Native tree scores SHALL be kept as diagnostics and never used as weights.

#### Scenario: Two-tree fixture
- **WHEN** two unique alternative trees are summarized
- **THEN** supports equal the hand-computed fractions, the denominator is two, and rows carry the unweighted-unique-alternative normalization label

#### Scenario: Duplicate alternative
- **WHEN** two alternatives have identical topology
- **THEN** they count once

#### Scenario: Incomplete extraction
- **WHEN** an alternative tree cannot be parsed or mapped
- **THEN** the alternative-support output is classified `incomplete_uncertainty_extraction`, and the valid default-tree output is retained separately

#### Scenario: Single alternative
- **WHEN** CONIPHER returns one alternative
- **THEN** the output is still labelled an alternative set and makes no posterior-certainty claim

### Requirement: Forced, inferred, and merge-induced pairs
Summaries SHALL report `cluster_forced` pairs (same input cluster) separately from inferred pairs. Among inferred pairs, they SHALL report separately the same-clone pairs that arise only from native cluster merging.

#### Scenario: Merge-induced same clone
- **WHEN** two mutations from different input clusters end in one merged native cluster
- **THEN** the pair is inferred, not `cluster_forced`, and is counted among merge-induced pairs
