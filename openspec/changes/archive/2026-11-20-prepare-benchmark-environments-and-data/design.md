# Design

## Context

See proposal.md for motivation. Constraints that shape the approach:

- Five reconstruction tools with mutually incompatible stacks. Pairtree pins numpy 1.26 and numba 0.59. PhyClone and PyClone-VI need Python ≥ 3.12 and numpy ≥ 2. CONIPHER's bioconda environment bundles PyClone 0.13.1 (Python 2.7) and, despite the README's "R 4.1.3", R 4.0.2: every bioconda `conipher` build requires `r-base >=4.0,<4.1`. Pearsim uses `np.int`, which needs numpy < 1.24. fastBE is C++17.
- The benchmark host is native x86-64 Linux. This change is developed and validated on an Apple Silicon Mac (Docker Desktop, 8 CPUs, ~7.7 GiB for containers), so `linux/amd64` images run under Rosetta emulation.
- Dataset sources are three Zenodo records with publisher MD5 checksums. 15065504 (v3 of concept 13240565, CC BY 4.0) holds D1 and D2. 7822002 and 7683605 (academic-use only) hold D3.

## Goals / Non-Goals

**Goals:**
- Build each environment from pins in one rebuild step, with exported lock files.
- Produce one execution-record format that later benchmark runs can reuse unchanged.
- Make acquisition idempotent and safe for multi-GB archives on unreliable connections.

**Non-Goals:**
- Native-host timing or capacity planning (emulated timings are recorded but not used for sizing).
- Converting archived inputs into canonical records, or generating fresh simulations.
- Publishing images to a registry.

## Decisions

### Layout
Everything lives under `benchmarking/`. `envs/<image>/` holds the Dockerfile, `requirements.in`, `example.sh`, and `lock/`. `envs/pins.json` is the single source of truth for upstream repositories and commits. `scripts/` holds tooling, `manifests/sources.json` the dataset manifest, and `reports/` the generated inventories and audits. `data/`, `runs/`, and `envs/src/` are git-ignored.

