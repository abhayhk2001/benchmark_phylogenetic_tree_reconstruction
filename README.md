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
(library code complete; production runs pending).

Additional OpenSpec changes:

1. [Wire bootstrap and consensus execution](openspec/changes/wire-bootstrap-and-consensus-execution/) (§11–12)
2. [Cross-method agreement and statistics](openspec/changes/add-cross-method-agreement-and-statistics/) (§12.4, §18)
3. [Biopsy subsampling and D3 cohort](openspec/changes/add-biopsy-subsampling-and-d3-cohort/) (§7, §15)
4. [Secondary metrics and robustness experiments](openspec/changes/add-secondary-metrics-and-robustness-experiments/) (§9.4.3, §14, §16, §17.2)
5. [Main-benchmark runner](openspec/changes/add-main-benchmark-runner/) (§11.3, §17, §22)
6. [Figures, tables and reproduction](openspec/changes/add-figures-tables-and-reproduction/) (§21–23)

## Where things run

Every tool runs on the Campus Cluster (Slurm + Apptainer). The Mac builds the images,
prepares the data, builds the bundle, and scores and reports on copies of the results.

| Step | Where | How |
|---|---|---|
| Build and lock the images | Mac, Docker | `scripts/build_images.sh`; Docker only builds images, it never runs a tool |
| Archive the images | Mac | `docker save` to `~/phylo-bench-images/<name>.tar` (the durable copy) |
| Bundle code, data and images | Mac | `scripts/cluster_bundle.py --image-archives ~/phylo-bench-images` |
| Build SIFs, run shards | Cluster | `cluster/setup.sh`, `cluster/submit.sh` (see [cluster/README.md](cluster/README.md)) |
| Copy results home | Mac | `cluster/sync.sh` (SHA-256 checked) into `../runs-cluster/` |
| Merge, score, report | Mac, host Python | `scripts/cluster_run.py run --shard score --store ../runs-cluster` |

`scripts/run_in_env.py` refuses to run without `BENCH_BACKEND=apptainer`, so a tool
command started on the Mac fails with a message. Panel checks, scoring
(`shard_stats.py`, `evaluate.py`), reports and the unit tests are host Python and run
anywhere.

## Layout

| Path | Contents |
|---|---|
| `envs/pins.json` | Upstream repositories and pinned commits (single source of truth) |
| `envs/<image>/` | `Dockerfile`, `requirements.in`, `example*.sh`, `lock/` (resolved + installed package sets, `image.json`) |
| `envs/src/` | Pinned upstream checkouts (git-ignored; Docker build contexts and example inputs) |
| `manifests/sources.json` | Dataset manifest (Zenodo IDs, sizes, MD5, roles, licences) |
| `scripts/` | Image build and locks, run wrapper, adapters and runners, acquisition, inventories, D3 audit, cluster driver |
| `cluster/` | Slurm setup, submission, the shard job, the Apptainer smoke test and `sync.sh` |
| `data/raw`, `data/extracted` | Verified downloads and safe-extracted archives (git-ignored) |
| `runs/<run-id>/` | Wrapped executions: `out/`, `meta/` logs, `execution.json` (git-ignored) |
| `reports/` | Inventories, D3 eligibility, count-resampling ρ, grid generation; tool reports are regenerated from native results |

## Build the images (Mac)

```sh
scripts/fetch_sources.sh                  # clone upstream sources at pinned commits
scripts/build_images.sh                   # build all bench/<image>:latest (linux/amd64)
for n in phyclone conipher pairtree orchard fastbe pearsim pyclone-vi tracerx-sim inspect; do
  docker save "bench/$n:latest" -o ~/phylo-bench-images/$n.tar
done
```

Check each archive against its lock with `run_in_env.archive_identity(<tar>)["Id"]` and
`envs/<name>/lock/image.json`, and record the SHA-256 values in `~/phylo-bench-images/SHA256SUMS`.
Rebuilding an image gives a new image ID, so the archives, not Docker, are the source of truth.
Re-locking (only when intentionally changing versions): `scripts/lock_python.sh <image>` and
`scripts/lock_conda.sh`.

## Prepare the data (Mac)

```sh
python3 -I scripts/check_manifest.py      # manifest completeness
python3 -I scripts/acquire.py             # download + verify + extract (rerun = reuse)
python3 -I scripts/inventory.py           # D1/D2 role-separated inventories
scripts/d3_audit.sh                       # D3 eligibility -> reports/d3_eligibility.{md,json}
python3 -I -m unittest discover -s tests  # host-side unit tests; no container needed
```

## Run on the cluster

```sh
python3 -I scripts/cluster_bundle.py --output ~/phylo-bench-bundle --image-archives ~/phylo-bench-images
rsync -aP ~/phylo-bench-bundle/ icc:/scratch/ahk8/phylo-bench/bundle/   # the cluster STORE
```

