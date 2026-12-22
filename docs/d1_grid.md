# Fresh D1 Grid: Generator Facts

This document records the measured facts that the fresh D1 grid
(`openspec/changes/generate-fresh-d1-grid-and-lock-evaluation-panels`) depends on.
Every statement cites a file field or a pinned source line.

## Archived CONIPHER_No-Noise settings

Measured over all 150 archived tumours in
`data/extracted/D1/CONIPHER_No-Noise/data_archive/*/ground_truth/`, with
CONIPHER_Noise (150 tumours) as a positive control.

| Check | Field | No-Noise | Noise (control) |
|---|---|---|---|
| Rows labelled noise | `*_full_truth_with_mut_id.tsv` `NOISE` ≠ `False` | 0 of 699,210 | 52,307 of 716,640 |
| Truth clusters absent from the tree | `CLUSTER` values not among `tree.json` `nodes[].id` | 0 tumours | 150 tumours (the noise clone) |
| Mutation-loss signature | more than one `TRUE_CCF` within one (`SAMPLE`, `CLUSTER`), non-noise rows | 0 tumours | 150 tumours |

**Noise fraction.** It was zero. No row has `NOISE = True`, and every `CLUSTER` is a
`tree.json` node. Upstream `add_noise` (`TRACERx_simulation_tool/src/noise.py:9-14`) sets
`Noise` and moves noise rows to an extra clone id above the tree's maximum.

**Mutation-loss fraction.** It was zero. In this simulator every non-noise mutation in one
clone has the same CCF in a sample, unless a loss event (`get_mutloss`,
`src/evolution.py:249-283`, assigning `loss_A`/`cnloh_A` to selected positions) removes it from
part of the clone's descendants. That lowers `TRUE_CCF` for the lost positions only.
No-Noise has no such within-cluster variation. Every CONIPHER_Noise tumour has it,
consistent with `make_tx_simulations` always drawing `prop_mutloss_positions` from
0.10–0.25 (`src/make_simulation.py:39,64`). So the absence in No-Noise is not a
blind spot of the test.

**Consequence for the clean definition (design D2).** The archived No-Noise family
matches the fresh clean definition on noise (`fract_noise = 0`, no noise clone) and
on mutation loss (`prop_mutloss_positions = 0`). It is therefore not reported as a
distinct noise/loss setting. It still differs from the grid in its other factors:
clone, sample and depth values come from the `make_tx_simulations` draws rather than
from grid cells. It also contains qualification tumours. So it stays
qualification-only and is never pooled with grid cells.

Reproduce with:

```sh
python3 -I - <<'EOF'
import csv, glob, json
from collections import defaultdict
for fam in ("CONIPHER_No-Noise", "CONIPHER_Noise"):
    noise = outside = varied = 0
    for d in sorted(glob.glob(f"data/extracted/D1/{fam}/data_archive/*/ground_truth")):
        nodes = {str(n["id"]) for n in json.load(open(f"{d}/tree.json"))["nodes"]}
        ccf, clusters = defaultdict(set), set()
        for r in csv.DictReader(open(glob.glob(f"{d}/*_full_truth_with_mut_id.tsv")[0]), delimiter="\t"):
            clusters.add(r["CLUSTER"])
            if r["NOISE"] != "False":
                noise += 1
                continue
            ccf[r["SAMPLE"], r["CLUSTER"]].add(r["TRUE_CCF"])
        outside += bool(clusters - nodes)
        varied += any(len(v) > 1 for v in ccf.values())
    print(fam, noise, outside, varied)
EOF
```

## `make_tx_simulations` parameter sources

Pinned source: `envs/src/TRACERx_simulation_tool` at commit
`facd2d707db9f24d4e137e4102d675daec6334d9` (`envs/pins.json`). Line numbers refer to
`src/make_simulation.py`, except where another file is named. The empirical table is
`data/TRACERx_data.tsv` (line 11; 1,369 rows, one per patient region; columns `Patient`,
`Region`, `Coverage`, `Purity`, `NClusters`, `NSamples`, `NMutations`, `%MutTruncal`,
`%PosGained`, `%PosLost`, `%GainTruncal`, `%LossTruncal`, `WGD`).

**Conditioning.** With the default `sample_group_boundaries=(3, 7)`, the table is split
into patients with `NSamples` ≤ 3, 4–7 and > 7 (lines 24-29), and every empirical draw
uses only the rows of the current group (line 46). With `None`, the whole table is used
(lines 20-22).

### Drawn from `TRACERx_data.tsv`

