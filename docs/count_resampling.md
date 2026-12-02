# Paired count resampling

This document covers the count resamplers for the common uncertainty experiment
(protocol §11.1), implemented in `scripts/count_bootstrap.py`. The user decided
the smoothing, the dispersion procedure and the seed rule on **2026-11-30**. The
recorded reasons follow each decision. B and the beta-binomial panel scope are
set at the settings freeze, not here.

## Resamplers

| Identifier | Draw for each measured entry (`d > 0`) |
| --- | --- |
| `binomial-jeffreys-v1` (baseline) | `a* ~ Binomial(d, p̂)` |
| `betabinomial-ml-v1` (sensitivity) | `a* ~ BetaBinomial(d, p̂, ρ)` |

Both use the fixed Jeffreys estimate `p̂ = (a + 0.5)/(d + 1)` and set
`ref* = d − a*`. The two resamplers differ in the dispersion ρ only.

The beta-binomial uses the mean/ICC parameterisation:
`α = p̂(1−ρ)/ρ`, `β = (1−p̂)(1−ρ)/ρ`, and
`Var(a*) = d·p̂(1−p̂)(1 + (d−1)ρ)`.

### Fixed elements

A replicate copies these unchanged from the original case: `depth`, `purity`,
`major_cn`, `minor_cn`, `normal_cn`, `status`, `eligibility_reasons`, the
coordinates and identifiers, and `provenance`. A `missing` or zero-depth entry
is never resampled into a measured one. Entries that canonical preprocessing
excludes are copied byte for byte. Clipping and estimator eligibility come from
re-running the declared input policy on the replicate, never from copying.

## D1. Baseline smoothing (decided 2026-11-30)

The baseline adds a Jeffreys pseudocount to every entry and keeps `p̂` fixed.

Reasons, as recorded on 2026-11-30:

1. Plain `p̂ = a/d` cannot vary when `a = 0` or `a = d`. Every replicate would
   copy the observed count, so the bootstrap would show false certainty in
   exactly the presence/absence calls that set tree shape.
2. α = 0.5 (Jeffreys) is the smallest standard pseudocount that breaks this
   degeneracy. It is the invariant (Jeffreys) prior for a binomial proportion.
3. The bias is small and shrinks with depth: at most 0.5/(d + 1), about
   0.0005 VAF at 1000× and 0.005 at 100×.
4. Smoothing every entry, not only `a ∈ {0, d}`, avoids a threshold rule and a
   discontinuity at the edges. All entries are treated the same way.
5. Keeping `p̂` fixed, rather than drawing `p ~ Beta(a + α, d − a + α)` first,
   keeps the baseline a pure binomial. Drawing `p` would add overdispersion and
   blur the line between the baseline and the beta-binomial sensitivity analysis.

Rejected alternatives: Laplace α = 1 (more bias), edge-only smoothing
(discontinuous), draw-p-first (mixes into the sensitivity analysis).

## D2. Beta-binomial dispersion (decided 2026-11-30)

ρ is estimated once per case by maximum likelihood. Truth is never read.

**Model.** Observation `i` of mutation `v` in sample `s` belongs to cluster `k`
in the case's **original-input** shared partition for the run's preprocessing
mode. Its counts follow `a_i ~ BetaBinomial(d_i, μ_i, ρ)` with
`μ_i = ω_i · φ_ks`. `ω_i` is the declared input policy's ω function
(`omega_multiplicity` under v2).

**Procedure.**

1. Drop observations that are excluded, missing, zero-depth or ω-ineligible.
   Drop cluster-sample pairs with fewer than 3 eligible mutations. The pairs
   that remain are *informative*.
2. Set `φ_ks = Σ a_i / Σ (d_i ω_i)` (pooled moment estimate). Clip `μ_i` to
   `[1e-6, 1 − 1e-6]`.
3. Maximise the summed beta-binomial log-likelihood over `log ρ` on
   `[log 1e-4, log 0.1]` with `scipy.optimize.minimize_scalar(method="bounded")`.
   The estimate is clamped to `[1e-4, 0.1]`. This gives `rho_source = case`.
