# Design

## Context

See proposal.md (Why).
- `canonical.pair_rows(universe, trees, ..., denominator)` already turns integer-count tree lists into four-state pair masses. Unresolved mass (`excluded`, `lost_or_outlier`, `run_failed`) is kept, and normalisation is labelled.
- The adapters already extract each method's §11.2 representative and its native candidates: Pairtree/Orchard `.npz` trees, CONIPHER alternatives, PhyClone trace topologies, and fastBE's single best-fit tree.
- `evaluate.score_pairs` scores any pair table against a reference.

## Goals / Non-Goals

**Goals:** a deterministic, prespecified consensus choice per method and case, with its reasons recorded and a fit diagnostic that cannot silently change the choice.

**Non-Goals:** building new trees; cross-method consensus trees; tuning the rule on outcomes.

## Decisions

### D1. Resampling support

The replicate representatives enter `pair_rows` as `{"count": 1, ...}` with `denominator = B`, so a failed replicate's mass is `run_failed`. The normalisation label is `count_bootstrap_replicates`. Each replicate has weight 1/B (§11.3, equal weight). No new aggregation code is written.

### D2. Consensus rule (decided 2026-11-30)

**Pool.** For method M and case c:
- the B replicate representatives;
- M's native candidates on the original input: all returned Pairtree/Orchard trees, CONIPHER alternatives, and distinct PhyClone trace topologies. fastBE contributes only its best-fit tree, because it has no native alternatives;
- M's original-input representative.

Trees with an identical topology and assignment signature are deduplicated, keeping their first position in the tie-break order.

**Score.** For candidate T, sum over every universe pair (a, b) where T resolves both mutations:

`S(T) = Σ_pairs  s_T(a,b) / (1 − u(a,b))`

- `s_T(a,b)` is the resampling support for T's own relation of a and b (one of the four states).
- `u(a,b)` is that pair's unresolved fraction.
- A pair with `u = 1` contributes 0.
- A pair T leaves unresolved (an excluded mutation, or clone −1) contributes 0.

`S(T)` is reported with the mean unresolved fraction over the scored pairs and with the number of pairs T resolves.

**Tie-break.** If scores are equal to within 1e-9 relative tolerance, take the original-input representative first, then native candidates in native order, then the lowest replicate index.

**Reasons (as recorded):**
1. §12.3 forbids building a tree by voting on edges. Picking an existing tree guarantees a coherent, realisable topology.
2. Summing support for each tree's own relations is the pair-level analogue of a medoid (maximum expected pairwise agreement). It is easy to explain and uses the primary consensus object (§12.1) directly.
3. A wider pool lets a native alternative win when it fits the ensemble better than any replicate representative. That is the purpose of comparing native and consensus summaries.
4. Conditioning on resolved replicates keeps a pair that is excluded in some replicates from lowering every tree's score equally. Equal lowering adds noise to the comparison without adding information. The unresolved fraction is reported, so this choice stays visible.
5. Applying the rule per method only keeps it inside the method's own ensemble. Cross-method agreement stays a separate quantity (§10, §12.4).

### D3. Original-evidence validation (flag, never reject)

**Common fitter.** It is pure Python/scipy and applied identically to every pool tree.
- For each sample, node proportions satisfy `η_node ≥ 0` and `Σ η ≤ 1`. Prevalence is `φ_node = Σ_{subtree} η` (the tree sum rule).
- The expected VAF of observation i is `ω_i · φ_node(i)`, where ω comes from the declared policy.
- The objective is the binomial log-likelihood of the **original** counts, maximised with SLSQP from a deterministic start.
- To keep trees with different exclusions comparable, the log-likelihood is computed over the pool-common set: mutations that every pool tree assigns to a non-lost node.

**Rule.** Report the consensus tree's log-likelihood, the native representative's, and the consensus rank in the pool. Set `fit_flag = below_pool_median` when the consensus rank is below the median. The flag never changes the selection.

**Reasons:** a fit check that could veto the choice would make selection depend on a likelihood the method may not share, and would bring method-specific modelling back in. Flagging keeps the check informative and the rule fixed in advance. The pool median is scale-free and needs no tuned threshold.

### D4. Deferred unresolved-pair sensitivities (recorded 2026-11-30, not run in this change)

These are implemented later as labelled variants (`unresolved_rule`). They are not to be chosen by looking at outcomes:
- **(i) zero support:** use the unconditional `pair_rows` support `s_T(a,b)`, so unresolved mass counts as disagreement;
- **(ii) threshold drop:** drop pairs with `u(a,b) > 0.5` and condition the rest as in D2;
- **(iii) resolved-fraction weighting:** weight each conditional term by `1 − u(a,b)`.

The primary rule is labelled `unresolved_rule = conditional_resolved`.

### D5. Outputs

Each method and case gets:
- the resampling-support pair table (D1);
- a selection record (pool composition, scores, tie-break path, fit table, flag);
- the chosen tree as a single-tree pair table (via `pair_rows` with one tree), so `evaluate.score_pairs` treats representative and consensus summaries the same way.

Outputs go under git-ignored `runs/`. Reports aggregate them and never publish D3 identifiers.

## Risks / Trade-offs

- [The conditional score favours trees that agree with a few resolved replicates on pairs that are mostly unresolved] → The unresolved fraction is reported, and variants (ii)/(iii) are the planned checks.
- [Large PhyClone pools (many trace topologies)] → Deduplicate by signature. Scoring is O(pool × pairs) and reuses `pair_rows` signature templates.
- [Fitter local optima] → A deterministic start (proportions from pooled cluster VAFs) and a fixed fitter applied to every tree, so any bias is shared.
- [The pool-common mutation set is small when exclusions vary a lot] → Report its size, and set the flag to `not_assessable` when it is empty.

## Migration Plan

This change is additive only. No existing pair table, metric or report changes.

## Open Questions

None that affect the specs or the tasks.
