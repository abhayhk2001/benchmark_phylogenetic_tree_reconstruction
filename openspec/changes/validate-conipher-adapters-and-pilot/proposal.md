# Proposal

## Why

The benchmark needs four comparator adapters, and CONIPHER is the next one (plan: `../openspec_conipher_adapters_and_pilot_plan.md`). Its pinned image and official example work, but its input conversion, cluster merging/removal, and default/alternative-tree semantics have not been validated against the shared canonical and pair-table contract. A working toy example does not verify them on the selected datasets. Choosing CONIPHER next does not change scientific scoring, method weights, or PhyClone's focal role.

## What Changes

- Add one deterministic, observation-only estimator for the derived frequency fields CONIPHER needs: observed mutation copy number and CCF under a declared one-mutant-copy assumption. Later frequency-based adapters and count-bootstrap replicates can reuse it. Canonical records and PhyClone exports are unchanged.
- Export the existing canonical cases and shared initial partitions as CONIPHER tree-building-only inputs, with prefix-safe, reversible identifiers and pre-run exclusions accounted against the fixed universe.
- Run pinned CONIPHER through the existing wrapper; validate the native RDS, including the default tree, the unique alternative trees, merged/removed clusters, and QC fields; classify every failure.
- Export the native default tree as the representative relationship table, and a separately labelled unweighted fraction over unique native alternative trees. Add a backward-compatible normalization label to the shared pair table.
- Qualify the 26 planned D1/D2/D3 case/mode outcomes. Run a native x86-64 pilot on the representative and hard cases: five R seed bundles, an increased alternative-search-effort variant, and a same-seed repeat. Report resources, failures, and setting recommendations.

## Capabilities

### New Capabilities

- `conipher-benchmark-adapter`: Declared CONIPHER configuration, checked tree-building inputs, controlled execution, native RDS validation, failure classification, final mutation/cluster mapping, and mutation-pair relationships with labelled alternative-tree support.

### Modified Capabilities

None in `openspec/specs/`. This change adds requirements to two capabilities that the active change `validate-phyclone-adapters-and-pilot` introduces and has not yet archived:

- `benchmark-canonical-data`: ADDED observation-derived frequency inputs and a pair-table normalization label.
- `benchmark-pilot-readiness`: ADDED a comparator panel derived from the frozen PhyClone panel, plus CONIPHER pilot variants and their assessment.

These deltas are ADDED-only, use requirement names distinct from PhyClone's, and modify none of its requirements, so they sync in either archive order. `benchmark-environments` and `dataset-acquisition` are reused unchanged.

## Impact

- New scripts, tests, and fixtures under `benchmarking/scripts/` and `benchmarking/tests/`; `manifests/conipher_panel.json`; `docs/conipher_output_semantics.md`; `reports/conipher_adapter_validation.md` and `reports/conipher_pilot.md`.
- `scripts/canonical.py`: `pair_rows` gains an optional normalization label whose default keeps PhyClone output byte-identical. Other shared code, the loaders, `manifests/phyclone_panel.json`, and the `conipher` image are not changed.
- Canonical data, derived tables, RDS extracts, and run outputs stay under git-ignored `data/` and `runs/`. D3 identifiers and derived tables never reach `reports/`.
- **Dependency:** the PhyClone change must stay active, with its shared deltas intact. Archive this change only after that one.
- The pilot requires a native x86-64 Linux host. On the emulated development host, only correctness evidence can be produced.
- Out of scope: other comparator adapters; changes to canonical eligibility (including a CONIPHER-native fractional-CN sensitivity); single-biopsy runs; the fresh simulation grid; production count bootstrap; accuracy or calibration against truth or references; cross-method consensus; and image or data publication.
