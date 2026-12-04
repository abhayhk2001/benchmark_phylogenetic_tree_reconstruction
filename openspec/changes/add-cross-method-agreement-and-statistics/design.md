# Design

## Context

Pair tables follow `canonical.pair_rows`, with the masses `a_ancestor_b`, `b_ancestor_a`, `same_clone`, `separate_branches`, `unresolved` and `unresolved_excluded` over a fixed universe. `evaluate._prediction` and `_decision` already derive a winning state using canonical tie order. `evaluate.aggregate` and `paired_differences` bootstrap whole tumours with the `evaluation_bootstrap` seed.

## Goals / Non-Goals

**Goals:**

- One vote per method.
- Unresolved pairs never become a biological relation.
- Every weight and threshold is fixed in a manifest before main-phase scoring.

**Non-Goals:**

- A composite "best algorithm" score (§18).
- Pooling trees across methods (§12.4).

## Decisions

### D1. Vote definition

A method votes for the winning state of its pair row, using the same rule as `evaluate._decision`. A row with unresolved mass ≥ 0.5, or with no winner, casts no vote. Classes:

- `all_five`: five votes, all the same state.
- `four_of_five`: at least four identical votes.
- `discordant`: at least two votes for different states, and neither of the above applies.
- `insufficient_votes`: fewer than two votes, or two or three votes that all agree. The latter does not meet either agreement threshold and has no dissent.

The two input families are kept separate: native representatives and per-method consensus selections each get their own agreement table.

### D2. Stability threshold τ — open decision for the user

Proposed default: τ = 0.90, matching one of the §13.3 thresholds. Alternatives: 0.70 or 0.95. The value is recorded in `analysis_plan.json` with its decision date before any main-phase scoring. Until then the code requires τ as an argument and has no default.

### D3. Balanced weights

The aggregate over D1 primary families gives each family weight 1/2. Within a family, each tumour has equal weight. Robustness strata (CONIPHER_Noise, Copy_Number_Error, FS-CRP_Loss) are never pooled into the primary aggregate (§5.5). They are reported individually, and FS-CRP_Loss is labelled PhyClone-originated. Bootstrap resampling is stratified by family: tumours are resampled within each family and then weighted.

### D4. Multiplicity — open decision for the user on the hypothesis list

Correction method: Holm–Bonferroni at family-wise α = 0.05, as proposed. The hypothesis list is open. Proposed: paired F1 and Brier differences of PhyClone against each comparator, on each primary family, under estimated-pyclone-vi and synthetic-oracle. Every other comparison is reported as an effect size with an interval and no p-value. The list is frozen in the manifest before scoring.

P-values come from the paired tumour bootstrap: the two-sided proportion of draws on the opposite side of zero, doubled and capped at 1.

## Risks / Trade-offs

- Agreement counts depend on which pairs every method resolves. The table therefore always reports `methods_resolved`, and summaries are given both on the all-five-resolved subset and on all pairs.
