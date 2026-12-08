# Tasks

Groups 1–5 are host- and freeze-independent. Group 6 task 6.1 is gated on `freeze-shared-input-policy-and-build-evaluation-core` tasks 3.3, 3.4 and 3.4a (design: Dependencies). Each task has one deliverable and one verification.

## 1. Generator Facts and Patches

- [x] 1.1 Record in `docs/d1_grid.md` whether the archived CONIPHER_No-Noise family used zero noise fraction and zero mutation-loss fraction. Use `ground_truth/*_full_truth_with_mut_id.tsv` and `tree.json`. Verify that each statement cites a file field and that the clean-definition consequence (design D2) is stated.
- [x] 1.2 Record in `docs/d1_grid.md` which `tx_simulation` arguments `make_tx_simulations` draws empirically, and from which TRACERx table. Verify that every argument cites a source line in the pinned `TRACERx_simulation_tool/src/make_simulation.py`.
- [x] 1.3 Add the minimal pearsim patch guarding the empty garbage `vstack` for `G = 0`. Apply it in `envs/pearsim/Dockerfile` and record its hash in `envs/pins.json`. Verify that a seeded `G = 0`, K = 3 run succeeds and that `build_images.sh` still marks the image local-only.
- [x] 1.4 Verify that the patched image reproduces the existing `G = 3` pearsim example output byte-identically. Record both hashes in `docs/d1_grid.md`.
- [x] 1.5 Add `envs/tracerx-sim/simulate_grid.py`, a seeded direct `tx_simulation` call taking `n_nodes`, `n_samples` and `coverage` with the clean settings of design D2. Verify that the arguments it passes are exactly the declared settings plus the empirical draws from 1.2.
- [x] 1.6 Make `simulate_grid.py` write every drawn parameter (purity, burden, CNA proportions, WGD) to a sidecar JSON. Verify that two runs with the same seed are byte-identical, outputs and sidecar alike, and that a different seed changes the sidecar.

## 2. Grid Manifest

- [x] 2.1 Implement the manifest schema and writer in `scripts/d1_grid.py`, writing `manifests/d1_grid.json`. It declares 11 cells per family, 30 slots, the clean settings, M = 50·K for Pearsim, the 200-attempt limit and the 2% floor. Verify that a unit test round-trips the manifest and that its hash is stable.
- [x] 2.2 Implement the seed rule of design D1, with `d1-grid` and `d1-calibration` namespaces. Verify with a unit test that the seeds are unique across all families, cells, slots and the first 200 attempts, and disjoint from every seed in the qualification, amendment, v2 and pilot manifests.
- [x] 2.3 Implement `d1_grid.py check`. Verify with unit tests that it rejects an edited factor value, an undeclared cell, a seed collision and a stale manifest hash.
- [x] 2.4 Implement the linear, branching and broad/shallow statistics on truth trees. Verify with hand-built fixture trees (chain, star, depth-2 broad, depth-3 branching, single node) and with one archived truth tree per family.
- [x] 2.5 Declare one statistic for each of the 11 cells (design D3): the anchor's branching statistic for the anchor and every clone/sample/depth/40-clone cell, and their own statistic for the linear and broad cells. Verify with a unit test that every cell has exactly one statistic and that each non-structure cell has the anchor's.

## 3. Generation

- [x] 3.1 Implement the generation driver's attempt loop: run attempts through the pinned image, apply the cell statistic, and record attempts, acceptance rate and failures per slot. Verify with unit tests that a forced crash is retained with exit status and stderr tail, that the next attempt seed is used, and that the driver refuses on a manifest-hash or image-digest mismatch.
- [x] 3.2 Implement the input/truth split at write time, with the per-family allow-list of design D5. Verify with a unit test that the allow-list test fails on an injected truth CCF, clone label, `MUT_CN` or noise column, and passes on a real generated slot.
- [ ] 3.3 Run the structure pilot on the native x86-64 Linux host (deferred there: emulated attempts cost ~5.6 s pearsim / ~2.4 s CONIPHER, so the declared pilot takes up to ~18 h here; `python3 -I scripts/d1_grid.py pilot`): all 30 slots of the linear, broad and clone-5 cells for both families. Record each cell's acceptance rate and its `supported` or `unsupported` decision in the manifest and in `reports/d1_grid_generation.md`. Verify that the decisions are recorded before any other cell is generated and that no unsupported cell contains a tumour.
- [ ] 3.4 Generate every remaining supported Pearsim cell, 30 slots each. Verify that every slot is validated or classified.
- [ ] 3.5 Generate every remaining supported CONIPHER-family cell, 30 slots each. Verify that every slot is validated or classified.
- [ ] 3.6 Regenerate 3 randomly chosen slots per family (the draw seed is recorded) from a clean output root. Verify that their input and truth files are byte-identical to the first generation.

## 4. Loading and Diagnostics

- [x] 4.1 Verify the lineage relation between archived CONIPHER_No-Noise, CONIPHER_Noise and Copy_Number_Error tumours on a declared sample of 10 stems, comparing truth trees and mutation identifiers. Record the lineage rule in `docs/d1_grid.md`. Verify that the rule reproduces every observed match and non-match.
- [x] 4.2 Add fresh-source entries for both families to `scripts/load_cases.py` under input policy v2, building evaluation records from the truth root only. Verify schema parity against one archived tumour per family, and that the existing leakage test covers the new roots.
- [ ] 4.3 Load every validated fresh tumour into `data/canonical-v2/`. Verify that each case's metadata carries the grid-manifest hash and that the loader summary count equals the validated-slot count.
- [ ] 4.4 Build D1 reference pairs for every loaded fresh tumour with `scripts/reference_pairs.py`. Verify that every reference table key-joins its mutation universe exactly.
- [x] 4.5 Generate the 10-tumour `d1-calibration` block (CONIPHER family, anchor cell, calibration seed namespace) and load it. Verify that every calibration identifier is distinct from every grid identifier.
  - Verified 2026-12-04: all 10 slots validated and loaded under v2. Their canonical identifiers are disjoint from all 660 declared grid identifiers.