| `tx_simulation` argument | Table column | Draw rule | Lines |
|---|---|---|---|
| `n_positions` | `NMutations` | one value from distinct (`Patient`, value) rows with `NMutations` > 150 | 32, 49, 97 |
| `n_samples` | `NSamples` | one value from distinct (`Patient`, value) rows | 32, 50, 98 |
| `prop_truncal_snvs` | `%MutTruncal` | one value from distinct (`Patient`, value) rows with `%MutTruncal` < 0.90 | 32, 53, 92 |
| `prop_pos_gained`, `prop_pos_lost` | `%PosGained`, `%PosLost` | the pair from one random patient's rows (one joint draw) | 32, 55-56, 95-96 |
| `prop_gained_truncal` | `%GainTruncal` | one value from distinct (`Patient`, value) rows | 32, 57, 98 |
| `prop_lost_truncal` | `%LossTruncal` | one value from distinct (`Patient`, value) rows | 32, 58, 98 |
| `min_tumour_purity`, `max_tumour_purity` | `Purity` | two values (with replacement) from distinct (`Patient`, `Region`, value) rows with `Purity` > 0.2, sorted | 32, 70-71, 90 |
| `coverage` | `Coverage` | one value from distinct (`Patient`, `Region`, value) rows | 32, 69, 91 |
| `clonal_wgd`, `subclonal_wgd`, `n_subclonal_wgd` | `WGD` | one value from distinct (`Patient`, value) rows, mapped `clonal` → (True, False), `subclonal` → (False, True), otherwise (False, False); `n_subclonal_wgd = subclonal × 1` | 32, 59-61, 93-94 |

### Drawn without the table (uniform over a fixed set)

| Argument | Rule | Lines |
|---|---|---|
| `n_nodes` | integer in [8, 16), [12, 24) or [22, 30) for the three sample groups; [8, 30) when ungrouped | 22, 30, 38, 48 |
| `prop_mutloss_positions` | `np.arange(0.1, 0.26, 0.01)` | 39, 64 |
| `fract_noise` | `np.arange(0.05, 0.11, 0.01)` | 40, 72 |
| `mutloss_truncal` | True or False | 41, 67 |
| `rs` | distinct integers below 10 × sims per group × groups | 33, 43, 75 |

### Fixed constants

`min_clones_per_sample = 3`, `max_clones_per_sample = 8`, `max_positions = 20`,
`minimum_branch_length = 1`, `constant_multiplicity = True`, `gain_events = None`,
`loss_events = None`, `all_leaf_observed = True`, `n_noise_clones = 1`,
`noise_type = 'random'` (lines 51-54, 62-63, 65-66, 68, 73-74).

### RNG order

All draws above use numpy's global RNG, in the order of lines 33, 38-41 and then, per
tumour, the dictionary order of line 32. `make_a_simulation` then calls
`np.random.seed(rs)` (`src/simulate.py:154`) before tree, CNA and read simulation.
`tx_simulation` defaults `rs=None` (`src/simulate.py:41`), which reseeds from OS
entropy, so a reproducible wrapper must pass `rs` explicitly. Per-sample purity is
then drawn uniformly between the two purity bounds (`src/sequencing.py:54`), after
the `rs` reseed.

### Consequence for `simulate_grid.py`

The grid fixes `n_nodes`, `n_samples` and `coverage` from the cell, and sets
`fract_noise = 0`, `n_noise_clones = 0` and `prop_mutloss_positions = 0` (design D2).
The draws `n_positions`, `prop_truncal_snvs`, `prop_pos_gained`/`prop_pos_lost`,
`prop_gained_truncal`, `prop_lost_truncal`, the purity bounds and the WGD triple stay
empirical. With `n_samples` fixed by the cell, the wrapper draws them from the
ungrouped table (the `None` path, lines 20-22). This keeps one sampling distribution
for every sample-count cell. `mutloss_truncal` has no effect when
`prop_mutloss_positions = 0`: `get_npos_cnas` then gives `n_mutloss_positions = 0`
(`src/evolution.py:217-231`) and `get_mutloss` returns before using it
(`src/evolution.py:250`). It is fixed to False.

## Archived lineage rule (CONIPHER_No-Noise, CONIPHER_Noise, Copy_Number_Error)

**Declared sample:** the 10 stems `LTXSIM001, 016, 031, …, 136` (every 15th, from 001),
then confirmed on all 150 stems. Comparisons use `ground_truth/tree.json` (`edges[].parent/child`,
`nodes[].snvs`) and the truth tables' `CHR`/`POS` per `mutation_id` (or `s<VAR_POS>`).

