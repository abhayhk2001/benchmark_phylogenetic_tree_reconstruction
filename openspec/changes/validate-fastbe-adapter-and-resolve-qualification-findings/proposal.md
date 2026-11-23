# Proposal

## Why

Four of the five reconstruction adapters are qualified on emulation: PhyClone 24/27, CONIPHER 23/26, Pairtree 24/26 and Orchard 25/26. fastBE has a pinned image and a passing official example but no adapter, so Phase 2 of the protocol ("all five algorithms have validated input and output adapters", §23.1) cannot finish.

Qualification also surfaced four issues that apply to every existing adapter. fastBE would inherit them:

1. **Noise-oracle cell lost.** All four tools classify the CONIPHER_Noise synthetic-oracle outcome as `unsupported_input`. Its 42 truth-noise mutations (truth clone `-1`) have no biological input cluster, so the whole oracle cell of the noise model-violation stratum is missing.
2. **Inferred coverage of 0.0000.** Every tool reports this on the CONIPHER_Noise estimated-mode outcome, while forced coverage is 1.0. It is either a defect in the coverage definition or a real collapse of the retained mutations into a single cluster. It has not been diagnosed.
3. **No positive perturbation qualified.** Because the panel rule is a literal sorted selection, it chose the loss-0.0 and CN-error-0.0 controls. Robustness strata (§16) therefore have no qualified positive-perturbation case.
4. **Unequal validation caps.** PhyClone's validation timeouts (K100 oracle and the hard-case oracle) ran under a 300-second wrapped-job cap, while the other tools had 900 seconds. Those failures cannot be compared across tools.

Fixing these before the native pilots and the settings freeze means the freeze change starts from a complete, comparable qualification for all five tools.

PhyClone remains the only focal method. Scoring and method weights are unchanged.

## What Changes

- **fastBE source contract.** Document from the pinned source:
  - input matrix format;
  - root column semantics and the expected frequency scale;
  - CLI defaults;
  - output files;
  - determinism and threads.

  The archived inputs use a VAF-scale cluster mean with a `dummy_root` column of 0.0. The protocol's synthetic clonal root (§3.3) is checked against the source before export.
- **Shared cluster frequency matrix.** A deterministic, observation-only sample × cluster matrix built from the existing one-copy estimator, with the synthetic root column prepended. The estimator and all existing exports stay byte-identical.
- **fastBE adapter.** Export, archived-input cross-check, wrapped execution, native-output validation, failure classification, canonical tree mapping, and a singleton representative pair table. fastBE has no native support table, by design (§3.1).
- **Oracle truth-noise exclusion.** In synthetic-oracle mode only, mutations whose truth clone is `-1` are pre-run exclusions with the reason `oracle_truth_noise`. They stay unresolved against the fixed universe. This is labelled oracle information, so estimated-mode exports are byte-identical.
- **Coverage diagnosis.** Determine the cause of the 0.0000 inferred coverage. Either fix it with a regression test, or document the definition and cause.
- **Qualification amendment panel.** A new hashed manifest that leaves every frozen panel unchanged. It declares:
  - noise-oracle reruns;
  - positive-perturbation FS-CRP loss and CN-error cases;
  - PhyClone reruns of its timed-out outcomes under the harmonized 900-second cap.

  It is executed for all five tools.
- **fastBE qualification and native pilot.** 26 validation outcomes plus the amendment outcomes. The native x86-64 pilot covers same-input repeats and thread variants.
- **Licence gate.** Request licence confirmation for fastBE and pearsim. The images and all derived artifacts stay local-only until it is confirmed.

## Capabilities

### New Capabilities

- `fastbe-benchmark-adapter`: declared fastBE configuration, frequency-matrix export, root-column convention, controlled execution, native output validation, failure classification, singleton representative, and mutation-pair export.

### Modified Capabilities

None in `openspec/specs/`. This change adds requirements to two capabilities introduced by the active, unarchived change `validate-phyclone-adapters-and-pilot` and extended by `validate-conipher-adapters-and-pilot` and `validate-pairtree-orchard-adapters-and-pilot`:

- `benchmark-canonical-data`:
  - ADDED shared cluster frequency matrix;
  - ADDED oracle exclusion of truth-noise mutations;
  - ADDED inferred-pair coverage definition.
- `benchmark-pilot-readiness`:
  - ADDED fastBE panel derived from the frozen source panel;
  - ADDED fastBE pilot variants and resource envelope;
  - ADDED qualification amendment panel;
  - ADDED harmonized validation caps.

These deltas are ADDED-only. Their requirement names differ from those in all three earlier changes, so they sync in any archive order. `benchmark-environments` and `dataset-acquisition` are reused unchanged.

## Impact

- **New files:**
  - scripts and tests: `scripts/fastbe_{panel,adapter,reports}.py`, `scripts/run_fastbe.py`, `scripts/amendments_panel.py`, plus tests and fixtures;
  - manifests: `manifests/fastbe_panel.json`, `manifests/qualification_amendments.json`;
  - docs: `docs/fastbe_output_semantics.md`;
  - reports: `reports/fastbe_{adapter_validation,pilot}.md`, `reports/qualification_amendments.md`.
- **Shared-code edits:**
  - `scripts/phyclone_preprocess.py` oracle path and `scripts/canonical.py` reasons: additive, and estimated-mode outputs stay byte-identical;
  - `scripts/canonical.py` or the report generators only if task 3.1 finds a defect.

  The four existing adapter reports are regenerated only where 3.1 or 3.4 changes their records. Frozen panel manifests are never edited.
- **Restricted data:** canonical data, derived tables and run outputs stay under git-ignored `data/` and `runs/`. D3 identifiers never reach `reports/`. fastBE- and pearsim-derived artifacts are not redistributed until their licences are confirmed.
- **Dependencies:** the three active changes remain active with their deltas intact. Archive this change after them.
- **Host:** the fastBE pilot requires native x86-64 Linux. Emulated evidence establishes correctness only.
- **Out of scope:**
  - the native pilots of the other four tools (their own changes);
  - the estimator/multiplicity and fractional-CN freeze decisions;
  - Orchard `-k`;
  - B and tumours per cell;
  - the fresh simulation grid and the pearsim `G=0` fix;
  - count bootstrap, biopsy subsetting, accuracy, calibration and cross-method consensus;
  - the recommended-workflow experiment;
  - image or data publication.
