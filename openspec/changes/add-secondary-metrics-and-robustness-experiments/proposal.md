# Proposal

## Why

Protocol §14 lists secondary metrics and diagnostics that the scorer does not compute. §9.4.3, §16 and §17.2 also describe experiments that have no code yet. The missing pieces are:

- **§14 metrics:**
  - common-model read-count fit;
  - mutation CCF mean absolute error;
  - clustering V-measure;
  - outlier precision and recall;
  - frequency-compatibility diagnostics;
  - seed and chain stability across bundles;
  - runtime, CPU-hour and peak-memory summaries.
- **§9.4.3, recommended-workflow experiment:** no mode lets each tool use its own preprocessing.
- **§16, robustness:** no purity or copy-number perturbation beyond the archived Copy_Number_Error stratum, and no increased-search-effort comparison.
- **§17.2, resource-budget comparison:** no quality-versus-cost curves at prespecified budgets.

## What Changes

- **New `scripts/secondary_metrics.py`:**
  - **Read-count fit.** Reuses `consensus.fit_tree`, the common sum-rule binomial fitter, so every method's representative is scored on the same eligible records. It never compares native objectives.
  - **CCF MAE.** Compares each method's per-mutation CCF with simulated truth (D1 only), over mutations the method resolves. Coverage is reported alongside.
  - **V-measure.** Computed between each method's final partition and the input partition, and between the final partition and truth on D1.
  - **Outlier precision/recall.** On CONIPHER_Noise and FS-CRP_Loss, compares method-excluded or outlier mutations with truth noise or loss labels read from evaluation records only.
  - **Frequency-compatibility diagnostic.** Sum-rule violation mass of the input frequencies under each representative tree, reported as a diagnostic and never as proof of impossibility.
  - **Seed stability.** The pairwise winner agreement across the five seed bundles on original inputs, and the number of distinct MAP topologies.
- **New `scripts/execution_summary.py`.** Aggregates every `execution.json` into failure-class counts (§17.3), wall time, CPU-hours and peak process-tree RSS, by tool, dataset, stratum and phase. Emulated records are flagged and excluded from sizing tables.
- **New `recommended-workflow` preprocessing mode:**
  - CONIPHER: integrated clustering with PyClone v0.13.1.
  - Pairtree and Orchard: `clustervars`.
  - PhyClone: PyClone-VI, which is its recommended workflow.
  - fastBE: has no native clusterer, so the mode uses the shared clusters, documented as such.
  - Results are reported separately from the common-preprocessing comparison.
- **Purity/CN perturbation stratum.**
  - A seeded perturbation of purity (±δ) and of allele-specific CN on a labelled subset of D1 clean tumours.
  - The levels are fixed in a manifest; this is an open decision.
  - Counts are unchanged and truth is untouched.
- **Search-effort and resource-budget comparisons.** Each method runs at prespecified effort multiples (1×, 4×, and so on) on a balanced subset. Quality and cost are reported per level. Whether apparent uncertainty persists after stabilisation is reported per pair.

## Capabilities

### New Capabilities

- `benchmark-secondary-metrics`: the §14 metrics and execution summaries.
- `benchmark-robustness-experiments`: the recommended-workflow mode, purity/CN perturbation, search-effort and resource-budget experiments.

### Modified Capabilities

None.

## Impact

- **Code:**
  - new `scripts/secondary_metrics.py`, `scripts/execution_summary.py` and `scripts/perturb_inputs.py`;
  - mode additions in `scripts/canonical.py` and the runners;
  - CONIPHER integrated-clustering command path in `scripts/run_conipher.py`.
- **Manifests:** `manifests/robustness_plan.json` (perturbation levels, effort multiples, budgets and subset), hash-locked.
- **Dependencies:** production runs need the settings freeze and the native host. Metric code is developed on qualification outputs.
- **Out of scope:** new simulators.