| Pair (same stem) | Tree edges | Mutation IDs | Assignments | Coordinates | Result |
|---|---|---|---|---|---|
| No-Noise `S` vs Copy_Number_Error `S_error_{0.0,0.1,0.2}` | equal (150/150) | equal | equal | equal on every ID | same tumour |
| No-Noise `S` vs CONIPHER_Noise `S` | differ (0/150 equal) | overlap by name only | — | 0 matches on every shared ID in the sample | independent tumours |

Three CONIPHER_Noise trees have edge sets equal to a No-Noise tree with a different stem
(Noise 013 / No-Noise 044, 090 / 009, 096 / 058). They share 0 coordinates, so they are
coincidental topologies, not shared lineages.

**Lineage rule.** A lineage is:

- `conipher:<stem>` for CONIPHER_No-Noise `<stem>` and all three Copy_Number_Error levels `<stem>_error_*`;
- `conipher-noise:<stem>` for CONIPHER_Noise `<stem>`, which is its own lineage;
- `fs-crp:run<k>` for every FS-CRP_Loss level of `loss_prop_*_run<k>`.

The rule reproduces every observed match (No-Noise and CN-error at every level) and non-match
(Noise against the same stem, and the three coincidental topologies). Design D7 assumed that the
stem was shared across all three families. That assumption holds for CN-error but not for Noise.
It changes no qualification exclusion: CONIPHER_Noise LTXSIM001 is itself a qualification case.

## Pearsim `G = 0` patch (design D4)

Patch: `envs/pearsim/g0-garbage.patch` (SHA-256 `336529efea6ca6af954558f8eb61547aadc65d1ce1aab582506c0cb7a3f242df`,
recorded under `patches` in `envs/pins.json`). It adds one guard to `garbage.generate`
(`garbage.py:157`): for `G = 0` it returns three `(0, S)` arrays, so the `np.vstack` calls in
`simulator.generate_ssms` (`simulator.py:304-307`) keep the `M × S` good-mutation arrays. Upstream
returns `np.array([])` (shape `(0,)`), which `vstack` cannot stack. The guard returns before any RNG
draw, and the loop it skips draws nothing when `G = 0`, so the random stream is unchanged. The image
also bakes `envs/pearsim/pearsim_truth.py` at `/opt/pearsim-grid/`. It writes the truth tree as
node-link JSON, with node 0 as the mutation-free root and node `k` having parent `structure[k-1]`.
`build_images.sh pearsim` still labels the image `bench.redistributable=false` and prints the
local-only notice. The patched image ID is `sha256:d50b1c4a962a3c270d8ca76829e8e7146e38382419256b08cb9f3c9b411e99d0`; before the patch it was
`sha256:1021c85a616cabaad604f1b7006cd3b728885b855d1b0b3eebfc4bdaf1fdfa04`.

**`G = 0` check.** Seed 1, `K=3 S=3 T=200 M=30 G=0` (`runs/pearsim-g0-k3-check`) exits 0. It writes
30 SSMs, an empty `garbage` list and a three-edge truth tree.

**`G = 3` parity.** Rerunning the existing example (`envs/pearsim/example.sh`: seed 1,
`K=3 S=3 T=200 M=30 G=3`) with the patched image gives output byte-identical to the unpatched run
of 2026-11-20:

| File | SHA-256 (unpatched `runs/pearsim-example` = patched `runs/pearsim-example-patched`) |
|---|---|
| `sim.ssm` | `ed40c88158a7555a4b59aee74c9df1b4555ffb5ae054262d47c292653df194d5` |
| `sim.params.json` | `7f8b631e4362b4dbaa2d9dc45f1976b2ae7d366481d51b1d46f82ab32471189c` |
| `sim.truth.pickle` | `7fb332814fdb2b724bf59386569cee8fe80f5c492483f63750c8abbf4de975ce` |
| `pairtree_experiments_inputs.txt` | `43c71aa82df3abc8a7daf4f95743b6bc13966db7cad0fa00a4e301d02fd64825` |

## `simulate_grid.py` (CONIPHER family; design D2)

`envs/tracerx-sim/simulate_grid.py` is baked at `/opt/tracerx-sim/scripts/` (image `sha256:c139a05e56d46d4e3841185792e9c93f6988dba8042c7717110db9b1966c39ae`, with the allele patch below). It calls
`tx_simulation` once per slot:

- **Cell factors:** `n_nodes`, `n_samples` and `coverage` come from the cell.
- **Clean settings:** `fract_noise = 0`, `n_noise_clones = 0`, `prop_mutloss_positions = 0` and
  `mutloss_truncal = False`.
