# Design

## Context

See proposal.md (Why). Canonical cases store per-observation `alt_counts`, `ref_counts`, `depth`, `purity` and allele-specific CN (`docs/canonical_schema.md`). `derived_inputs.estimators(policy)` turns observations into frequencies and ω. The v2 policy uses `estimate_multiplicity`/`omega_multiplicity`, and it is a pure function of the observations, so it re-runs unchanged on a replicate. Each preprocessing mode supplies a partition: the estimated clusterer, synthetic oracle, archived study or clustervars. `evaluation_panels.runner_guard` refuses main-benchmark cases that are not in the locked panel.

## Goals / Non-Goals

**Goals:**
- record the 2026-11-30 decisions and their reasons in a form an implementer cannot misread;
- make replicates deterministic, paired across methods, and auditable.

**Non-Goals:**
- choosing B or the beta-binomial scope;
- modelling purity/CN uncertainty;
- changing any estimator or adapter.

## Decisions

### D1. Baseline smoothing: Jeffreys pseudocount on every entry, fixed p (decided 2026-11-30)

`p̂ = (a + 0.5)/(d + 1)` for every measured entry with `d > 0`, then `a* ~ Binomial(d, p̂)`.

**Reasons (as recorded):**
1. Plain `p̂ = a/d` cannot vary when `a = 0` or `a = d`. Every replicate would copy the observed count, so the bootstrap would show false certainty in exactly the presence/absence calls that set tree shape.
2. α = 0.5 (Jeffreys) is the smallest standard pseudocount that breaks this degeneracy. It is the invariant (Jeffreys) prior for a binomial proportion.
3. The bias is small and shrinks with depth: at most 0.5/(d + 1), about 0.0005 VAF at 1000× and 0.005 at 100×.
4. Smoothing every entry, not only `a ∈ {0, d}`, avoids a threshold rule and a discontinuity at the edges. All entries are treated the same way.
5. Keeping `p̂` fixed, rather than drawing `p ~ Beta(a + α, d − a + α)` first, keeps the baseline a pure binomial. Drawing `p` would add overdispersion and blur the line between the baseline and the beta-binomial sensitivity analysis.

**Alternatives considered:** Laplace α = 1, which has more bias; edge-only smoothing, which is discontinuous; draw-p-first, which mixes into the sensitivity analysis.

**Fixed elements:** `depth`, `purity`, CN, `status = missing`, `depth = 0`, and canonical exclusions are copied unchanged. A missing or zero-depth entry is never resampled into a measured one. Clipping and estimator eligibility come from re-running the declared policy, never from copying.

### D2. Beta-binomial dispersion: per-case ML over the shared partition, clamped, with a collection fallback (decided 2026-11-30)

**Model.** For eligible observation `i` of mutation `v` in sample `s`, with cluster `k` from the case's **original-input** partition for the run's preprocessing mode:

`a_i ~ BetaBinomial(d_i, μ_i, ρ)`, with `μ_i = ω_i · φ_ks`.

Here `ω_i` comes from the declared policy's ω function. Mean/ICC parameterisation: `α = μ(1−ρ)/ρ`, `β = (1−μ)(1−ρ)/ρ`, and `Var = d μ(1−μ)(1 + (d−1)ρ)`.

**Estimation steps.**
1. Drop observations that are excluded, missing, zero-depth or ω-ineligible, and cluster-sample pairs with fewer than 3 eligible mutations.
2. Set `φ_ks = Σ a_i / Σ (d_i ω_i)` (pooled moment estimate). Clip `μ_i` to `[1e-6, 1 − 1e-6]`.
3. Maximise the summed beta-binomial log-likelihood over `log ρ` on `[log 1e-4, log 0.1]`, using bounded scalar optimisation (scipy `minimize_scalar`, `bounded`).
4. If fewer than 5 informative cluster-sample pairs remain, use the median per-case ρ of the case's collection (D1 family, D2, D3) and record `rho_source = collection_median`. If the collection has no informative case, use the floor 1e-4 and record `rho_source = floor`.

**Resampling.** Replicate counts are drawn from `BetaBinomial(d, p̂, ρ)`, where `p̂` is the D1 smoothed value. Only the dispersion changes, so the two resamplers differ in exactly one respect.

**Reasons (as recorded):**
1. The estimate is method-independent: it uses the frozen shared partition every method already receives, not any method's output.
2. It comes from the data rather than a guessed grid, so the sensitivity analysis reflects each case's real overdispersion.
3. There is no truth leakage: neither true clusters nor generator noise labels are read, except that synthetic-oracle mode's partition is the oracle input itself, which already holds by design.
4. On clean simulated data, ρ should sit near the floor. The per-case ρ table is therefore a sanity diagnostic. It is reported, not asserted, because generator read models differ.
5. The clamp guards against degenerate fits, such as tiny clusters or a boundary MLE. The collection fallback covers small cases without inventing a value.

**Alternatives considered:** a fixed ρ grid, which is simple but is a sweep rather than an estimate and costs one run per value; one pooled ρ per collection, which hides between-case variation; ρ fitted from truth, which is leakage and was rejected.

### D3. Seeds and pairing

- Replicate seed: `int(sha256("count-bootstrap|<resampler>|<case_id>|<b>"), 16) mod 2^63`. The `count-bootstrap` namespace is disjoint from the `d1-grid` and `d1-calibration` namespaces.
- Tool seed per replicate: `sha256("count-bootstrap-tool|<case_id>|<b>")`. This follows the protocol rule of one seed per count replicate, shared by every stochastic method.
- The replicate case directory is written once with `canonical.write_case`. Its metadata records the base case hash, resampler, ρ and `rho_source`, the seed and `b`. Every method's export reads those bytes.

### D4. Execution

The driver loops case × b × method. It calls each existing runner with phase `main-benchmark` and `--panel uncertainty`, so `runner_guard` enforces the lock. It records exit status, and failures become `run_failed`. Representative extraction follows §11.2 and lives in the adapters. Emulated smoke runs use a non-main phase on archived qualification cases.

## Risks / Trade-offs

- [Clustering re-runs per replicate, so partitions differ between replicates] → This is intended (§11.1 step 4, "apply the declared preprocessing policy"). ρ uses only the original-input partition, so the resampler itself never depends on a replicate's clustering.
- [Pseudocount creates low-level reads where a = 0] → The bound is 0.5/(d+1). A per-case count of `a = 0` entries that became non-zero is reported, so any threshold-sensitive method effect can be read off.
- [ρ fit unstable on low-depth D3 samples] → Clamp plus fallback, with `rho_source` reported per case.
- [Cost: the beta-binomial doubles the run budget] → Scope is decided at the settings freeze. The code supports any panel subset and any B.

## Migration Plan

This change is additive only. No existing artifact, manifest or report changes. Rollback means deleting `scripts/count_bootstrap.py` and the ignored replicate roots.

## Open Questions

- B for each resampler and the beta-binomial panel subset. These are settled at the settings freeze after native pilot timing and change no requirement here.
