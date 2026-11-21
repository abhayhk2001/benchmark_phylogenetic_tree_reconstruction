# Proposal

## Why

The benchmark still needs three comparator adapters. Pairtree and Orchard come next because they take the same input pair, a `.ssm` table with `var_reads`, `total_reads` and `var_read_prob` plus a `.params.json` cluster file. Both also return a similar `.npz` set of candidate trees, and both are MIT-licensed. One checked export can therefore serve both tools. Their pinned images and official examples already run, but their input conversion, tree mapping and native support semantics have not been checked against the shared canonical and pair-table contract.

Choosing them next changes nothing about scientific scoring, method weights or PhyClone's role as the focal method. fastBE follows in a separate change, once its licence is confirmed.

## What Changes

- **ω export.** Add a pure, observation-only variant-read-probability function (ω_v) next to the existing one-mutant-copy estimator. It has the same unsupported-observation reasons, so later count-bootstrap replicates can call it unchanged. Existing frequency artifacts and the clustervars sensitivity export stay byte-identical.
- **Shared input artifact.** Export the existing canonical cases and frozen bundle-1 partitions as one hashed `.ssm`/`.params.json` artifact per case and mode. It uses `s<int>` variant identifiers, reversible sample codes, `garbage: []`, and pre-run exclusions recorded against the fixed universe. Pairtree and Orchard consume the same bytes.
- **Execution.** Run pinned Pairtree and Orchard through the existing wrapper with every search setting declared, and classify every failure.
- **Output extraction.** Map each `.npz` tree to the canonical tree form and pick the native representatives explicitly:
  - Pairtree: argmax of its documented `prob`;
  - Orchard: argmax of log-likelihood, never by array index.

  Export the representative pair tables and separately labelled native-support pair tables.
- **Weighted pair rows.** Add a backward-compatible weighted path to the shared pair table. Existing PhyClone and CONIPHER outputs stay byte-identical.
- **Qualification.** Run the 26 planned D1/D2/D3 case/mode outcomes for each tool.
- **Native pilots.** Run on native x86-64 Linux, using the representative and hard cases:
  - Pairtree: seed bundles × chain counts × samples per chain;
  - Orchard: seed bundles × beam widths, plus a same-seed repeat.

  Report resources, failures, stability and setting recommendations.

## Capabilities

### New Capabilities

- `pairtree-benchmark-adapter`: declared Pairtree configuration, controlled execution, native `.npz` validation, failure classification, representative selection, documented tree-probability support, and mutation-pair export.
- `orchard-benchmark-adapter`: declared Orchard configuration, controlled execution, native `.npz` validation, failure classification, maximum-likelihood representative selection, approximate candidate support, and mutation-pair export.

### Modified Capabilities

None in `openspec/specs/`. This change adds requirements to two capabilities introduced by the active, unarchived change `validate-phyclone-adapters-and-pilot` and extended by `validate-conipher-adapters-and-pilot`:

- `benchmark-canonical-data`:
  - ADDED observation-derived variant read probability;
  - ADDED the shared Pairtree/Orchard input artifact;
  - ADDED weighted native-support pair rows.
- `benchmark-pilot-readiness`:
  - ADDED the Pairtree/Orchard panel derived from the frozen source panel;
  - ADDED Pairtree and Orchard pilot variants and their assessment.

These deltas are ADDED-only. Their requirement names differ from those in both earlier changes, and they modify none of those requirements, so they sync in any archive order. `benchmark-environments` and `dataset-acquisition` are reused unchanged.

## Impact

- **New files:**
  - scripts, tests and fixtures under `benchmarking/scripts/` and `benchmarking/tests/`;
  - `manifests/pairtree_orchard_panel.json`;
  - `docs/pairtree_orchard_output_semantics.md`;
  - `reports/{pairtree,orchard}_{adapter_validation,pilot}.md`.
- **Shared-code edits:**
  - `scripts/derived_inputs.py` gains `omega()`;
  - `scripts/canonical.py` gains a weighted pair-row path.

  Both edits are additive and keep existing outputs byte-identical. The loaders, `manifests/phyclone_panel.json`, `manifests/conipher_panel.json` and the `pairtree`/`orchard` images do not change.
- **Restricted data:** canonical data, derived tables, `.npz` extracts and run outputs stay under git-ignored `data/` and `runs/`. D3 identifiers and derived tables never reach `reports/`.
- **Dependencies:** the PhyClone and CONIPHER changes stay active with their shared deltas intact. Archive this change only after both of them.
- **Host:** the pilots require a native x86-64 Linux host. The emulated development host produces correctness evidence only.
- **Out of scope:**
  - the fastBE adapter and licence confirmation;
  - multiplicity-aware frequency or ω estimation;
  - changes to canonical eligibility, including a fractional-copy-number sensitivity;
  - Pairtree `clustervars` as a reconstruction method (it is already a preprocessing mode);
  - the fresh simulation grid;
  - production count bootstrap;
  - accuracy and calibration;
  - cross-method consensus;
  - image or data publication.
