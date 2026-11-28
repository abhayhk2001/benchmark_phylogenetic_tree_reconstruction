# Design

## Context

The motivation is in proposal.md (Why). This section covers only the current state.

**Reused:**

- input policy v2 (`nearest_integer` CN, `multiplicity_aware` estimator) and its labelled sensitivities;
- `scripts/load_cases.py` entries, the canonical/evaluation split and `scripts/reference_pairs.py`;
- the five runners at the harmonized 900 s / 300 s qualification caps;
- `scripts/evaluate.py` aggregation, which keys D1 independence on `tumour_id`;
- the pinned `pearsim` and `tracerx-sim` images. Both are local-only until licences are confirmed; `TRACERx_simulation_tool` is BSD-3-Clause.

**Generator controls (pinned sources):**

| Family | Clones | Samples | Depth | Shape | Noise / loss | CN |
|---|---|---|---|---|---|---|
| Pearsim (`make_simulated_data.py`) | `-K` | `-S` | `-T` | none | `-G` garbage (crashes at 0) | diploid, purity 1 |
| CONIPHER (`tx_simulation`) | `n_nodes` | `n_samples` | `coverage` | `min/max_clones_per_sample` only | `fract_noise`, `prop_mutloss_positions` | allele-specific, WGD, purity |

**Archived strata available for held-out panels:** CONIPHER_Noise has 150 tumours; Copy_Number_Error has 450 (150 tumours × 3 levels); FS-CRP_Loss has 300 (100 runs × 3 levels).

## Goals / Non-Goals

**Goals:**

- Every grid cell is reproducible from the manifest alone.
- Truth never shares a directory with method inputs.
- Panels are locked before any method runs on them.
- The 20–30 tumour decision can be made later without regeneration.

**Non-Goals:**

- New generator models.
- Fresh model-violation strata.
- Changing the frozen input policy inside this change. The diagnostic can only escalate.

## Decisions

### D1. Anchor plus OFAT, with slot prefixes

Each family has 11 cells:

- the anchor;
- clones 5 and 20;
- samples 2, 8 and 16;
- depth 100× and 1000×;
- linear and broad structures;
- the 40-clone scalability cell.

Each cell has 30 slots. Slot seeds are `int(sha256("d1-grid|<family>|<cell>|<slot>|<attempt>")[:8], 16)`.

These are 32-bit seeds, because the generators seed numpy's legacy global RNG. Over the 134,000 keys (two families, 11 cells, 30 slots, 200 attempts, plus the 10-slot calibration block), the plain rule repeats once: `pearsim|samples-2|12|30` and `pearsim|structure-linear|13|92` both give 183702670. Seeds are therefore assigned in declared order (families, cells, slots, attempts, then calibration). A seed already taken, or reserved by an earlier manifest (qualification, amendment, v2 and pilot seeds, recorded in the grid manifest), is re-hashed with the suffix `|r1`, `|r2`, … until unused. The rule is still a function of the manifest alone, and the measured collision is the only re-hashed key. The full-benchmark tumour count N is later fixed as slots `0…N−1`; slot order is generation order and carries no outcome information.

**Why not generate 20 now:** if the pilot raises N, extra tumours would come from a different generation batch.

### D2. Clean definition per family

- **CONIPHER family:** `fract_noise = 0`, `prop_mutloss_positions = 0`, `n_noise_clones = 0`. Other parameters keep the upstream empirical draws under the slot seed, and the drawn values are recorded per tumour.
- **Pearsim:** `G = 0`.

Task 1.1 first records whether the archived No-Noise family also had zero mutation loss. If it did not, fresh-clean and archived No-Noise are reported as distinct, and the archived family stays qualification-only.

### D3. Structure by declared rejection sampling

The structural statistics are:

- **linear:** every node has at most one child;
- **branching (anchor):** at least one node with two or more children, and tree depth ≥ 3;
- **broad/shallow:** depth ≤ 2 and root out-degree ≥ 3.

**Every cell carries a statistic.** The linear and broad cells use their own statistic. The anchor and every clone, sample, depth and 40-clone cell use the anchor's branching statistic. Without this, an OFAT cell would differ from the anchor both in its named factor and in an unconstrained tree shape, so the one-factor contrast would be confounded.

Attempts increment `<attempt>` until acceptance or until 200 attempts are used. Each tumour records its acceptance rate and attempt count.

A **constrained cell** is any cell with a statistic, which is all 11. A constrained cell whose pilot acceptance rate over 30 slots is below 2% is recorded `unsupported` for that family instead of being forced, as §5.4 "where supported" allows. The pilot covers the linear, broad and clone-5 cells. Clone 5 is included because a depth ≥ 3 branching tree is tightly constrained at K = 5. If the anchor cell itself fell below the floor, the grid would be invalid for that family; this is recorded as a finding and nothing is generated for it.

