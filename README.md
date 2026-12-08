# Benchmarking foundation

Environments and dataset acquisition for the Stage 1 tumour-phylogeny benchmark
(`../stage_1_benchmarking_protocol.md`). Completed [OpenSpec change](openspec/changes/archive/2026-11-20-prepare-benchmark-environments-and-data/).
Active: [PhyClone adapters and pilot change](openspec/changes/validate-phyclone-adapters-and-pilot/).
Also active: [CONIPHER adapters and pilot change](openspec/changes/validate-conipher-adapters-and-pilot/).
Also active: [Pairtree and Orchard adapters and pilot change](openspec/changes/validate-pairtree-orchard-adapters-and-pilot/).
Also active: [fastBE adapter and qualification amendments](openspec/changes/validate-fastbe-adapter-and-resolve-qualification-findings/).
Also active: [shared input policy and evaluation core](openspec/changes/freeze-shared-input-policy-and-build-evaluation-core/) (all tasks done; archived after the four adapter changes).
Also active: [fresh D1 grid and evaluation panel locks](openspec/changes/generate-fresh-d1-grid-and-lock-evaluation-panels/).
Also active: [count-bootstrap resampler](openspec/changes/add-count-bootstrap-resampler/) and
[resampling support and consensus selection](openspec/changes/add-resampling-support-and-consensus-selection/)
(library code and emulated smoke complete; production runs pending).

Additional OpenSpec changes:

1. [Wire bootstrap and consensus execution](openspec/changes/wire-bootstrap-and-consensus-execution/) (§11–12)
2. [Cross-method agreement and statistics](openspec/changes/add-cross-method-agreement-and-statistics/) (§12.4, §18)
3. [Biopsy subsampling and D3 cohort](openspec/changes/add-biopsy-subsampling-and-d3-cohort/) (§7, §15)
4. [Secondary metrics and robustness experiments](openspec/changes/add-secondary-metrics-and-robustness-experiments/) (§9.4.3, §14, §16, §17.2)
5. [Main-benchmark runner](openspec/changes/add-main-benchmark-runner/) (§11.3, §17, §22)
6. [Figures, tables and reproduction](openspec/changes/add-figures-tables-and-reproduction/) (§21–23)

## Layout

| Path | Contents |
|---|---|
| `envs/pins.json` | Upstream repositories and pinned commits (single source of truth) |
| `envs/<image>/` | `Dockerfile`, `requirements.in`, `example*.sh`, `lock/` (resolved + installed package sets, `image.json`) |
| `envs/src/` | Pinned upstream checkouts (git-ignored; example inputs are mounted from here) |
| `manifests/sources.json` | Dataset manifest (Zenodo IDs, sizes, MD5, roles, licences) |
| `scripts/` | Preflight, build, run wrapper, acquisition, inventories, D3 audit, status report |
| `data/raw`, `data/extracted` | Verified downloads and safe-extracted archives (git-ignored) |
| `runs/<run-id>/` | Wrapped executions: `out/`, `meta/` logs, `execution.json` (git-ignored) |
| `reports/` | Inventories, D3 eligibility, `foundation_status.md` |

## Reproduce

```sh
scripts/preflight.sh                      # runtime, arch/emulation, disk, memory
scripts/fetch_sources.sh                  # clone upstream sources at pinned commits
scripts/build_images.sh                   # build all bench/<image>:latest (linux/amd64)
for s in envs/*/example*.sh; do "$s"; done # official examples -> runs/*/execution.json
python3 -I scripts/check_manifest.py      # manifest completeness
python3 -I scripts/acquire.py             # download + verify + extract (rerun = reuse)
python3 -I scripts/inventory.py           # D1/D2 role-separated inventories
scripts/d3_audit.sh                       # D3 eligibility -> reports/d3_eligibility.{md,json}
python3 -I scripts/foundation_status.py   # reports/foundation_status.md
python3 -I -m unittest discover -s tests  # acquisition and adapter fixtures
```

Re-locking (only when intentionally changing versions): `scripts/lock_python.sh <image>` and
`scripts/lock_conda.sh`.

## Running a tool

```sh
python3 -I scripts/run_in_env.py --image pairtree --run-id my-run --input path/to/case --seed 1 \
  --cpus 1 --memory 6g --setting chains=1 -- pairtree --seed 1 --parallel 1 ... /out/result.npz
```

