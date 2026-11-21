# Benchmarking foundation

Environments and dataset acquisition for the Stage 1 tumour-phylogeny benchmark
(`../stage_1_benchmarking_protocol.md`). OpenSpec change:
`openspec/changes/prepare-benchmark-environments-and-data/`.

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
python3 -I -m unittest discover -s tests  # acquisition tests (local fixtures)
```

Re-locking (only when intentionally changing versions): `scripts/lock_python.sh <image>` and
`scripts/lock_conda.sh`.

## Running a tool

```sh
python3 -I scripts/run_in_env.py --image pairtree --run-id my-run --input path/to/case --seed 1 \
  --cpus 1 --memory 6g --setting chains=1 -- pairtree --seed 1 --parallel 1 ... /out/result.npz
```

Inputs are mounted read-only at `/inputs/<basename>`. Outputs go to `/out`, which is `runs/<run-id>/out`.

## Restrictions

- **TRACERx421 (D3)** data from Zenodo 7822002/7683605 is academic-use only. Keep it under `data/`
  and never commit or redistribute it, or tables derived from it. Reports contain only aggregate
  counts and column names.
- **Zenodo 15065504 (D1/D2)** is CC BY 4.0 and may be redistributed with attribution.
- **fastBE** (no stated licence) and **pearsim** (no licence file): the `fastbe` and `pearsim` images
  are local-only. Do not push them to a registry or distribute them until permission is confirmed.
- Timings measured on Apple Silicon are emulated (`"emulated": true` in `execution.json`). Use them
  for validation only, never for sizing the benchmark.