Rejection sampling changes the joint distribution of other parameters, so the drawn parameter distributions of each structure cell are reported next to the anchor's.

### D4. Pearsim `G = 0` patch

A minimal patch guards the empty garbage `vstack` and is applied at image build. Its hash is recorded in `envs/pins.json`. The patch is verified byte-identical for `G > 0` against the existing example output. `--write-numpy` stays unused. M = 50·K mutations, so the anchor has 500, comparable to the 600–1,070 archived CONIPHER-family universes.

### D5. Truth isolation at write time

The generator driver writes method inputs to `data/generated/d1-grid/<family>/<cell>/<slot>/inputs/` and moves truth to `data/generated/d1-grid-truth/…`. Truth includes the pickle, `full_truth`, clone tables, CCF, `MUT_CN` and noise labels. The driver writes nothing else. A field allow-list per family is enforced by test.

### D6. Estimator diagnostic, calibration block, and escalation rule

A calibration block of 10 extra CONIPHER-family anchor tumours is drawn from a distinct seed namespace (`d1-calibration`) and is never in a panel. It reports, per observation with reads:

- agreement of `m` with truth `MUT_CN`;
- CCF mean absolute error against truth CCF;
- each split by truth subclonal versus clonal, and by `major_cn > 1`.

These are reported for v2 and one-copy. The rule is prespecified: escalate if v2 CCF MAE exceeds one-copy CCF MAE on subclonal amplified observations, or if v2 `m` agreement is below 0.8. Escalation records a finding and proposes a per-mutation-`m` sensitivity for the settings freeze; it does not edit the frozen policy. Inputs only are measured, so no tool accuracy is involved.

### D7. Panel locks and lineage exclusion

`manifests/evaluation_panels.json` hashes `d1_grid.json` and the qualification manifests. Its panels are:

- **Primary grid:** all supported cells and all 30 slots, with the prefix rule.
- **Uncertainty panel:** 120 tumours, 60 per family. The seven cells are the anchor plus the clone 5/20, samples 2/8 and depth 100/1000 cells. They get 9, 9, 9, 9, 8, 8 and 8 slots per family, in that order, so counts are balanced to within one and the allocation is declared in the manifest. Slots `0…k−1` of each cell are used, so the panel is nested in every primary prefix with N ≥ 9 and is unaffected by the later choice of N. It also includes all three D2 patients (six assay configurations, paired).

  **Scope.** The panel excludes the samples-16 cell, the linear and broad cells and the 40-clone scalability cell. §11.4 asks for small/intermediate/larger clone counts (5/10/20), low and higher biopsy counts (2/8, with 4 at the anchor) and low and high depth (100/1000), so these seven cells cover it. The excluded cells cost the most under B count replicates, or are already excluded by §5.4. The manifest records this scope and the reason.
- **Robustness strata:** held-out tumours from CONIPHER_Noise, Copy_Number_Error (all three levels for each chosen tumour) and FS-CRP_Loss (all three levels for each chosen run). Each excludes every lineage touched by a qualification, amendment or v2 panel, and selects by sorted identifier up to a declared count (30 lineages per stratum, provisional with N).

A lineage is the archived No-Noise tumour stem together with its three CN-error levels, a CONIPHER_Noise tumour on its own, or the FS-CRP run index. Task 4.1 measured this: CN-error tumours equal their No-Noise stem in tree, mutation IDs and coordinates (150/150), while CONIPHER_Noise tumours are independent simulations that share only the stem name (`docs/d1_grid.md`).

## Dependencies

- **Host- and freeze-independent:** task groups 1–5 (generator facts, manifest, generation, loading and diagnostics, panel locks). They use the v2 loader and estimator code, which is already implemented.
- **Gated:** task 6.1 (grid smoke). It starts only after `freeze-shared-input-policy-and-build-evaluation-core` tasks 3.3, 3.4 and 3.4a are complete. At the time of writing, v2 requalification had recorded 48 of 145 outcomes (`runs/input-policy-v2/results.json`). Pairtree also had three outcomes failing on a pair-table mass defect in `scripts/canonical.py` (freeze task 3.4a). A grid smoke run on unfixed runners would record defects as tool failures.

## Risks / Trade-offs

- **Empirical draws make CONIPHER-family cells heterogeneous in purity and burden.** The values are recorded, and cell summaries report their spread.
- **Rejection sampling may make linear cells unsupported for CONIPHER**, since `min_clones_per_sample = 3`. The cell is recorded as unsupported rather than adjusted after inspection.
- **The pearsim patch modifies an unlicensed upstream.** It stays local-only, consistent with the existing licence gate.
- **Prefix locking assumes N ≤ 30.** If the pilot demands more, a later change appends slots 30+ with the same seed rule.
