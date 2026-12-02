# Design

## Context

What already exists:

- `consensus.fit_tree` is a deterministic sum-rule binomial fitter over a tree and the original observations.
- Each run writes `execution.json` with `emulated`, the wall time, peak RSS and the failure class.
- Adapters export final partitions and exclusions.
- Evaluation records hold the D1 truth CCF, clone labels and noise/loss labels, separately from inputs.
- `clustervars-sensitivity` mode already runs Pairtree's clusterer as a shared step.

## Goals / Non-Goals

**Goals:**

- One common scoring model for fit.
- Truth is read only by the scorer.
- Every level and budget is prespecified.

**Non-Goals:**

- Comparing native likelihoods across tools (§14).
- A combined robustness score.

## Decisions

### D1. Read-count fit

`fit_tree` on each method's representative, using the original observations, restricted to the mutations every method retains (`pool-common` set). The per-mutation log-likelihood is reported. The all-retained set is reported separately.

### D2. CCF MAE and V-measure

The CCF comes from each method's exported per-mutation cellular prevalence, which every adapter already writes. Methods without one are marked `not_applicable`; nothing is derived for them. V-measure uses `sklearn.metrics.v_measure_score`, pinned in the host requirements, or an equivalent hand-tested implementation if scikit-learn is unavailable.

### D3. Outlier labels

PhyClone clone `-1`, CONIPHER-removed mutations and any adapter exclusion count as predicted outliers. Truth: the CONIPHER_Noise noise flag and the FS-CRP lost-mutation set. Precision and recall are per tumour and aggregated over tumours.

### D4. Recommended-workflow mode

Each tool's documented default preprocessing is pinned in the robustness plan with citations to the upstream README. CONIPHER uses the integrated PyClone v0.13.1 path in its existing Bioconda image.

### D5. Perturbation levels — open decision for the user

Proposed:

- Purity multiplied by (1 ± δ) for δ ∈ {0.05, 0.10}, clipped to (0, 1].
- CN: with probability q ∈ {0.1, 0.2}, shift each segment's major CN by ±1, never to 0.

Seeds are in a `robustness-perturb` namespace. Recorded in `robustness_plan.json` before any run.

### D6. Effort multiples and budgets — open decision for the user

Proposed:

- Effort multiples {1, 4, 16} × the frozen setting. This means iterations or chains for PhyClone, Pairtree and Orchard, and the alternative-tree search for CONIPHER. fastBE is deterministic, so it gets one level only.
- Resource budgets of {0.25, 1, 4} CPU-hours per job.
- The subset is a balanced 20 tumours from the uncertainty panel.

## Risks / Trade-offs

- The recommended-workflow mode changes clustering, so its pair tables are compared at mutation level only (§9.3).
