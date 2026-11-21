# Benchmarking foundation

Environments and dataset acquisition for the Stage 1 tumour-phylogeny benchmark
(`../stage_1_benchmarking_protocol.md`). Completed [OpenSpec change](openspec/changes/archive/2026-11-20-prepare-benchmark-environments-and-data/).
Active: [PhyClone adapters and pilot change](openspec/changes/validate-phyclone-adapters-and-pilot/).
Also active: [CONIPHER adapters and pilot change](openspec/changes/validate-conipher-adapters-and-pilot/).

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
python3 -I scripts/run_phyclone.py pilot  # requires native x86-64 Linux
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
python3 -I scripts/run_conipher.py pilot  # requires native x86-64 Linux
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

## Restrictions

- **TRACERx421 (D3)** data from Zenodo 7822002/7683605 is academic-use only. Keep it under `data/`
  and never commit or redistribute it, or tables derived from it. Reports contain only aggregate
  counts and column names.
- **Zenodo 15065504 (D1/D2)** is CC BY 4.0 and may be redistributed with attribution.
- **fastBE** (no stated licence) and **pearsim** (no licence file): the `fastbe` and `pearsim` images
  are local-only. Do not push them to a registry or distribute them until permission is confirmed.
- Timings measured on Apple Silicon are emulated (`"emulated": true` in `execution.json`). Use them
  for validation only, never for sizing the benchmark.
