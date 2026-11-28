# Proposal

## Why

The five adapters, the shared v2 input policy and the scorer exist, but every D1 case used so far is an archived qualification case. Protocol §5.4 requires a **fresh, held-out** anchor-plus-one-factor-at-a-time (OFAT) grid for both primary generator families, and §11.4 requires a **locked** 120-tumour uncertainty panel chosen without looking at comparative accuracy. Neither exists, and no Phase 4–6 experiment can start without them. This work is host-independent: unlike the native pilots, it can be done now.

Three measured gaps block the grid:

- **The CONIPHER-family generator cannot express the grid as wrapped.** `envs/tracerx-sim/simulate_seeded.py` calls `make_tx_simulations`. That function draws clone count (8–30), sample count, coverage, purity, noise fraction (0.05–0.10) and mutation-loss fraction (0.10–0.25) at random from TRACERx distributions (`TRACERx_simulation_tool/src/make_simulation.py`). Fixing clones = 10, samples = 4 and depth = 300× needs a direct, parametric `tx_simulation` call.
- **Pearsim crashes for `G = 0`** (foundation status), but clean cells need zero garbage mutations.
- **Neither generator controls tree shape.** Protocol §5.4 asks for linear and broad/shallow structures "where supported".

Two further facts constrain the panels:

- **Qualification cases are no longer held out.** CONIPHER-family LTXSIM001, its CN-error derivatives, FS-CRP run0 and the two archived Pairtree cases were run and inspected during qualification. CN-error cases are perturbations of CONIPHER no-noise tumours. Robustness-stratum panels drawn from the archives must exclude every tumour that shares a lineage with a qualification case.
- **The v2 multiplicity estimator is unvalidated against truth.** `m` differs across samples even among observations with reads, for all 337 amplified FS-CRP mutations and 1,510 of 1,735 in HGSOC p2. Part of this is real, since CN varies by sample (600/600 FS-CRP mutations). However, the rule `m = round(mut_copy)` also assigns `m = 1` and inflates CCF for subclonal mutations on amplified alleles; for example, true m = 2 at CCF 0.4 gives an estimated CCF of 0.8. Fresh CONIPHER-family truth (`MUT_CN`, CCF) allows an input-level check on a calibration block that is disjoint from every evaluation panel.

## What Changes

- **Grid manifest.** A hashed `manifests/d1_grid.json` declares:
  - the anchor (10 clones, 4 samples, 300×, branching) and OFAT levels: clones 5/20, samples 2/8/16, depth 100/1000, structure linear/broad;
  - the 40-clone scalability cell;
  - 30 replicate slots per cell and family. The final 20–30 count is fixed later as a **prefix** of the slots, so the freeze needs no regeneration;
  - seed derivation and per-family generator settings.
- **Parametric generators.**
  - A seeded `tx_simulation` wrapper fixes the grid factors and declares clean settings (`fract_noise = 0`, `prop_mutloss_positions = 0`). Purity, mutation burden and CNA proportions are still drawn from the TRACERx tables under the recorded seed.
  - A pinned local patch lets pearsim run with `G = 0`. Pearsim mutations scale as M = 50·K.
  - Tree shape uses declared **seed-stream rejection sampling** on a structural statistic, with recorded acceptance rates. A cell whose acceptance rate falls below the declared floor is recorded `unsupported` for that family.
- **Fresh-case loading and truth isolation.** Generator output is split at write time into method-input and truth directories. New loader entries produce canonical v2 cases plus evaluation records, and the existing leakage tests are extended to the new paths.
- **Estimator check.** An input-level diagnostic on a calibration block compares v2 and one-copy `m`/CCF with simulated truth. It publishes no method accuracy, and a prespecified rule decides whether the policy is escalated for review.
- **Locked panels.** `manifests/evaluation_panels.json` records:
  - the primary-grid panels;
  - the 120-tumour uncertainty panel (§11.4 balance);
  - held-out robustness-stratum panels from the Noise, CN-error and FS-CRP archives, which exclude qualification lineages;
  - D2 (all three patients).

  Selection uses design factors and identifiers only.
- **Smoke.** All five tools run on one anchor tumour per family on emulation at the qualification caps, and outcomes are accounted for without accuracy.

## Capabilities

### New Capabilities

- `benchmark-simulation-grid`: fresh D1 grid declaration, parametric seeded generation, clean-stratum definition, structure control, generator-failure accounting and truth isolation.
- `benchmark-evaluation-panels`: outcome-blind, hashed panel locks for primary-grid, uncertainty, robustness-stratum and D2 evaluation, with qualification-lineage exclusion.

### Modified Capabilities

None in `openspec/specs/`. ADDED-only deltas extend `benchmark-canonical-data` (introduced by unarchived changes): fresh-generator loaders and the estimator-truth diagnostic. Requirement names are new, so the deltas sync in any archive order.

## Impact

- **Code:**
  - new `scripts/d1_grid.py` (manifest, seeds, generation driver, structure acceptance);
  - `envs/tracerx-sim/simulate_grid.py`;
  - a pearsim patch under `envs/pearsim/` (the image stays local-only);
  - `scripts/load_cases.py` (fresh-source entries);
  - new `scripts/evaluation_panels.py`;
  - tests and fixtures.
- **Data:** fresh cases under git-ignored `data/generated/d1-grid/` (inputs) and `data/generated/d1-grid-truth/` (truth); canonical v2 cases under `data/canonical-v2/`.
- **Docs:** `docs/d1_grid.md` and `reports/d1_grid_generation.md` (generation accounting and the estimator diagnostic; no method accuracy).
- **Protocol:** §5.4 (structure handling, clean definition, prefix rule), §11.4 (panel lock link) and §19 (qualification-lineage exclusion), all from measured evidence.
- **Compute:** about 2 families × 11 cells (anchor, 9 OFAT levels, 40-clone scalability) × 30 slots ≈ 660 generator runs plus a calibration block. Generation is minutes per tumour on emulation; no native host is needed.
- **Dependencies:** consumes input policy v2 from `freeze-shared-input-policy-and-build-evaluation-core`. That change is not complete: v2 requalification has 48 of 145 outcomes, and the Pairtree pair-mass defect is open (its task 3.4a). Generation, loading and panel locks do not depend on it. The grid smoke (task 6.1) is gated on its tasks 3.3, 3.4 and 3.4a (design: Dependencies). Archive this change after that one.
- **Out of scope:**
  - native pilots, the settings freeze, and fixing B and tumours per cell;
  - count bootstrap and biopsy subsetting;
  - the D3 case export;
  - fresh generation of the noise, CN-error and loss strata (archived strata are used);
  - running the main benchmark;
  - cross-method consensus;
  - figures.