The bundle holds the tracked code, an explicit D1/D2 case allowlist and the phyclone and
conipher archives. It never carries pearsim or fastBE data or images, and every image
must be labelled redistributable. D3 enters only with `--d3`, into its own store (see the
D3 section below); without it any D3 path is refused. On the cluster, `cluster/setup.sh` builds a SIF from each archive, and
`cluster/submit.sh` submits Slurm arrays of shards; see [cluster/README.md](cluster/README.md).
The shard lists cover PhyClone and CONIPHER for now.

Each eval and pilot shard scores its own outcomes before its archive is written. Bring
the archives home and merge them on the Mac:

```sh
bash cluster/sync.sh                      # until no phylo-bench job is queued; --once for one pass
python3 -I scripts/cluster_run.py run --shard score --store ../runs-cluster
```

`../runs-cluster/bundle` must point at the bundle the shards ran from. The merge reuses
the scores computed in the shards (they are cached by content hash) and writes
`shard_stats.csv` and `shard_tables.md` to `../runs-cluster/stats-score/`.

## Running a tool

```sh
python3 -I scripts/run_in_env.py --image pairtree --run-id my-run --input path/to/case --seed 1 \
  --cpus 1 --memory 6g --setting chains=1 -- pairtree --seed 1 --parallel 1 ... /out/result.npz
```

It needs `BENCH_BACKEND=apptainer`, `BENCH_IMAGE_ARCHIVES` (the folder of `<name>.tar`
archives) and `BENCH_SIF_DIR` (the SIFs and their sidecars); `cluster_run.py` sets all
three in every shard. Every run checks the archive's image ID and that the SIF was built
from it. Inputs are bound read-only at `/inputs/<basename>`. Outputs go to `/out`, which
is `runs/<run-id>/out`. Add `--timeout SECONDS` for a wall-clock safety limit; a timeout
kills the run's process group and retains its execution record and partial outputs.

The tool commands in the sections below run the same way: in a shard, or on a compute
node with those three variables set. The pilot phases also require a native host
(Linux x86-64 with Apptainer), and the runners refuse records with `"emulated": true`.

The tool reports under `reports/` were generated from Mac-emulated runs and have been
removed. Each `*_reports.py` (and `input_policy_panel.py report`) rewrites them from the
results records under `runs/`, so run them only after the native cluster results are
merged there; `fastbe_reports.py --check` fails until then.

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
python3 -I scripts/phyclone_reports.py              # after native results
python3 -I scripts/run_phyclone.py pilot --input-policy v2  # native host (Linux x86-64 + Apptainer)
openspec validate validate-phyclone-adapters-and-pilot --strict
```

The runner verifies and reuses completed inputs/executions; it retains classified
failures and never deletes existing runs. Validation uses reduced inference effort
for adapter correctness. Only native pilot records (`"emulated": false`) can establish
pilot capacity or inference stability. Full-benchmark B = 100 and 20–30 tumours per cell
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
python3 -I scripts/run_conipher.py pilot --input-policy v2  # native host (Linux x86-64 + Apptainer)
python3 -I scripts/conipher_reports.py              # after native results
openspec validate validate-conipher-adapters-and-pilot --strict
```

`conipher_reports.py` writes the adapter report, which accounts for all 26 declared
case/mode outcomes including retained failures, and the pilot report, which keeps the
native timing and settings gates open until the 21 native inference/extraction pairs
and the stability assessment are complete. Both are regenerated from native cluster
results. Seed variation, alternative-tree support and future count-bootstrap stability
are separate quantities. Neither active adapter change is archived by this workflow.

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
python3 -I scripts/run_pairtree.py pilot --input-policy v2  # native host (Linux x86-64 + Apptainer)
python3 -I scripts/run_orchard.py pilot --input-policy v2   # native host (Linux x86-64 + Apptainer)
python3 -I scripts/pairtree_orchard_reports.py      # after native results
openspec validate validate-pairtree-orchard-adapters-and-pilot --strict
```

`pairtree_orchard_reports.py` writes the Pairtree and Orchard adapter reports, which
account for the 26 declared outcomes per tool including classified retained failures,
and their pilot reports, which keep the 40-job and 21-job native gates open. All four
are regenerated from native cluster results. Native support, seed variation, and future
count-bootstrap stability remain separate. One-copy frequency/ω estimation versus multiplicity-aware estimation,
and the fractional-copy-number eligibility policy, remain open decisions for the
settings freeze. B = 100 and 20–30 tumours per cell remain provisional. Archive
this change only after both native pilots and the preceding adapter changes.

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
python3 -I scripts/run_fastbe.py pilot --input-policy v2  # native host (Linux x86-64 + Apptainer)
python3 -I scripts/fastbe_reports.py                # after native results
python3 -I scripts/fastbe_reports.py --check        # once the reports are regenerated
openspec validate validate-fastbe-adapter-and-resolve-qualification-findings --strict
```

`fastbe_reports.py` writes the adapter validation, the native pilot gate and the
separate amendment outcomes from native results. fastBE's single best-fit tree is a
representative; native support is not applicable.
Native parsing has a 300-second validation cap; shared mutation-pair export is
separate host postprocessing, as for the other adapters.

Restricted artifacts remain outside tracked/distributable paths. The fastBE image
is local-only (see Restrictions), so the fastBE runs need a decision on where they run.

