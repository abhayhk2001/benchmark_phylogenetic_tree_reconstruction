# Proposal

## Why

Protocol §11.1 calls for paired sequencing-count resampling. It needs a smoothed empirical binomial baseline and a beta-binomial sensitivity analysis whose dispersion-estimation procedure is fixed in advance. Neither the smoothing nor the dispersion procedure is defined, and no code produces count replicates. Without them, RQ3 (consensus versus a single tree) and resampling support (§10) cannot be measured. This work does not depend on the host, so it can be built and validated on this Mac now. The three scientific choices were decided by the user on 2026-11-30, and this change records them with their reasons.

## What Changes

- **Smoothed binomial baseline** (`resampler = binomial-jeffreys-v1`).
  - Every measured entry with depth `d > 0` and alt count `a` gets the fixed probability `p̂ = (a + 0.5)/(d + 1)`. This is a Jeffreys pseudocount applied to all entries.
  - Each replicate draws `a* ~ Binomial(d, p̂)` and sets `ref* = d − a*`.
  - Depth, purity, CN, missing and zero-depth status, and exclusions stay fixed.
- **Beta-binomial sensitivity** (`resampler = betabinomial-ml-v1`).
  - Each replicate draws `a* ~ BetaBinomial(d, p̂, ρ)`, where ρ is the overdispersion (intra-class correlation).
  - ρ is estimated once per case by maximum likelihood over the case's frozen original-input shared partition. Truth is never used.
  - ρ is clamped to [1e-4, 0.1]. A case with too few informative clusters falls back to the median ρ of its collection.
- **Paired replicate artifacts.**
  - Each replicate is a hashed canonical case derived from the original case, with a seed derived from (resampler, case, replicate index).
  - All five methods read the same replicate bytes.
  - The declared preprocessing, including the v2 estimator, re-runs on each replicate through the existing `derived_inputs`/adapter export path.
- **Replicate execution driver.** Runs each locked uncertainty-panel case × replicate × method through the existing runners. It derives one tool seed per replicate and keeps failures as `run_failed`.
- **Protocol §11.1** records both procedures, their parameters and the reasons for them.

## Capabilities

### New Capabilities

- `benchmark-count-resampling`: paired, seeded, method-independent count replicates. Covers the binomial baseline smoothing, beta-binomial dispersion estimation, replicate provenance, and execution of the five methods on replicates.

### Modified Capabilities

None.

## Impact

- **Code:**
  - new `scripts/count_bootstrap.py` (resamplers, ρ estimator, replicate writer, driver);
  - `tests/test_count_bootstrap.py` and fixtures.
  - The existing `canonical.write_case`/`read_case`, `derived_inputs.estimators`, the adapter exporters and the `evaluation_panels.runner_guard` are reused unchanged.
- **Data:** replicate cases and run outputs go under git-ignored `data/` and `runs/`. D3 replicates never leave local paths.
- **Docs:** `docs/count_resampling.md` and protocol §11.1.
- **Dependencies:**
  - Production replicates need the locked uncertainty panel from `generate-fresh-d1-grid-and-lock-evaluation-panels`. Grid generation is deferred to the native host.
  - Development and the emulated smoke run use archived qualification cases.
  - `add-resampling-support-and-consensus-selection` consumes this change's run outputs.
- **Out of scope:**
  - B and the scope of the beta-binomial run (full panel or a subset), which belong to the settings freeze;
  - purity/CN uncertainty (§11.1, investigated separately);
  - biopsy subsetting;
  - support aggregation and consensus selection (the separate change).
