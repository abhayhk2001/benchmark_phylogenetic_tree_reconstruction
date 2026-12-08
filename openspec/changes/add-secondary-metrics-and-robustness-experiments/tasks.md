# Tasks

Groups 1–3 run on this host using qualification outputs. Group 4 production work needs the settings freeze and the native host. Each task has one deliverable and one verification.

## 1. Decisions

- [ ] 1.1 Record the user's decisions on the perturbation levels (design D5) and the effort multiples, budgets and subset (design D6) in `manifests/robustness_plan.json` with a decision date. Verify that the plan hash is locked.

## 2. Secondary Metrics

- [x] 2.1 Implement the common read-count fit (design D1). Verify on a toy case with a known optimum and that the record set is identical across methods.
- [x] 2.2 Implement CCF MAE and V-measure (design D2). Verify against hand-computed fixtures.
- [x] 2.3 Implement outlier precision and recall (design D3). Verify on one CONIPHER_Noise and one FS-CRP_Loss qualification case.
- [x] 2.4 Implement the frequency-compatibility diagnostic. Verify its label and that a sum-rule-consistent fixture gives zero violation.
- [x] 2.5 Implement seed stability across bundles. Verify with fixture trees from three bundles.
- [x] 2.6 Implement `scripts/execution_summary.py`. Verify on the existing `runs/` that every record is counted once and emulated records are excluded from sizing.

## 3. Robustness Code

- [x] 3.1 Add the `recommended-workflow` mode and the CONIPHER integrated-clustering path (design D4). Verify on one qualification case per tool on emulation.
  - Verified 2026-12-04 on the archived no-noise case. PhyClone, Pairtree, Orchard and fastBE validated in the first run. The separate CONIPHER retry used the same command, settings and seed with a 3,600-second cap. Inference completed in 1,981.94 seconds, extraction in 0.69 seconds, and the integrated partition hash matched its receipt.
- [x] 3.2 Implement `scripts/perturb_inputs.py`. Verify determinism and that counts and truth are unchanged.
- [x] 3.3 Implement effort-multiple and budget variants in the runners. Verify that the run ids and settings hashes differ per level and that fastBE gets one level.

## 4. Production (gated)

- [ ] 4.1 Run the recommended-workflow, perturbation, effort and budget experiments on their locked subsets (native host). Verify full outcome accounting.
- [x] 4.2 Run the test suite and `openspec validate add-secondary-metrics-and-robustness-experiments --strict`. Update `README.md` and `docs/evaluation_metrics.md`.
