# Tasks

Groups 1–4 can run on this host. Task 5.2 is gated on the locked uncertainty panel (`generate-fresh-d1-grid-and-lock-evaluation-panels`) and the settings freeze for B. Each task has one deliverable and one verification.

## 1. Documentation of Decisions

- [x] 1.1 Write `docs/count_resampling.md`. It covers both resamplers, the fixed elements, the ρ procedure (design D2), the seed rule (design D3), and the recorded reasons for D1 and D2. Verify that each of the five D1 reasons and the five D2 reasons appears, with its decision date 2026-11-30.
- [x] 1.2 Update protocol §11.1 (`../stage_1_benchmarking_protocol.md`) with the smoothing formula, the ρ procedure, the clamp, the fallback and a one-line reason for each, linking `docs/count_resampling.md`. Verify by grep that "Jeffreys" and "collection median" appear in §11.1.

## 2. Resamplers

- [x] 2.1 Implement the binomial baseline in `scripts/count_bootstrap.py`. Verify with unit tests: `a = 0` and `a = d` can vary; `0 ≤ a* ≤ d`; the mean over 20,000 draws is within 3 SE of `d·p̂`; missing, zero-depth and excluded entries and all non-count fields are byte-identical.
- [x] 2.2 Implement the beta-binomial draw with mean/ICC parameterisation. Verify with unit tests that the empirical variance matches `dμ(1−μ)(1+(d−1)ρ)` within tolerance, and that ρ = 1e-4 is close to binomial.

## 3. Dispersion Estimation

- [x] 3.1 Implement the per-case ρ ML (design D2 steps 1–3). Verify recovery on synthetic beta-binomial fixtures at ρ ∈ {0.005, 0.02, 0.05}, and clamping at both bounds.
- [x] 3.2 Implement the collection-median and floor fallbacks with `rho_source`. Verify with fixtures that have fewer than 5 informative cluster-sample pairs.
- [x] 3.3 Extend the leakage test to the estimator. Verify that it opens no truth or reference path.
- [x] 3.4 Report per-case ρ diagnostics on the archived qualification cases (local, no method outputs). Verify that the table lists ρ, `rho_source` and the counts of informative pairs, and that D3 identifiers stay out of `reports/`.

## 4. Replicates and Driver

- [x] 4.1 Implement replicate writing with provenance and the seed rule. Verify determinism, index sensitivity, and that seeds are disjoint from the d1-grid, calibration and qualification seeds.
- [x] 4.2 Verify that the existing v2 preprocessing and each adapter export run unchanged on a replicate case, and that all five exports trace to one replicate hash.
- [x] 4.3 Implement the driver with `runner_guard` and outcome accounting. Verify that an unlisted case is refused, and that a forced tool failure is retained as `run_failed`.

## 5. Smoke and Production

- [x] 5.1 Emulated smoke run: 1 archived qualification case × B = 3 × both resamplers × 5 tools, in a non-main phase. Verify that 30 outcomes are accounted for and that no accuracy is computed or published.
- [ ] 5.2 Production replicates for the locked uncertainty panel at the frozen B and beta-binomial scope (native host). Verify full outcome accounting against panel × B × methods.