### Containers: one Docker image per tool, `linux/amd64`
Docker gives isolation, digest-pinned bases, and OCI images that Apptainer can consume on HPC. *Alternatives:* conda environments on the host (cannot isolate the legacy R/Python 2.7 and numpy stacks cleanly, and are not portable to the Linux host), and multi-arch images (would make the dev Mac's timings look native and hide architecture-specific numerical differences).

Images: `pairtree` (also provides `clustervars`), `conipher`, `phyclone`, `fastbe`, `orchard`, `pyclone-vi`, `pearsim`, `tracerx-sim`, and `inspect`. `clustervars` stays in the Pairtree image because Pairtree's numpy 1.26 stack conflicts with PyClone-VI's numpy ≥ 2. Putting both in one "preprocess" image would require a second interpreter.

### Pinning: digests + commits + resolved lock files
- Base images are referenced by `@sha256` digest in `ARG BASE=`.
- Tool sources are cloned in the Dockerfile at the commit passed in from `envs/pins.json` by `scripts/build_images.sh`, and the commit is recorded as an OCI label.
- Python dependencies: `requirements.in` is resolved once inside the pinned base (`scripts/lock_python.sh`) into `lock/requirements.txt` (a full `pip freeze`). The Dockerfile installs that file with `--no-deps`, so the lock is the pin. PhyClone and PyClone-VI are installed from commit tarball URLs in the lock.
- CONIPHER: the bioconda environment (`conipher=2.2.0`) is solved once (`scripts/lock_conda.sh`) into an explicit URL+MD5 list that the Dockerfile installs without re-solving. The R package is then reinstalled from the pinned commit. Requesting `r-base=4.1.3` is unsatisfiable, so the documented environment runs R 4.0.2.
- fastBE: built from source at the pinned commit with recursive submodules, which are recorded.
- After each build, the installed dpkg, pip and R package sets and the image ID are exported to `lock/installed-*.txt` and `lock/image.json`.
- *Alternative:* pinned release binaries for fastBE (smaller, but the commit gives exact provenance and the build is cheap).

### Execution: `scripts/run_in_env.py`
This wrapper runs `docker run --platform linux/amd64 --cpus N --memory M --memory-swap M` as the host user. It sets `OMP/OPENBLAS/MKL/NUMBA/VECLIB` threads to 1, mounts each input read-only at `/inputs/<name>` and the run's `out/` at `/out`, and runs the command under GNU `/usr/bin/time -v`, which every image installs. Peak RSS therefore covers the process tree, as protocol §17.3 requires. It hashes inputs before and after and writes `runs/<run-id>/execution.json`. Emulation is detected as image architecture ≠ daemon architecture.

Official example inputs are mounted from `envs/src/<repo>`, which `scripts/fetch_sources.sh` checks out at the same pinned commits. *Alternative:* using example files baked into the image (but then input-integrity checks would be meaningless).

### Acquisition: manifest + standard-library downloader
`manifests/sources.json` is generated from the Zenodo API, so sizes and MD5s come from the publisher. `scripts/acquire.py`:
- downloads to `<file>.part` with HTTP Range resume, 64 KiB streaming, and bounded retries with exponential backoff;
- verifies size and MD5, records SHA-256, and moves the file into place only after verification. A failed checksum deletes the partial file;
- keeps a state file (size + mtime + digests) so reruns skip re-hashing gigabytes, and makes verified files read-only;
- extracts into a temporary directory and swaps it in. Tar members are validated (no absolute paths, no `..`, no devices or FIFOs, no escaping symlinks or hardlinks), and Python's `data` filter is applied as a second layer. Zip symlinks are rejected.

Nested per-case archives (such as the HGSOC configuration tarballs) are extracted by the collection inventory step using the same validated extractor. *Alternatives:* `wget -c`/`aria2c` (an extra host dependency and no integrated verification) and `zenodo_get` (no resume control).

### Inventories and roles
`scripts/inventory.py` walks the extracted trees and assigns each file a role from its path, using the archive's documented `ground_truth/`, `program_inputs/` and `program_outputs/` layout: `simulated_truth`, `real_reference`, `program_input`, `study_cluster`, `archived_output`, `documentation`. It writes per-collection TSVs and a summary. HGSOC is checked for patients {2, 3, 9} × {WGS, WGS+targeted}.

### D3 audit
`scripts/d3_audit.R` runs in the `inspect` image. It reads the `.fst` and `.rds` tables, applies the criteria in the revised plan (counts, purity, allele-specific copy number, identifier joins, missing-versus-zero rows, ≥ 4 eligible regions per patient, tree-corrected column identification), and writes `reports/d3_eligibility.{md,json}`.

## Risks / Trade-offs

- [CONIPHER runs R 4.0.2, not the README's 4.1.3] → Recorded in the lock and status report. The toy example and tree building work. Revisit if a bioconda build for R ≥ 4.1 appears.
- [Upstream pearsim fails for `G=0` (empty garbage array in `vstack`) and with `--write-numpy` (`KeyError: 'seed'`)] → The minimal example uses `G=3`, and truth comes from the `.truth.pickle`. The fresh-simulation change must patch or work around this before generating `G=0` cells.

- [Emulated timings are not representative] → Every record carries `emulated: true`, and the status report lists native-host measurement as a blocker before setting the B and per-cell tumour counts.
- [Legacy conda/pip artefacts may disappear upstream] → Explicit lock files, plus image IDs to save or export locally.
- [fastBE/pearsim licences unconfirmed] → `bench.redistributable=false` labels, a build-time notice, and no registry push.
- [TRACERx data leakage into version control] → `data/` is git-ignored, and reports contain only aggregate counts and column names, never rows.
- [Docker Desktop VM disk is limited] → Preflight checks host disk. Image sizes are recorded in `lock/image.json`.
- [Unpinned apt packages within a digest-pinned base] → The installed dpkg set is exported per image. Moving to snapshot.debian.org is deferred.

## Migration Plan

Not applicable (new tooling). To move to the Linux host: run `scripts/preflight.sh`, `scripts/fetch_sources.sh`, `scripts/build_images.sh`, `python3 -I scripts/acquire.py`, then the `envs/*/example.sh` scripts. No re-locking is needed.
