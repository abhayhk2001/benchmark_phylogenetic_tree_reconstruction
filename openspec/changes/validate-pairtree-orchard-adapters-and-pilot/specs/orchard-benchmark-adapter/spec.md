# Spec Delta

## Purpose

Runs Orchard on the shared `.ssm`/`.params.json` input under a declared and recorded configuration, validates its native `.npz` output, and summarizes it as mutation-level relationships with a maximum-likelihood representative and labelled approximate candidate support.

## ADDED Requirements

### Requirement: Declared Orchard configuration
Every Orchard run SHALL use external clusters from a labelled shared preprocessing artifact. It SHALL use a configuration declared in the Pairtree/Orchard panel manifest that covers the seed, CPU cores, number of instances, beam width, expansion factor, branching factor, maximum placements, node order, model, and the monoprimary and zero-probability flags. Every setting is passed explicitly, so no default depends on the host's core count.

#### Scenario: Settings recorded
- **WHEN** an Orchard run finishes
- **THEN** its execution record lists every declared setting, the seed, the CPU allocation, the thread limits, the pinned Orchard commit, and the image identity

#### Scenario: Host-dependent default prevented
- **WHEN** an Orchard command is built
- **THEN** it passes the number of CPU cores and the number of instances explicitly, and a command without them is rejected

#### Scenario: Increased-effort variant labelled
- **WHEN** a run uses a beam width larger than the primary configuration
- **THEN** it is labelled as an increased-effort variant and is never pooled with primary-configuration outputs

### Requirement: Orchard native output validation
An Orchard run SHALL be successful only if all of the following hold:
- it exits with status zero;
- its `.npz` exists;
- it contains `struct`, `count`, `llh` and `prob` with consistent lengths and finite values;
- every tree structure is a valid rooted tree over the exported clusters.

#### Scenario: Non-zero exit with output present
- **WHEN** Orchard writes an `.npz` and then exits non-zero
- **THEN** the run is a failure, the partial artifacts are retained, and no reconstruction is inferred from them

#### Scenario: Invalid or missing output
- **WHEN** the `.npz` or a required key is missing, key lengths disagree, or a parents vector contains a cycle or references an unknown node
- **THEN** the run is classified `invalid_output`, it is retained in reports, and all its pairs are unresolved `run_failed`

### Requirement: Orchard failure classification
Every unsuccessful Orchard case SHALL be classified as unsupported input, preprocessing failure, no valid reconstruction, numerical failure, memory limit, timeout, invalid output, incomplete uncertainty extraction, or stability concern, and SHALL be retained in reports.

#### Scenario: Resource limit
- **WHEN** a run exceeds its declared safety limit or memory limit
- **THEN** the failure class and the execution record are kept, and the limit is not relaxed without a recorded manifest revision

#### Scenario: Run reuse refused
- **WHEN** a prior run's settings, input hashes, pinned identity, or allocation differ from the requested run
- **THEN** the prior run is not reused

### Requirement: Orchard maximum-likelihood representative
The adapter SHALL choose as the representative the returned tree with the maximum log-likelihood, computed explicitly and never taken from an array position. Ties preserve native output order, and the tie is recorded. The pinned source computes parsimony scores but does not use them to sort.

#### Scenario: Best tree not first
- **WHEN** a fixture places the maximum-log-likelihood tree at a non-zero index
- **THEN** that tree is the representative

#### Scenario: Tied log-likelihood
- **WHEN** two trees share the maximum log-likelihood
- **THEN** the tree that comes first in native output order is chosen, and the execution summary records the tie

### Requirement: Orchard approximate candidate support
The adapter SHALL export a separately labelled support table that weights each unique returned candidate by its native `prob`. The rows carry the normalization `orchard_approximate_candidate_support`. This support SHALL NOT be described as a posterior or as an enumeration of all plausible histories.

#### Scenario: Two-tree fixture
- **WHEN** two candidates with known `prob` weights are summarized
- **THEN** each pair's state supports equal the hand-computed weighted sums, and the four states plus unresolved mass sum to one

#### Scenario: Invalid weights
- **WHEN** weights are non-finite, negative, or do not sum to one within tolerance
- **THEN** the support output is classified `incomplete_uncertainty_extraction`, and the valid representative output is retained separately

#### Scenario: Candidate count not a quality measure
- **WHEN** reports present Orchard support
- **THEN** the number of returned candidates is shown only as a diagnostic, never as an uncertainty metric

### Requirement: Orchard forced and inferred pairs
Summaries SHALL report `cluster_forced` pairs (same input cluster) separately from inferred pairs. Because Orchard neither merges nor splits supplied clusters, no merge-induced category is reported.

#### Scenario: Fixed partition
- **WHEN** an Orchard output is mapped
- **THEN** every mutation's node is the node of its input cluster, and any mismatch makes the run `invalid_output`