- **Constants:** `make_tx_simulations`' own constants are used unchanged.
- **Empirical draws:** `NMutations`, `%MutTruncal`, `Gain_Loss`, `%GainTruncal`, `%LossTruncal`,
  `Purity` and `WGD`, with upstream's own rules, from the ungrouped table, in line-32 order.
- **Seeding:** `--seed` seeds numpy and `random` before the draws. The simulation seed `rs` is then
  drawn from the same stream and passed explicitly (`simulate.py:154` reseeds with it).
- **Sidecar:** `<name>_params.json` holds:
  - the seed and `rs`;
  - the table hash;
  - every draw;
  - the exact `tx_simulation` arguments;
  - the per-sample purities that `tx_simulation` draws within the purity bounds.

`tests/test_d1_grid.py` (`SimulateGridTests`) checks the passed argument set against the
pinned `tx_simulation` signature.

**Determinism check** (anchor factors `--n-nodes 10 --n-samples 4 --coverage 300`):

- **Same seed:** two seed-7 runs (`runs/tracerx-grid-check-{a,b}`) are byte-identical across all
  9 output files, sidecar included. The seed-7 sidecar SHA-256 is `37bb3af71babd228ecd3d3fee52c49964eab974b7b3c4c62e41b0bdb412c2cde`.
- **Different seed:** a seed-8 run (`runs/tracerx-grid-check-c`) changes the sidecar
  (`40ddadbebb7c75cb2e9d59cbafd53450b7bbf3ba46fee6c1928494dc8c69d94a`). For example, `NMutations` goes from 399 to 416 and the purity bounds from 0.70–0.87 to 0.26–0.63.
- **Clean output:** the seed-7 output has 0 `NOISE` rows and no within-(sample, cluster) `TRUE_CCF` variation.

Truth `MUT_CN` can be fractional under subclonal copy number (for example 1.73 and 3.22 in seed 7). The
estimator diagnostic (design D6) therefore compares estimated `m` with the nearest integer of
`MUT_CN`, and it reports how many truth values were fractional.

## Structure pilot timing (task 3.3, deferred)

Ten timed structure-broad attempts (slot 0, attempts 0–4, per family) under Mac emulation took about 5.6 s
per pearsim attempt and 2.4 s per CONIPHER attempt. None was broad. Every CONIPHER tree had root
out-degree 2 and a node with 2 children. Every pearsim tree had node 1 as node 0's only child. The
declared pilot (30 slots × up to 200 attempts × 6 cells) could therefore take about 18 hours here. It is
deferred to the native host (the cluster, through Apptainer) and runs unchanged with `python3 -I scripts/d1_grid.py pilot`. The
driver resumes after the last finished slot and records each decision in `cell_decisions` before any
other cell can be generated.

The tree-root convention stays as frozen in the manifest (confirmed 2026-11-27): pearsim statistics count
from the mutation-free node 0, and CONIPHER-family statistics count from the truncal clone. Under it, the
pearsim broad cell is expected to be `unsupported`, as design D3 allows.

## TRACERx simulator allele patch

**Defect.** Upstream `convert_tree_building_format` (`src/conversion.py:12`) draws one REF/ALT pair per
position. It then assigns each pair to a consecutive block of `n_sample` rows, which assumes the rows are
position-major. Under the pinned pandas (2.2.3) the rows are sample-major. A seed-7 anchor run therefore
gave every one of its 399 mutations more than one REF/ALT pair across samples. The canonical loader then
correctly refuses the tumour ("ambiguous coordinates"). Archived tumours do not show this: for example,
LTXSIM001 `s0` is `C>G` in all three samples.

**Patch.** `envs/tracerx-sim/alleles-per-position.patch` (SHA-256
`0a124f4e2ed1a23665048b7523a004af13dc914d6e22e0a1089f48f250b0e38c`, recorded under `patches` in
`envs/pins.json`) is applied at image build. It makes the same `np.random.choice` calls in the same
order and maps pair *i* to the *i*-th distinct `Variant_Position`.

**Verification** (seed 7, anchor factors):

- **Only alleles change:** compared with the unpatched output, only the `REF` and `ALT` columns differ,
  in both `<name>.tsv` and `<name>_TX.tsv`. `cloneprops`, `treeedges`, `info`, `events` and the sidecar
  are byte-identical, so the RNG stream is unchanged.
- **Alleles agree:** after the patch, 0 of 399 positions have more than one allele pair.
- **Still deterministic:** seeded reruns remain byte-identical.

The grid manifest was recreated with the patched image identity before any slot was generated.
