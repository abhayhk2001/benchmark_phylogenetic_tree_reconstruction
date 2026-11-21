# Proposal

## Why

The Stage 1 benchmarking protocol (`../stage_1_benchmarking_protocol.md`) combines infrastructure, data preparation, inference, and evaluation. Every later stage depends on reproducible tool installations and verified source datasets, and Phase 1 requires the D3 column audit before the benchmark can be frozen. This change establishes those foundations before any adapters or experiments are built.

## What Changes

- Add a host preflight check and a controlled run wrapper that emits a machine-readable execution record (resources, threads, seeds, emulation, timings, peak memory, input integrity).
- Add isolated, pinned `linux/amd64` container images for the five reconstruction algorithms: Pairtree, CONIPHER, PhyClone, fastBE, and Orchard. Each is validated on its official example.
- Add supporting images for data inspection (Python + R with `.fst`/`.rds` readers), preprocessing (PyClone-VI; Pairtree `clustervars`), and simulation (Pearsim with Pairtree experiment resources; the TRACERx simulation tool through a seeded script).
- Add a dataset source manifest and a resumable, checksum-verifying acquisition tool with safe archive extraction. TSSB archives are recorded as excluded and never downloaded.
- Acquire D1 (five archives + README), D2 (HGSOC), and D3 (TRACERx421 processed tables). Produce role-separated inventories.
- Deliver the D3 eligibility audit with an explicit include/exclude decision.
- Software with unconfirmed licences (fastBE, pearsim) is marked local-only. TRACERx421 data stays in git-ignored paths and is never redistributed.

## Capabilities

### New Capabilities

- `benchmark-environments`: Host preflight, pinned per-tool container environments, controlled execution with execution records, and official-example validation for reconstruction, preprocessing, inspection, and simulation software.
- `dataset-acquisition`: Manifest-driven, verified, repeatable acquisition and safe extraction of selected datasets, with provenance, role-separated inventories, usage-restriction controls, and dataset eligibility reporting.

### Modified Capabilities

None.

## Impact

- New `benchmarking/` tree: `envs/` (Dockerfiles, pins, lock exports), `scripts/`, `manifests/`, `tests/`, `reports/`. Data and run outputs live under git-ignored `data/` and `runs/`.
- Dependencies: Docker (or an OCI-compatible runtime) and Python ≥ 3.9 on the host. About 3.2 GB of downloads, about 21 GB of data on disk after extraction, and about 14 GB of container images.
- Out of scope: canonical adapters, fresh simulation production, benchmark runs, resampling, metrics, and figures (later changes).
