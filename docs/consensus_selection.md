# Resampling support and consensus selection

This document covers the resampling-support table and the choice of a single
consensus representative for each method (protocol §12.3), implemented in
`scripts/consensus.py`. The user decided the rule on **2026-11-30**. The
recorded reasons follow each decision. The rule is fixed in advance and is not
tuned on outcomes.

The rule applies **per method only**. Cross-method agreement stays a pair-level
quantity (§10, §12.4). Native consensus outputs, such as PhyClone's, are
evaluated separately within their own method and never enter the pool as
competitors (§12.3).

## D1. Resampling support

For method M and case c, the §11.2 representative tree of every count replicate
`b = 0 … B−1` enters the existing `canonical.pair_rows` as `{"count": 1, ...}`
with `denominator = B`.

- Each replicate has weight 1/B (§11.3, equal weight).
- A failed replicate contributes no tree, so its 1/B stays as `run_failed`
  unresolved mass.
- A mutation that a replicate excludes, or assigns to clone −1, contributes
  `excluded` or `lost_or_outlier` mass for that replicate only.
- Canonical preprocessing exclusions, which every replicate copies unchanged,
  are passed as `excluded` and make the whole pair `excluded`.
- The table has `identity = resampling_support` and
  `normalization = count_bootstrap_replicates`, so `evaluate.score_pairs`
  reports it with `support_source = resampling`.

No new aggregation code is written: the four-state masses come from
`pair_rows`.

Example: with B = 4, one failed replicate and three replicates that place a and
b in the same clone, `same_clone = 0.75` and `unresolved_run_failed = 0.25`.

## D2. Consensus rule (decided 2026-11-30)

### Pool

For method M and case c, in tie-break order:

1. M's **original-input representative**;
2. M's **native candidates** on the original input, in native order:
   - Pairtree and Orchard: every returned tree, in native array order;
   - CONIPHER: the native alternative trees, in native order;
   - PhyClone: the distinct trace topologies, in trace tree-index order;
   - fastBE: none, because fastBE returns a single best-fit tree (its pool is
     the original best-fit tree plus the replicate representatives);
3. the B **replicate representatives**, by replicate index (failed replicates
   contribute nothing).

Trees with an identical topology and assignment signature are deduplicated,
keeping the first position in this order. The signature is the set of
`(own mutations, clade mutations)` over nodes that carry mutations, plus the
set of mutations on clone −1. Two trees with the same signature give every
pair the same relation, so they always score the same.

The pool never contains a tree built by combining edges or relations across
trees, and never contains another method's trees.

### Score

For candidate T, sum over every universe pair (a, b) where T resolves both
mutations:

`S(T) = Σ_pairs  s_T(a,b) / (1 − u(a,b))`

- `s_T(a,b)` is the D1 resampling support for T's own relation of a and b
  (one of the four states, oriented as T orients it).
- `u(a,b)` is that pair's unresolved fraction (`excluded + lost_or_outlier +
  run_failed`).
- A pair with `u = 1` contributes 0.
- A pair that T leaves unresolved (an excluded mutation, or clone −1)
  contributes 0.

This primary rule is labelled `unresolved_rule = conditional_resolved`.

Each score is reported together with the number of pairs T resolves and the
mean unresolved fraction over those pairs.

### Tie-break

Scores within 1e-9 relative tolerance of the maximum are tied. Among tied
trees, take the original-input representative first, then native candidates
in native order, then the lowest replicate index. This is the pool order, so
the first tied tree in the pool is selected.

### Reasons (as recorded on 2026-11-30)

1. §12.3 forbids building a tree by voting on edges. Picking an existing tree
   guarantees a coherent, realisable topology.
2. Summing support for each tree's own relations is the pair-level analogue of
   a medoid (maximum expected pairwise agreement). It is easy to explain and
   uses the primary consensus object (§12.1) directly.
3. A wider pool lets a native alternative win when it fits the ensemble better
   than any replicate representative. That is the purpose of comparing native
   and consensus summaries.
4. Conditioning on resolved replicates keeps a pair that is excluded in some
   replicates from lowering every tree's score equally. Equal lowering adds
   noise to the comparison without adding information. The unresolved fraction
   is reported, so this choice stays visible.
5. Applying the rule per method only keeps it inside the method's own
   ensemble. Cross-method agreement stays a separate quantity (§10, §12.4).

## D3. Original-evidence validation (flag, never reject)

### Common fitter

One fitter, pure Python/scipy, is applied identically to every pool tree.

- For each sample, node proportions satisfy `η_node ≥ 0` and `Σ η ≤ 1`.
  Prevalence is `φ_node = Σ_{subtree} η` (the tree sum rule).
- The expected VAF of observation i is `ω_i · φ_node(i)`, where ω comes from
  the declared input policy (`omega_multiplicity` under v2). It is clipped to
  `[1e-6, 1 − 1e-6]`.
- The objective is the binomial log-likelihood of the **original** counts,
  maximised per sample with SLSQP from a deterministic start: each node's
  pooled VAF-derived prevalence, converted to proportions and scaled into the
  simplex.
- Observations that are missing, zero-depth or ω-ineligible are dropped.
- To keep trees with different exclusions comparable, the log-likelihood is
  computed over the **pool-common set**: the mutations that every pool tree
  assigns to a non-lost node.

### Rule

The selection record reports the consensus tree's log-likelihood, the native
representative's, and the consensus rank in the pool (1 = best). It sets:

- `fit_flag = below_pool_median` when the consensus log-likelihood is below
  the pool median;
- `fit_flag = not_assessable` when the pool-common set is empty;
- `fit_flag = none` otherwise.

The flag never changes the selection.

### Reason (as recorded on 2026-11-30)

A fit check that could veto the choice would make selection depend on a
likelihood the method may not share, and would bring method-specific modelling
back in. Flagging keeps the check informative and the rule fixed in advance.
The pool median is scale-free and needs no tuned threshold.

## D4. Deferred unresolved-pair sensitivities (recorded 2026-11-30)

These are not run in this change. They will be implemented later as labelled
`unresolved_rule` variants and analysed without choosing among them by
outcomes:

| `unresolved_rule` | Treatment of unresolved mass |
| --- | --- |
| `conditional_resolved` (primary) | divide support by the resolved fraction `1 − u` |
| `unconditional` | (i) zero support: use the unconditional `pair_rows` support, so unresolved mass counts as disagreement |
| `drop_above_0.5` | (ii) threshold drop: drop pairs with `u > 0.5`, condition the rest as in D2 |
| `weight_resolved` | (iii) resolved-fraction weighting: weight each conditional term by `1 − u` |

## D5. Outputs

For each method and case, under git-ignored `runs/consensus/`:

- `<method>/<case_id>/resampling_support_pairs.tsv.gz`: the D1 table;
- `<method>/<case_id>/selection.json`: pool composition, every score with its
  resolved-pair count and mean unresolved fraction, the tie-break path, the fit
  table, the pool-common set size and the flag;
- `<method>/<case_id>/consensus_pairs.tsv.gz`: the chosen tree as a single-tree
  pair table (`pair_rows` with one tree, `identity = consensus_selected`,
  `normalization = consensus_selected_tree`). It uses the same universe,
  denominator and exclusions as the representative table, so
  `evaluate.score_pairs` scores representative and consensus summaries the
  same way.

Reports aggregate these files and never publish D3 identifiers. Smoke and
qualification cases never publish comparative accuracy (no-peeking rule).