Inputs are mounted read-only at `/inputs/<basename>`. Outputs go to `/out`, which is `runs/<run-id>/out`.
Add `--timeout SECONDS` for a wall-clock safety limit; a timeout removes the container
and retains its execution record and partial outputs.

## PhyClone validation and pilot

The fixed [panel manifest](manifests/phyclone_panel.json) pins case/sample selections,
input hashes, clustering modes, seeds, settings, and budgets. See the
[canonical schema](docs/canonical_schema.md) and
[native support semantics](docs/phyclone_trace_semantics.md).

```sh
python3 -I scripts/phyclone_panel.py check
python3 -I scripts/load_cases.py
python3 -I scripts/load_d3.py             # inspect image; identifiers stay local
python3 -I scripts/run_phyclone.py validation
python3 -I scripts/phyclone_reports.py
python3 -I scripts/run_phyclone.py pilot --input-policy v2  # requires native x86-64 Linux
openspec validate validate-phyclone-adapters-and-pilot --strict
```

The runner verifies and reuses completed inputs/executions; it retains classified
failures and never deletes existing runs. Validation uses reduced inference effort
for adapter correctness. Only native x86-64 Linux evidence can establish pilot
capacity or inference stability. Full-benchmark B = 100 and 20–30 tumours per cell
remain provisional pending comparator pilots. Reports are aggregate summaries;
canonical cases, clustering artifacts, and relationship tables stay in ignored paths.

## CONIPHER validation and pilot

The [CONIPHER panel](manifests/conipher_panel.json) hashes the frozen PhyClone
selections and bundle-1 partitions. Its tree-building inputs use the shared
observation-only, one-mutant-copy estimator documented in the
[canonical schema](docs/canonical_schema.md). Native default trees and unique
alternative-tree fractions have distinct labels; see the
[source contract](docs/conipher_output_semantics.md).

```sh
python3 -I scripts/conipher_panel.py check
python3 -I scripts/conipher_crosscheck.py
python3 -I scripts/run_conipher.py example-parity
python3 -I scripts/conipher_checks.py
python3 -I scripts/run_conipher.py validation
python3 -I scripts/run_conipher.py pilot --input-policy v2  # requires native x86-64 Linux
python3 -I scripts/conipher_reports.py
openspec validate validate-conipher-adapters-and-pilot --strict
```

The [adapter report](reports/conipher_adapter_validation.md) accounts for all 26
declared case/mode outcomes, including retained failures. The
[pilot report](reports/conipher_pilot.md) keeps native timing and settings gates
open until the 21 native inference/extraction pairs and stability assessment are
complete. Emulated results establish correctness only. Seed variation,
alternative-tree support and future count-bootstrap stability are separate
quantities. Neither active adapter change is archived by this workflow.

## Pairtree and Orchard validation and pilots

The [shared panel](manifests/pairtree_orchard_panel.json) pins the same source
selections and bundle-1 partitions for both tools. Both consume identical hashed
`.ssm` and `.params.json` files under `data/derived/<case>/<mode>/bundle-1/morris/`.
See the [source contract](docs/pairtree_orchard_output_semantics.md) for explicit
representative selection, native support, and corrected Orchard CLI/order details.

```sh
python3 -I scripts/pairtree_orchard_panel.py check
python3 -I scripts/morris_adapter.py crosscheck
python3 -I scripts/run_pairtree.py example-parity
python3 -I scripts/run_orchard.py example-parity
python3 -I scripts/run_pairtree.py validation
python3 -I scripts/run_orchard.py validation
python3 -I scripts/run_pairtree.py pilot --input-policy v2  # requires native x86-64 Linux
python3 -I scripts/run_orchard.py pilot --input-policy v2   # requires native x86-64 Linux
python3 -I scripts/pairtree_orchard_reports.py
openspec validate validate-pairtree-orchard-adapters-and-pilot --strict
```

The [Pairtree](reports/pairtree_adapter_validation.md) and
[Orchard](reports/orchard_adapter_validation.md) adapter reports account for the
26 declared outcomes per tool, including classified retained failures. Their
[Pairtree](reports/pairtree_pilot.md) and [Orchard](reports/orchard_pilot.md) pilot
reports keep the 40-job and 21-job native gates open. Emulated timings establish
correctness only and do not support a settings or capacity recommendation.
Native support, seed variation, and future count-bootstrap stability remain
separate. One-copy frequency/ω estimation versus multiplicity-aware estimation,
and the fractional-copy-number eligibility policy, remain open decisions for the
settings freeze. B = 100 and 20–30 tumours per cell remain provisional. Archive
this change only after both native pilots and the preceding adapter changes.

