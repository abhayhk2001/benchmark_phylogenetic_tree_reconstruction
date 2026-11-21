# Proposal

## Why

Environments and datasets are in place (archived change `2026-11-20-prepare-benchmark-environments-and-data`), but no experiment can run until there is a checked path from acquired observations to tool inputs and back to comparable mutation-level relationships. The project owner has selected PhyClone as the sole focal method. Its trace, MAP, consensus, and topology outputs make it the first adapter to build and pilot, which covers the remaining Phase 1 adapter cross-check and hard-case timing for PhyClone, plus protocol Phases 2–3 for PhyClone. Choosing it first does not imply it is more accurate.

## What Changes

- Update the protocol so PhyClone is the only focal method, with CONIPHER joining Pairtree, fastBE, and Orchard as comparators. Equal scoring and weighting are unchanged.
- Add a method-independent canonical case representation: validated mutation–sample observations, provenance, eligibility and missingness flags, separately stored evaluation records, and labelled preprocessing modes.
- Add a method-independent mutation-pair relationship/support table (protocol §12.1). PhyClone produces it now and comparator adapters reuse it later.
- Add a PhyClone adapter with a declared outlier/loss configuration, input export cross-checked against archived inputs, pre-run exclusion accounting, controlled execution, native-output validation, and relationship/support extraction.
- Extend the run wrapper with an optional wall-clock safety limit that terminates the container and records a timeout. Apply the execution-record contract to every wrapped run, not only official examples.
- Run a prespecified D1/D2/D3 validation panel and a native x86-64 pilot, including a 30-clone, 8-sample hard case. Report failures, filtering, support semantics, seed and chain stability, and resources.

## Capabilities

### New Capabilities

- `benchmark-canonical-data`: Validated observation records and case metadata, eligibility and provenance, evaluation-record separation and leakage control, labelled preprocessing modes, and the method-independent mutation-pair relationship table.
- `phyclone-benchmark-adapter`: Declared PhyClone configuration, checked native inputs, controlled executions, native-output validation, failure classification, and mutation-level relationship/support summaries.
- `benchmark-pilot-readiness`: Prespecified validation/pilot panel, native-host resource and stability evidence, and explicit readiness gates that keep full-benchmark settings unfrozen.

### Modified Capabilities

- `benchmark-environments`: "Controlled execution record" now covers every wrapped execution and gains an optional safety limit with timeout classification and recorded CPU allocation.

## Impact

- New scripts, tests, and fixtures under `benchmarking/scripts/` and `benchmarking/tests/`. These are a panel manifest under `benchmarking/manifests/`, plus `reports/phyclone_adapter_validation.md` and `reports/phyclone_pilot.md`.
- `scripts/run_in_env.py` gains an optional `--timeout`. Existing invocations and records are unchanged.
- `../stage_1_benchmarking_protocol.md` is edited for the focal-method change and the stratum rationales.
- Canonical data, derived tables, and run outputs stay under git-ignored `data/` and `runs/`. D3 identifiers and derived tables are never written to `reports/`.
- The pilot requires a native x86-64 Linux host. Development on emulation can only provide correctness evidence.
- Out of scope: comparator adapters, the fresh simulation grid, production bootstrap panels, metrics against truth or references, cross-method agreement, figures, and image publication. Archived D1 cases are validation and pilot material only. They do not replace the fresh held-out experiments of protocol §5.4.
