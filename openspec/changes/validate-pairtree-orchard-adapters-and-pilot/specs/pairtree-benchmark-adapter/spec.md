# Spec Delta

## Purpose

Runs Pairtree on the shared `.ssm`/`.params.json` input under a declared and recorded configuration, validates its native `.npz` output, and summarizes it as mutation-level relationships with labelled documented tree-probability support.

## ADDED Requirements

### Requirement: Declared Pairtree configuration
Every Pairtree run SHALL use external clusters from a labelled shared preprocessing artifact. It SHALL use a configuration declared in the Pairtree/Orchard panel manifest that covers the seed, parallelism, number of tree chains, trees per chain, burn-in, thinning, φ fitter and φ iterations. Every setting is passed explicitly.

#### Scenario: Settings recorded
- **WHEN** a Pairtree run finishes
- **THEN** its execution record lists every declared setting, the seed, the CPU allocation, the thread limits, the pinned Pairtree commit, and the image identity

#### Scenario: Increased-effort variant labelled
- **WHEN** a run uses more tree chains or more trees per chain than the primary configuration
- **THEN** it is labelled as an increased-effort variant and is never pooled with primary-configuration outputs

#### Scenario: Native clustering not used
- **WHEN** a Pairtree input is prepared for a primary run
- **THEN** clusters come only from the shared preprocessing artifact, and Pairtree's own clustering is not run

### Requirement: Pairtree native output validation
A Pairtree run SHALL be successful only if all of the following hold:
- it exits with status zero;
- its `.npz` exists;
- it contains `struct`, `count`, `phi`, `llh` and `prob` with consistent lengths and finite values;
- every tree structure is a valid rooted tree over the exported clusters.

#### Scenario: Non-zero exit with output present
- **WHEN** Pairtree writes an `.npz` and then exits non-zero
- **THEN** the run is a failure, the partial artifacts are retained, and no reconstruction is inferred from them

#### Scenario: Invalid or missing output
- **WHEN** the `.npz` or a required key is missing, key lengths disagree, or a parents vector contains a cycle or references an unknown node
- **THEN** the run is classified `invalid_output`, it is retained in reports, and all its pairs are unresolved `run_failed`

#### Scenario: Polyclonal root
- **WHEN** a valid tree gives the artificial root more than one child
- **THEN** the output is accepted, and mutations in different root children are on separate branches

### Requirement: Pairtree failure classification
Every unsuccessful Pairtree case SHALL be classified as unsupported input, preprocessing failure, no valid reconstruction, numerical failure, memory limit, timeout, invalid output, incomplete uncertainty extraction, or stability concern, and SHALL be retained in reports.

#### Scenario: Resource limit
- **WHEN** a run exceeds its declared safety limit or memory limit
- **THEN** the failure class and the execution record are kept, and the limit is not relaxed without a recorded manifest revision

#### Scenario: Run reuse refused
- **WHEN** a prior run's settings, input hashes, pinned identity, or allocation differ from the requested run
- **THEN** the prior run is not reused

### Requirement: Pairtree representative tree
The adapter SHALL choose as the representative the tree with the maximum documented native `prob`, computed explicitly over the returned trees and never taken from an array position. It SHALL record whether that tree is at index 0 and whether it also has the maximum log-likelihood.

#### Scenario: Best tree not first
- **WHEN** a fixture places the maximum-`prob` tree at a non-zero index
- **THEN** that tree is the representative

#### Scenario: No truth influence
- **WHEN** the representative is chosen
- **THEN** no truth, reference, or archived output field is read

### Requirement: Pairtree documented tree-probability support
The adapter SHALL export a separately labelled support table that weights each unique returned tree by its native `prob`. The rows carry the normalization `pairtree_documented_tree_probability`. Search counts, per-chain acceptance rates, and the native pairwise cluster-relation posterior are recorded only as diagnostics.

#### Scenario: Two-tree fixture
- **WHEN** two trees with known `prob` weights are summarized
- **THEN** each pair's state supports equal the hand-computed weighted sums, and the four states plus unresolved mass sum to one

#### Scenario: Invalid weights
- **WHEN** weights are non-finite, negative, or do not sum to one within tolerance
- **THEN** the support output is classified `incomplete_uncertainty_extraction`, and the valid representative output is retained separately

#### Scenario: Search counts not a second weight
- **WHEN** support is computed
- **THEN** `count` is not multiplied into the documented `prob`, which already includes it

### Requirement: Pairtree forced and inferred pairs
Summaries SHALL report `cluster_forced` pairs (same input cluster) separately from inferred pairs. Because Pairtree neither merges nor splits supplied clusters, no merge-induced category is reported.

#### Scenario: Fixed partition
- **WHEN** a Pairtree output is mapped
- **THEN** every mutation's node is the node of its input cluster, and any mismatch makes the run `invalid_output`