The [amendment manifest](manifests/qualification_amendments.json) preserves all
original panel hashes. It adds noise-oracle reruns, positive loss/CN-error levels
0.1 and 0.2, and the two PhyClone oracle reruns under a harmonized 900-second
inference cap. Original qualification counts and amendment outcomes stay separate. Only synthetic-oracle
mode excludes truth clone −1 with reason
`oracle_truth_noise`; all such pairs stay unresolved against the fixed universe.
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
inputs and scorer. `input_policy_panel.py report` writes the requalification
status from native results.

```sh
python3 -I scripts/input_policy_panel.py prepare  # rebuild ignored v2 inputs from local frozen inputs if needed
python3 -I scripts/input_policy_panel.py check --verify-artifacts
python3 -I scripts/input_policy_panel.py run --workers 4
python3 -I scripts/input_policy_panel.py report     # after native results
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
python3 -I scripts/d1_grid.py pilot                                  # native host (cluster)
python3 -I scripts/d1_grid.py generate --family pearsim --cell anchor # on the native host after the pilot
python3 -I scripts/d1_grid.py generate --family conipher --cell anchor
python3 -I scripts/load_cases.py --d1-grid d1-grid
python3 -I scripts/evaluation_panels.py create                       # one-time lock after the pilot
python3 -I scripts/evaluation_panels.py check
python3 -I scripts/evaluation_panels.py check --case D1-d1g-pearsim-anchor-00 --panel primary_grid
python3 -I scripts/grid_smoke.py                                     # locked and loaded anchor slots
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

The cluster is the native host: session 0 (see [cluster/README.md](cluster/README.md))
checks it before any production shard. Bring the pinned image archives and the
ignored D1/D2 inputs in `data/canonical-v2/` and `data/derived-v2/`. The v2
pilots verify the frozen panel hashes and each selected input and can run from
those prepared inputs. The CONIPHER increased-effort pilot also needs the
verified `runs/conipher_path_parity.json` receipt and the pinned example input
at `envs/src/CONIPHER/inst/extdata/input_table.tsv`; the bundle carries both. Keep
fastBE and Pearsim images local under the restrictions below.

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
awaits the native D1 structure pilot.

## Additional diagnostics

```sh
python3 -I scripts/agreement.py smoke --case D1-CONIPHER_No-Noise-LTXSIM001 --mode synthetic-oracle
python3 -I scripts/agreement.py smoke-panel --workers 4
python3 -I scripts/execution_summary.py
python3 -I scripts/recommended_workflow.py --case D1-CONIPHER_No-Noise-LTXSIM001
```

The agreement example uses one original-input table from each method. The
execution summary counts every outcome in failure accounting and sizes jobs only
from native (`"emulated": false`) records.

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
resolution file stay under ignored local paths. The published reference
(`reference_pairs.py --published`, in the `inspect` image) runs on the cluster as the `d3`
shard. `load_d3.py` and `d3_audit.sh` also use `inspect`; their outputs are already in
`data/` and `reports/`, and rerunning them on the cluster would need shards of their own
(`d3_audit.sh` writes to `reports/`, which no shard carries home).

D3 runs in its own private cluster store, `/scratch/ahk8/phylo-bench-d3`, from a bundle built
with `--d3`: the raw D3 sources, the D3 canonical, derived and reference trees, `data/d3/` and
the `inspect` archive. Its results come home into `../runs-cluster-d3/`. `cluster_run.py`
refuses a D3 bundle in a store other users can enter, refuses `d3-*` shards in the default
store, and runs only `d3-*` shards and `score` in the D3 store. The `d3` shard group runs the
published-reference extraction for `D3-selected`; its pair table under `data/reference/` comes
home in the shard archive. Shards for the frozen `D3-selected` validation outcomes come with
the validation shard groups; the D3 evaluation panel waits for its lock. `shard_stats.py`
tables cover D1 and D2 only. [D3 on the cluster](cluster/README.md#5-d3-in-its-own-store)
[D3 cohort loading report](reports/d3_cohort_loading.md)

`biopsy_subsets.py` draws reproducible subsets from a declared case and size.
`common-cluster` uses the full-data partition. `available-data` reclusters using
the retained biopsies. [Biopsy smoke commands and panel decisions](docs/biopsy_subsampling.md)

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
  and never commit or redistribute it, or tables derived from it. For cluster runs it may be copied,
  through `cluster_bundle.py --d3` only, into the private (mode 0700) D3 cluster store
  `/scratch/ahk8/phylo-bench-d3` and back into the private `../runs-cluster-d3/`. Reports contain only aggregate counts and column names.
- **Zenodo 15065504 (D1/D2)** is CC BY 4.0 and may be redistributed with attribution.
- **fastBE** (no stated licence) and **pearsim** (no licence file): the `fastbe` and `pearsim` images
  are local-only. Do not push them to a registry or distribute them until permission is confirmed.
  Confirmation is deferred to the user (2026-11-30) and is not an open benchmark gate.
- Any record with `"emulated": true` in `execution.json` (an image run on a non-amd64 host) is for
  validation only, never for sizing the benchmark.