- [x] 4.6 Implement the estimator diagnostic and its prespecified escalation rule (design D6) in `d1_grid.py report`. Verify with a fixture of known `m` and CCF that agreement, MAE, the clonal/subclonal and `major_cn > 1` splits, and the escalation decision are all hand-checked.
- [ ] 4.7 Write `reports/d1_grid_generation.md`: cells, slot outcomes, generator failures, acceptance rates, unsupported cells, per-cell drawn-parameter spread next to the anchor's, and the estimator diagnostic with its escalation decision. Verify with an exact-regeneration test.
  - Progress 2026-12-04: `scripts/d1_grid_report.py` regenerated the measured calibration report byte-for-byte. The native pilot and grid receipts are pending.
- [x] 4.8 Add a report-guard test. Verify that it fails if `reports/d1_grid_generation.md` contains any method name tied to an output, any accuracy metric name, or any path under `runs/`, and that it passes on the real report.
  - Verified 2026-12-04 against the generated report containing the measured calibration block. Injected violations cover method outputs, metric names, and relative and absolute run paths.

## 5. Panel Locks

- [x] 5.1 Implement the primary-grid panels in `scripts/evaluation_panels.py`, writing `manifests/evaluation_panels.json` with the hashes of the grid, qualification, amendment and v2 manifests. Verify with a unit test that the panel for each N in 20–30 is exactly slots `0…N−1` of each supported cell.
- [x] 5.2 Implement the uncertainty panel: the 9/9/9/9/8/8/8 allocation per family, the recorded scope, and redistribution for an unsupported declared cell. Verify with unit tests that each family has 60 tumours, that the panel is nested in every prefix with N ≥ 9, that a forced unsupported clone-5 cell still yields 60 balanced tumours, and that no calibration tumour appears.
- [x] 5.3 Implement the robustness-stratum panels (CONIPHER_Noise, Copy_Number_Error, FS-CRP_Loss) with the lineage rule from 4.1. Verify with unit tests that every qualification lineage is excluded, that all levels of a selected lineage are kept together, and that selection is by sorted identifier.
- [x] 5.4 Add the D2 panel (three patients, six paired configurations) and D3 refusal. Verify with unit tests that unpaired configurations and any D3 identifier are rejected.
- [x] 5.5 Extend the leakage test so that `evaluation_panels.py` opens nothing under `runs/`, `data/reference/` or archived `program_outputs/`. Verify that it fails on an injected read and passes on the repository.
- [x] 5.6 Add a shared panel-lock helper with `evaluation_panels.py check`. Verify with unit tests that it refuses an unlisted case and a hash mismatch, and passes a listed case.
- [x] 5.7 Wire the `--panel` lock into the five runners for main-benchmark phases. Each runner calls the helper before creating any execution record. Verify with one unit test per runner that a refused case leaves no execution record.

## 6. Smoke and Integration

- [ ] 6.1 **Gated on freeze tasks 3.3, 3.4 and 3.4a.** On emulation at the 900 s / 300 s caps, run all five tools on slot 0 of the anchor cell for each family, under estimated-pyclone-vi and synthetic-oracle, writing outputs under `runs/grid-smoke/`. Verify that all 20 outcomes are validated or classified and that no accuracy is computed or reported.
  - Progress 2026-12-04: `scripts/grid_smoke.py` accounted for 20 fixture jobs, retained injected failures, and staged oracle evaluation data only for the oracle jobs. The real run awaits the locked and loaded anchor cases.
- [ ] 6.2 Run `python3 -I -m unittest discover -s tests`, `d1_grid.py check`, `evaluation_panels.py check`, all existing panel checks, and `openspec validate generate-fresh-d1-grid-and-lock-evaluation-panels --strict`. Verify that every one passes.
  - Progress 2026-12-04: the grid declaration, existing panel checks, strict OpenSpec validation and both generator image pins passed local verification. The D1 and D2 main planners refused the missing shared evaluation lock. Final verification follows the structure pilot and panel lock.
- [ ] 6.3 Update `README.md` with the grid, report and panel commands. Verify that every listed command runs as written.
  - Progress 2026-11-30: the README section is written. `d1_grid.py check` and `openspec validate ... --strict` pass as written. `evaluation_panels.py check` reports the missing `manifests/evaluation_panels.json` as the README documents. `pilot`, `generate`, `report` and `evaluation_panels.py create` need the native structure pilot (3.3), so this task stays open.
  - Progress 2026-12-04: verified the documented calibration, loading and report commands on this host. The native pilot, grid generation and panel-lock commands remain pending.
- [ ] 6.4 Update `../stage_1_benchmarking_protocol.md` from measured evidence: §5.4 (clean definition, structure handling, prefix rule, unsupported cells), §11.4 (panel lock link and scope) and §19 (lineage exclusion). Verify that every new number cites the generation report or a manifest.
  - Progress 2026-12-04: linked the measured clean-settings and lineage evidence and documented the grid and panel declarations. The unsupported-cell decisions and the locked panel link remain pending.
- [x] 6.5 Verify with `git check-ignore` that generated inputs, truth, calibration data and canonical v2 cases are ignored and absent from distributable paths.