Qualification retained all 26 outcomes per tool: Pairtree has 24 validated,
one K100-oracle timeout and one expected noise-oracle unsupported input; Orchard
has 25 validated and the expected unsupported input. All 25 exported input
artifacts have matching inference-input checksums across both tools. The full
166-test suite, all three panel checks and strict OpenSpec validation passed at
that original qualification.

## fastBE validation and qualification amendments

The [fastBE panel](manifests/fastbe_panel.json) copies the frozen source selections
and bundle-1 partitions. The [source contract](docs/fastbe_output_semantics.md)
declares an empty synthetic root at column 0 with value 1.0 and unweighted means
of the shared one-copy CCF estimator. The three archived-input cross-checks verify
188 archived pooled-VAF cells and 136 exported CCF cells, with zero unexplained
sample, cluster, root-index or frequency differences. The archive pools counts
(`sum(alt)/sum(depth)`); this observed aggregation difference is documented.

```sh
python3 -I scripts/fastbe_panel.py check
python3 -I scripts/fastbe_crosscheck.py
python3 -I scripts/run_fastbe.py example-parity
python3 -I scripts/run_fastbe.py validation
python3 -I scripts/amendments_panel.py check
python3 -I scripts/amendments_panel.py run
python3 -I scripts/run_fastbe.py pilot --input-policy v2  # requires native x86-64 Linux
python3 -I scripts/fastbe_reports.py
python3 -I scripts/fastbe_reports.py --check
openspec validate validate-fastbe-adapter-and-resolve-qualification-findings --strict
```

See the [adapter validation](reports/fastbe_adapter_validation.md),
[native pilot gate](reports/fastbe_pilot.md), and
[separate amendment outcomes](reports/qualification_amendments.md). fastBE's
single best-fit tree is a representative; native support is not applicable.
Native parsing has a 300-second validation cap; shared mutation-pair export is
separate host postprocessing, as for the other adapters.

All 26 original fastBE outcomes are retained: 25 validated and the declared
noise-oracle unsupported input. All nine fastBE amendments validated, including
the repaired noise-oracle case. The full 217-test suite, checks for all five tool
panels and the amendment manifest, strict OpenSpec validation, and exact report
regeneration pass. Restricted artifacts remain outside tracked/distributable paths.

The [amendment manifest](manifests/qualification_amendments.json) preserves all
original panel hashes. It adds noise-oracle reruns, positive loss/CN-error levels
0.1 and 0.2, and the two PhyClone oracle reruns under a harmonized 900-second
inference cap. All 47 amendment outcomes are retained: 46 validated and the
PhyClone K100-oracle rerun timed out at 900 seconds; the hard-case oracle rerun
validated. Original qualification counts remain separate. Only synthetic-oracle
mode excludes truth clone −1 with reason
`oracle_truth_noise`; all such pairs stay unresolved against the fixed universe.
The noise estimated-mode zero inferred coverage is correct: all 696 retained
mutations share one cluster, while the 330,055 non-forced pairs involve exclusions.
The [canonical schema](docs/canonical_schema.md) records the denominators and flags.