4. With fewer than 5 informative pairs, use the median per-case ρ of the case's
   collection (the D1 family, D2 or D3), recording
   `rho_source = collection_median`. If the collection has no case with its own
   estimate, use the floor 1e-4 and record `rho_source = floor`.

Reasons, as recorded on 2026-11-30:

1. The estimate is method-independent. It uses the frozen shared partition every
   method already receives, not any method's output.
2. It comes from the data rather than a guessed grid, so the sensitivity analysis
   reflects each case's real overdispersion.
3. There is no truth leakage. Neither true clusters nor generator noise labels
   are read. The one exception is synthetic-oracle mode, whose partition is the
   oracle input itself, which already holds by design.
4. On clean simulated data, ρ should sit near the floor. The per-case ρ table is
   therefore a sanity diagnostic. It is reported, not asserted, because
   generator read models differ.
5. The clamp guards against degenerate fits, such as tiny clusters or a boundary
   MLE. The collection fallback covers small cases without inventing a value.

Rejected alternatives: a fixed ρ grid (a sweep rather than an estimate, with one
run per value), one pooled ρ per collection (hides between-case variation), and
ρ fitted from truth (leakage).

The resampler itself never depends on a replicate's clustering. Only the
original-input partition enters ρ. Preprocessing, including clustering, re-runs
on each replicate as §11.1 step 4 requires, so replicate partitions can differ.

## D3. Seeds and pairing

- Replicate seed: `int(sha256("count-bootstrap|<resampler>|<case_id>|<b>"), 16) mod 2^63`.
  The `count-bootstrap` namespace is disjoint from the `d1-grid`,
  `d1-calibration` and qualification seeds.
- Tool seed per replicate: `int(sha256("count-bootstrap-tool|<case_id>|<b>"), 16) mod 2^31`.
  Every stochastic method uses this seed for replicate `b`. It does not depend on
  the resampler, so the two resamplers stay paired as well.
- Each replicate is written once with `canonical.write_case`. Its
  `metadata.count_resampling` records the base case hash, resampler, ρ,
  `rho_source`, `b` and the seed. Every method's export reads those bytes.

## Diagnostics

Per case, the estimator reports ρ, `rho_source`, the number of informative
cluster-sample pairs and the number of eligible observations. Replicate
provenance also counts the `a = 0` entries that became non-zero, so any
threshold-sensitive method effect can be read off. D3 identifiers stay out of
`reports/`.

## Replicate layout and execution

Each replicate is its own root that mirrors the repository data layout:

```
data/count-bootstrap/<resampler>/<mode or all-modes>/<case_id>/b<NNNN>/
  data/canonical-v2/<case_id>/{metadata.json, observations.jsonl, evaluation/}
  data/derived-v2/<case_id>/<mode>/...      # unchanged preprocessing and adapter exports
```

Binomial replicates do not depend on the mode (`all-modes`). Beta-binomial ρ
depends on the mode's partition, so its replicates are stored per mode. The
replicate keeps the base `case_id`, so the panel lock applies unchanged.
`metadata.count_resampling` holds the provenance. The evaluation file is copied
unread, because only synthetic-oracle preprocessing consumes it, exactly as for
the base case.

```sh
python3 -I scripts/count_bootstrap.py rho-report    # reports/count_resampling_rho.md
python3 -I -m unittest discover -s tests -p test_count_bootstrap.py
```

`export_replicate` runs the unchanged v2 preprocessing and the five adapter
exports inside a replicate root. `drive` runs case × replicate × method. For the
main phase it calls `runner_guard` for every case before it writes anything. It
keeps every failure as `run_failed`, whether in replicate preparation or in a
tool, and checks that the outcome count equals the plan.

### Open integration point

Synthetic-oracle preprocessing runs on a replicate root unchanged. Estimated
(PyClone-VI) and clustervars clustering go through
`phyclone_preprocess.wrapped`, which needs two changes first:

- `run_in_env.py` always writes under the repository's own `runs/`, while
  `wrapped` reads `root/runs`.
- Run IDs are keyed on the case ID, so a replicate's run would collide with the
  base case's run.

Archived-study mode reads `root/data/extracted`, which a replicate root does not
contain. The tool runners also need a replicate-root entry point. These are
needed before the smoke run (task 5.1) in any mode other than synthetic-oracle.