Licence requests were submitted on 2026-11-21 (America/Chicago) for
[fastBE](https://github.com/raphael-group/fastBE/issues/2) and
[pearsim](https://github.com/morrislab/pearsim/issues/1). On 2026-11-30 confirmation was
deferred to the user (not an open gate; both images stay local-only). The 12-job native
fastBE pilot remains open; the change stays active. All five
native pilots and the full-benchmark settings freeze remain open; B = 100 and 20–30 tumours per cell remain provisional.

## Shared input policy and evaluation

The [v2 manifest](manifests/input_policy_v2.json) pins additive qualification
inputs under the [shared input policy](docs/input_policy.md). The
[reference rules](docs/reference_semantics.md) and
[metric definitions](docs/evaluation_metrics.md) specify the evaluation-only
inputs and scorer. Requalification status is in the
[input-policy report](reports/input_policy_amendment.md).

```sh
python3 -I scripts/input_policy_panel.py prepare  # rebuild ignored v2 inputs from local frozen inputs if needed
python3 -I scripts/input_policy_panel.py check --verify-artifacts
python3 -I scripts/input_policy_panel.py run --workers 4
python3 -I scripts/input_policy_panel.py report
python3 -I scripts/evaluate.py smoke-panel
openspec validate freeze-shared-input-policy-and-build-evaluation-core --strict
```

Native pilot commands above verify their v2 inputs before execution. The
reference tables and any qualification score output are kept in ignored local
paths. The input-policy report records input diagnostics, coverage and
execution resources.

## Fresh D1 grid and evaluation panels

The [grid manifest](manifests/d1_grid.json) declares 11 cells per generator family
(pearsim, CONIPHER family), 30 slots per cell, seeded attempts and the clean
settings recorded in [the grid notes](docs/d1_grid.md). Generated inputs and truth
are written to separate ignored roots under `data/generated/`. Panels are locked
once, from design factors and slot indices only, after the structure pilot has
recorded which cells are supported.

```sh
python3 -I scripts/d1_grid.py check
python3 -I scripts/d1_grid.py calibrate
python3 -I scripts/load_cases.py --d1-grid d1-calibration
python3 -I scripts/d1_grid.py report          # estimator diagnostic JSON after loading calibration
python3 -I scripts/d1_grid_report.py          # generation accounting and estimator diagnostic
```

The calibration block uses its own seed namespace and can run before the native
structure pilot. The [generation report](reports/d1_grid_generation.md) shows
the available receipts. Run it again after the pilot and after grid generation.

```sh
python3 -I scripts/d1_grid.py pilot                                  # native x86-64 Linux host
python3 -I scripts/d1_grid.py generate --family pearsim --cell anchor # on the native host after the pilot
python3 -I scripts/d1_grid.py generate --family conipher --cell anchor
python3 -I scripts/load_cases.py --d1-grid d1-grid
python3 -I scripts/evaluation_panels.py create                       # one-time lock after the pilot
python3 -I scripts/evaluation_panels.py check
python3 -I scripts/evaluation_panels.py check --case D1-d1g-pearsim-anchor-00 --panel primary_grid
python3 -I scripts/grid_smoke.py                                     # locked and loaded anchor slots, emulated
openspec validate generate-fresh-d1-grid-and-lock-evaluation-panels --strict
```

Until the native structure pilot runs and the panel is created,
`evaluation_panels.py check` reports a missing `manifests/evaluation_panels.json`.
The generation report guard checks for method outputs, accuracy metric names,
and paths under `runs/`.

## Count resampling and consensus selection

The [resampling notes](docs/count_resampling.md) fix the Jeffreys-smoothed binomial
baseline and the beta-binomial sensitivity with per-case ML ρ. The
[consensus rule](docs/consensus_selection.md) selects an existing tree per method.

```sh
python3 -I scripts/count_bootstrap.py rho-report   # writes reports/count_resampling_rho.md
python3 -I scripts/count_bootstrap.py smoke --case D1-CONIPHER_No-Noise-LTXSIM001 \
  --mode synthetic-oracle --replicates 3
```

Copy the full `outcomes.jsonl` path from the `wrote` line into `ledger`, then
select the consensus trees.

```sh
python3 -I scripts/consensus.py select --ledger "$ledger"
```

```sh
openspec validate add-count-bootstrap-resampler --strict
openspec validate add-resampling-support-and-consensus-selection --strict
openspec validate wire-bootstrap-and-consensus-execution --strict
```

The archived CONIPHER no-noise smoke run validated all 30 outcomes and produced
10 records, one per method and resampler. The selector reports its record count
and writes the tables and `selection.json` files to `selections/` beside the
ledger. A smoke rerun checks the input hashes before reusing retained outcomes.
Production count resampling requires the locked uncertainty panel and a frozen
main settings manifest.

## Main benchmark

### D1 and D2 native preparation

Run `scripts/preflight.sh` on the target x86-64 Linux host and confirm Docker
reports native `linux/amd64` execution. Bring the pinned Docker images and the
ignored D1/D2 inputs in `data/canonical-v2/` and `data/derived-v2/`. The v2
pilots verify the frozen panel hashes and each selected input and can run from
those prepared inputs. The CONIPHER increased-effort pilot also needs the
verified `runs/conipher_path_parity.json` receipt and the pinned example input
at `envs/src/CONIPHER/inst/extdata/input_table.tsv`. Keep fastBE and Pearsim
images local under the restrictions below.

The five v2 tool pilots and the D1 structure pilot can start from the existing
manifests. After the structure pilot, generate and load the fresh D1 cases
before planning their runs. The main D1 and D2 runners share the evaluation
panel lock and require settings frozen from the five native pilot reports.

### Main runs

```sh
python3 -I scripts/main_settings.py check
python3 -I scripts/benchmark.py plan --panel primary_grid --phase main
python3 -I scripts/benchmark.py plan --panel d2 --phase main
python3 -I scripts/benchmark.py run --plan "$plan" --workers 2
python3 -I scripts/benchmark.py status --plan "$plan"
```

Each plan command prints the path to assign to `plan`. The runner keeps native
outputs and their hashes and resumes from verified records. The tracked settings
template is unfrozen pending all five native pilot reports. The panel lock also
awaits the native D1 structure pilot. An emulated fixture verified the PhyClone,
Pairtree and Orchard convergence artifacts.

## Additional diagnostics

```sh
python3 -I scripts/agreement.py smoke --case D1-CONIPHER_No-Noise-LTXSIM001 --mode synthetic-oracle
python3 -I scripts/agreement.py smoke-panel --workers 4
python3 -I scripts/execution_summary.py
python3 -I scripts/recommended_workflow.py --case D1-CONIPHER_No-Noise-LTXSIM001
```

The agreement example uses one original-input table from each method. The
execution summary includes emulated outcomes in failure accounting and sizes
jobs from native x86-64 Linux records.

The recommended-workflow smoke records the clusterer used by each method. Effort
and budget plans require the robustness plan, uncertainty panel, and native
settings locks. [Secondary metrics and robustness commands](docs/evaluation_metrics.md#secondary-metrics-and-robustness)

## D3 cohort and biopsy subsets

```sh
python3 -I scripts/load_d3.py --cohort
python3 -I scripts/load_d3.py --cohort-report
python3 -I scripts/reference_pairs.py --canonical-root data/canonical --case D3-selected --published
```

The cohort loader reproduced the eligibility audit. Its report contains aggregate
eligibility counts. D3 canonical cases, pair references, and the case-key
resolution file stay under ignored local paths.
[D3 cohort loading report](reports/d3_cohort_loading.md)

`biopsy_subsets.py` draws reproducible subsets from a declared case and size.
`common-cluster` uses the full-data partition. `available-data` reclusters using
the retained biopsies. The single-biopsy D2 smoke validated all five tools on
emulation. [Biopsy smoke commands and panel decisions](docs/biopsy_subsampling.md)

## Figure and table fixtures

```sh
python3 -I scripts/figures.py 3 --summary tests/fixtures/figures/summaries.json --output runs/report-fixtures/figure-3.svg
python3 -I scripts/tables.py 1 --output runs/report-fixtures/algorithms.tsv
python3 -I scripts/tables.py 4 --summary tests/fixtures/figures/execution.json --output runs/report-fixtures/execution.tsv
python3 -I scripts/release_index.py check
```

The release index records hashes for the manifests and software locks available
in the workspace. It lists the panel and analysis locks still pending.

The two-case reproduction example runs the five adapters, count replicates,
scoring, a workflow figure, and a method table on CC BY 4.0 inputs.
[Run the two-case example](examples/reproduce_small/README.md)

## Restrictions

- **TRACERx421 (D3)** data from Zenodo 7822002/7683605 is academic-use only. Keep it under `data/`
  and never commit or redistribute it, or tables derived from it. Reports contain only aggregate
  counts and column names.
- **Zenodo 15065504 (D1/D2)** is CC BY 4.0 and may be redistributed with attribution.
- **fastBE** (no stated licence) and **pearsim** (no licence file): the `fastbe` and `pearsim` images
  are local-only. Do not push them to a registry or distribute them until permission is confirmed.
  Confirmation is deferred to the user (2026-11-30) and is not an open benchmark gate.
- Timings measured on Apple Silicon are emulated (`"emulated": true` in `execution.json`). Use them
  for validation only, never for sizing the benchmark.
